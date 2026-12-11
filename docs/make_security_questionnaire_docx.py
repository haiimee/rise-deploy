"""Generate docs/security-assessment-questionnaire.docx from
docs/SECURITY-ASSESSMENT-QUESTIONNAIRE.md.

Landscape layout with fixed column widths so the wide assessment tables
stay readable and can be copied into Word / Google Docs without reflowing.

Usage:  .venv\\Scripts\\python docs\\make_security_questionnaire_docx.py
"""

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

BASE_DIR = Path(__file__).resolve().parent
SOURCE = BASE_DIR / "SECURITY-ASSESSMENT-QUESTIONNAIRE.md"
TARGET = BASE_DIR / "security-assessment-questionnaire.docx"

# Landscape Letter (11" x 8.5") with 0.6" side margins -> 9.8" usable.
USABLE_WIDTH = 9.8

# Fixed column widths (inches) per table shape.
COLUMN_PROFILES = {
    6: [0.45, 1.90, 1.40, 0.80, 2.70, 2.55],  # A-K assessment questions
    5: [1.60, 2.60, 1.80, 1.80, 2.00],
    4: [0.40, 3.60, 1.40, 4.40],               # evidence package
    3: [1.70, 2.10, 6.00],                     # technical inventory
    2: [2.30, 7.50],                           # identification / summary
}

TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
SEPARATOR = re.compile(r"^\s*\|[\s:|-]+\|(\s*\|[\s:|-]+)*\s*$")


def write_runs(paragraph, text, size=None):
    """Write text into a paragraph, honoring `code`, **bold**, and *italic*."""
    text = re.sub(r"`([^`]+)`", r"\1", text)
    for chunk in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text):
        if not chunk:
            continue
        if chunk.startswith("**") and chunk.endswith("**") and len(chunk) > 4:
            run = paragraph.add_run(chunk[2:-2])
            run.bold = True
        elif chunk.startswith("*") and chunk.endswith("*") and len(chunk) > 2:
            run = paragraph.add_run(chunk[1:-1])
            run.italic = True
        else:
            run = paragraph.add_run(chunk)
        if size is not None:
            run.font.size = size


def set_cell_text(cell, text, size=Pt(9), bold=False):
    paragraph = cell.paragraphs[0]
    write_runs(paragraph, text, size=size)
    if bold:
        for run in paragraph.runs:
            run.bold = True


def set_fixed_layout(table, widths):
    tbl_pr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl_pr.append(layout)

    grid = table._tbl.find(qn("w:tblGrid"))
    if grid is not None:
        for grid_col, width in zip(grid.findall(qn("w:gridCol")), widths):
            grid_col.set(qn("w:w"), str(int(width * 1440)))


def set_repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def add_markdown_table(doc, rows):
    col_count = max(len(row) for row in rows)
    rows = [row + [""] * (col_count - len(row)) for row in rows]

    table = doc.add_table(rows=1, cols=col_count)
    table.style = "Light Grid Accent 1"
    table.autofit = False

    widths = COLUMN_PROFILES.get(
        col_count, [USABLE_WIDTH / col_count] * col_count
    )
    scale = USABLE_WIDTH / sum(widths)
    widths = [w * scale for w in widths]

    for i, cell_text in enumerate(rows[0]):
        cell = table.rows[0].cells[i]
        set_cell_text(cell, cell_text, bold=True)
    set_repeat_header(table.rows[0])

    for row in rows[1:]:
        cells = table.add_row().cells
        for i, cell_text in enumerate(row):
            set_cell_text(cells[i], cell_text)

    for row in table.rows:
        for i, width in enumerate(widths):
            row.cells[i].width = Inches(width)
    set_fixed_layout(table, widths)

    doc.add_paragraph()


def build():
    doc = Document()

    # Landscape, tight margins.
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = section.page_height, section.page_width
    section.left_margin = section.right_margin = Inches(0.6)
    section.top_margin = section.bottom_margin = Inches(0.6)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    in_code = False
    rows = []

    def flush_table():
        nonlocal rows
        if rows:
            add_markdown_table(doc, rows)
            rows = []

    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("```"):
            flush_table()
            in_code = not in_code
            continue
        if in_code:
            p = doc.add_paragraph(line.replace("|", " "))
            p.paragraph_format.left_indent = Inches(0.25)
            p.style = doc.styles["No Spacing"]
            for run in p.runs:
                run.font.name = "Consolas"
                run.font.size = Pt(9)
            continue

        stripped = line.strip()
        if TABLE_ROW.match(stripped) and not SEPARATOR.match(stripped):
            rows.append([c.strip() for c in stripped.strip("|").split("|")])
        elif SEPARATOR.match(stripped):
            continue
        elif stripped.startswith("#"):
            flush_table()
            hashes = len(stripped) - len(stripped.lstrip("#"))
            doc.add_heading(
                stripped.split(" ", 1)[1].strip(), level=min(hashes, 6) - 1
            )
        elif stripped in ("", "---", "***", "___"):
            flush_table()
        elif stripped.startswith(">"):
            flush_table()
            p = doc.add_paragraph()
            write_runs(p, stripped.lstrip("> ").strip())
            p.style = doc.styles["Intense Quote"]
        else:
            flush_table()
            p = doc.add_paragraph()
            write_runs(p, stripped)

    flush_table()
    doc.save(TARGET)
    return TARGET


if __name__ == "__main__":
    print(f"Wrote {build()}")
