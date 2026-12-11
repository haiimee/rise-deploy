"""Generate docs/requirements.docx from docs/REQUIREMENTS.md.

Usage:  .venv\\Scripts\\python docs\\make_requirements_docx.py
"""

import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, Inches

BASE_DIR = Path(__file__).resolve().parent
SOURCE = BASE_DIR / "REQUIREMENTS.md"
TARGET = BASE_DIR / "requirements.docx"


def add_markdown_table(doc, rows):
    width_hint = max(len(row) for row in rows)
    rows = [row + [""] * (width_hint - len(row)) for row in rows]

    table = doc.add_table(rows=1, cols=width_hint)
    table.style = "Light Grid Accent 1"
    hdr = table.rows[0].cells
    for i, cell in enumerate(rows[0]):
        hdr[i].text = cell
        for p in hdr[i].paragraphs:
            for r in p.runs:
                r.bold = True

    for row in rows[1:]:
        cells = table.add_row().cells
        for i, cell in enumerate(row):
            cells[i].text = cell

    for col in range(width_hint):
        width = max((len(r[col]) for r in rows), default=10)
        for row in table.rows:
            row.cells[col].width = Inches(max(width * 0.10, 0.9))


TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
SEPARATOR = re.compile(r"^\s*\|[\s:|-]+\|(\s*\|[\s:|-]+)*\s*$")


def build():
    doc = Document()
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

    def add_paragraph_with_bold(text):
        text = re.sub(r"`([^`]+)`", r"\1", text)
        p = doc.add_paragraph()
        for i, chunk in enumerate(re.split(r"(\*\*[^*]+\*\*)", text)):
            if not chunk:
                continue
            run = p.add_run(chunk[2:-2] if chunk.startswith("**") else chunk)
            run.bold = chunk.startswith("**")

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
        if TABLE_ROW.match(line) and not SEPARATOR.match(line):
            rows.append([c.strip() for c in stripped.strip("|").split("|")])
        elif SEPARATOR.match(line):
            continue
        elif stripped.startswith("#"):
            flush_table()
            hashes = len(stripped) - len(stripped.lstrip("#"))
            doc.add_heading(stripped.split(" ", 1)[1].strip(), level=min(hashes, 6) - 1)
        elif stripped in ("", "---", "***", "___"):
            flush_table()
        elif stripped.startswith(">"):
            flush_table()
            p = doc.add_paragraph(stripped.lstrip("> ").strip())
            p.style = doc.styles["Intense Quote"]
        else:
            flush_table()
            add_paragraph_with_bold(stripped)

    flush_table()

    doc.save(TARGET)
    return TARGET


if __name__ == "__main__":
    print(f"Wrote {build()}")