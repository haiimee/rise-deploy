"""Generate ISO/IEC 27001:2022 assessment Word reports from the questionnaire.

Produces (Word only, no Markdown):
  docs/iso-27001-2022-assessment-report.docx   (combined report)
  docs/iso-reports/INDEX.docx                  (navigation index)
  docs/iso-reports/<A-K>/<ID>.docx             (one report per question)

Source: docs/SECURITY-ASSESSMENT-QUESTIONNAIRE.md

Usage:  .venv\\Scripts\\python docs\\make_iso_reports_docx.py
"""

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

BASE_DIR = Path(__file__).resolve().parent
SOURCE = BASE_DIR / "SECURITY-ASSESSMENT-QUESTIONNAIRE.md"
OUTDIR = BASE_DIR / "iso-reports"
COMBINED = BASE_DIR / "iso-27001-2022-assessment-report.docx"

APP_NAME = (
    "RISE: A Web-Based AI-Assisted Predictive Analytics System for Student "
    "Academic Performance Analysis and Early Intervention in Guimba Senior "
    "High School"
)

SECTION_TITLES = {
    "A": "Ownership, Purpose & Architecture",
    "B": "Hosting, Cloud & Deployment",
    "C": "Domain, TLS & Web Configuration",
    "D": "Application Security & Secure Development",
    "E": "Authentication, Sessions & Access Control",
    "F": "Data, Privacy & Information Handling",
    "G": "API, Integrations & Third Parties",
    "H": "Logging, Monitoring & Incident Response",
    "I": "Backup, Recovery & Availability",
    "J": "Change, Vulnerability & Security Review",
    "K": "Evidence & Assessment Record",
}

ITEM_ROW = re.compile(r"^\|\s*([A-K][0-9]{1,2})\s*\|")
STATUS_RE = re.compile(
    r"\*\*(Implemented[^*]*|Partial[^*]*|Not Implemented[^*]*|"
    r"Evidence Pending[^*]*|Planned[^*]*)\*\*"
)
SEPARATOR = re.compile(r"^\s*\|[\s:|-]+\|(\s*\|[\s:|-]+)*\s*$")
TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")

CONFORMITY = {
    "Implemented": "The control is in place and evidence is available.",
    "Implemented (application layer)": (
        "The control is in place at the application layer; infrastructure-level "
        "elements remain for deployment."
    ),
    "Implemented (baseline)": "The control exists at a baseline level.",
    "Implemented (tooling)": "Tooling exists; operational scheduling remains.",
    "Implemented (this document)": "The control is satisfied by this assessment record.",
    "Partial": "The control is incomplete or inconsistent; the gap is listed above.",
    "Not Implemented": "The control is absent; the corrective action above is required.",
    "Evidence Pending": "The control is claimed but evidence has not yet been provided.",
    "Planned": (
        "The control is not yet applicable in the current pre-deployment state "
        "and is scheduled to be implemented at deployment."
    ),
}

STATUS_COLORS = {
    "Implemented": RGBColor(0x1E, 0x7A, 0x34),
    "Partial": RGBColor(0xB8, 0x6A, 0x00),
    "Not Implemented": RGBColor(0xB0, 0x1B, 0x1B),
    "Evidence Pending": RGBColor(0x6A, 0x1B, 0x9A),
    "Planned": RGBColor(0x1B, 0x4F, 0x9A),
}


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #

def split_status(cell):
    m = STATUS_RE.search(cell)
    if not m:
        return "(unclassified)", cell
    status = m.group(1).strip()
    detail = (cell[: m.start()] + cell[m.end():]).strip().lstrip("—-–").strip()
    return status, detail


def split_action(cell):
    m = re.search(r"Owner:\s*(.+?)\.?\s*Due:\s*(.+?)\.?\s*$", cell)
    if m:
        return (
            cell[: m.start()].strip().rstrip("|").strip(),
            m.group(1).strip(),
            m.group(2).strip(),
        )
    return cell.strip(), "*(TBD)*", "*(TBD)*"


def parse_items():
    items = []
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        m = ITEM_ROW.match(line)
        if not m:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 6:
            continue
        item_id, question, evidence, iso_ref, response, finding = cells
        status, detail = split_status(response)
        action, owner, due = split_action(finding)
        items.append({
            "id": item_id,
            "letter": item_id[0],
            "section": SECTION_TITLES.get(item_id[0], ""),
            "question": question,
            "evidence": evidence,
            "iso": iso_ref,
            "status": status,
            "detail": detail,
            "action": action,
            "owner": owner,
            "due": due,
        })
    return items


def conformity_for(status):
    for key in sorted(CONFORMITY, key=len, reverse=True):
        if status.startswith(key):
            return CONFORMITY[key]
    return "The control requires further assessment."


def status_color(status):
    for key in sorted(STATUS_COLORS, key=len, reverse=True):
        if status.startswith(key):
            return STATUS_COLORS[key]
    return RGBColor(0x33, 0x33, 0x33)


def base_status(status):
    for key in sorted(STATUS_COLORS, key=len, reverse=True):
        if status.startswith(key):
            return key
    return status


# --------------------------------------------------------------------------- #
# Word helpers
# --------------------------------------------------------------------------- #

def set_repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def set_fixed_layout(table, widths):
    tbl_pr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl_pr.append(layout)
    grid = table._tbl.find(qn("w:tblGrid"))
    if grid is not None:
        for grid_col, width in zip(grid.findall(qn("w:gridCol")), widths):
            grid_col.set(qn("w:w"), str(int(width * 1440)))


def add_para(doc, text, size=10, italic=False, color=None):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.italic = italic
    if color:
        run.font.color.rgb = color
    return p


def add_label_value(doc, label, value, color=None, bold=False):
    p = doc.add_paragraph()
    r = p.add_run(f"{label}: ")
    r.bold = True
    r.font.size = Pt(10)
    v = p.add_run(value)
    v.font.size = Pt(10)
    if color:
        v.font.color.rgb = color
    if bold:
        v.bold = True
    return p


def add_keyvalue_table(doc, pairs, widths=(1.9, 5.3)):
    table = doc.add_table(rows=0, cols=2)
    table.style = "Light Grid Accent 1"
    table.autofit = False
    for label, value in pairs:
        row = table.add_row().cells
        r = row[0].paragraphs[0].add_run(label)
        r.bold = True
        r.font.size = Pt(9)
        v = row[1].paragraphs[0].add_run(value)
        v.font.size = Pt(9)
    for row in table.rows:
        row.cells[0].width = Inches(widths[0])
        row.cells[1].width = Inches(widths[1])
    return table


def header_table(doc, headers, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Light Grid Accent 1"
    table.autofit = False
    for i, h in enumerate(headers):
        r = table.rows[0].cells[i].paragraphs[0].add_run(h)
        r.bold = True
        r.font.size = Pt(9)
    set_repeat_header(table.rows[0])
    for row in table.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Inches(w)
    set_fixed_layout(table, widths)
    return table


def new_document(title, landscape=False):
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.7)
        section.bottom_margin = Inches(0.7)
        section.left_margin = Inches(0.7 if landscape else 0.8)
        section.right_margin = Inches(0.7 if landscape else 0.8)
        if landscape:
            section.orientation = WD_ORIENT.LANDSCAPE
            section.page_width, section.page_height = (
                section.page_height, section.page_width
            )
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)
    p = doc.add_paragraph()
    r = p.add_run(title)
    r.bold = True
    r.font.size = Pt(16 if landscape else 18)
    return doc


# --------------------------------------------------------------------------- #
# Per-question report
# --------------------------------------------------------------------------- #

def write_item_report(item):
    doc = new_document(f"ISO/IEC 27001:2022 — Assessment Report: {item['id']}")
    for label, value in [
        ("Application", APP_NAME),
        ("Assessment item", item["id"]),
        ("Section", f"{item['letter']}. {item['section']}"),
        ("Standard", "ISO/IEC 27001:2022 (Annex A control mapping)"),
        ("Assessment date", "2026-10-19"),
        ("Report date", "2026-11-20"),
    ]:
        add_label_value(doc, label, value)
    add_label_value(
        doc, "Status", item["status"],
        color=status_color(item["status"]), bold=True,
    )

    doc.add_heading("1. Assessment question", 1)
    add_para(doc, item["question"])
    add_keyvalue_table(doc, [
        ("Evidence / record requested", item["evidence"]),
        ("ISO/IEC 27001:2022 reference", item["iso"]),
        ("Assessment status", item["status"]),
    ])

    doc.add_heading("2. Finding / response", 1)
    add_para(doc, item["detail"])

    doc.add_heading("3. Gap and corrective action", 1)
    add_keyvalue_table(doc, [
        ("Corrective action", item["action"]),
        ("Owner", item["owner"]),
        ("Due", item["due"]),
    ])

    doc.add_heading("4. Conformity statement", 1)
    add_para(doc, (
        f"Item {item['id']} is assessed as {item['status']} against "
        f"ISO/IEC 27001:2022 control(s) {item['iso']}. "
        f"{conformity_for(item['status'])}"
    ))

    add_para(doc, (
        f"Traceability: This report corresponds to assessment item {item['id']} "
        "in docs/SECURITY-ASSESSMENT-QUESTIONNAIRE.md. It is an application-level "
        "mapping aid and does not replace the YOUR CAPSTONE-wide ISMS assessment, "
        "risk assessment, Statement of Applicability, internal audit, or "
        "authorized VAPT."
    ), size=8, italic=True, color=RGBColor(0x55, 0x55, 0x55))

    path = OUTDIR / item["letter"] / f"{item['id']}.docx"
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


# --------------------------------------------------------------------------- #
# Index
# --------------------------------------------------------------------------- #

def write_index(items):
    doc = new_document(
        "ISO/IEC 27001:2022 — Per-Question Assessment Reports (Index)"
    )
    for label, value in [
        ("Application", APP_NAME),
        ("Standard", "ISO/IEC 27001:2022 (Annex A control mapping)"),
        ("Assessment date", "2026-10-19"),
        ("Report date", "2026-11-20"),
    ]:
        add_label_value(doc, label, value)
    add_para(doc, (
        "One report per assessment question (63 items, A1–K4). Each .docx file "
        "in this folder covers a single item. A consolidated combined report is "
        "available as docs/iso-27001-2022-assessment-report.docx."
    ))

    doc.add_heading("Status summary", 1)
    counts = {}
    for item in items:
        key = base_status(item["status"])
        counts[key] = counts.get(key, 0) + 1
    add_keyvalue_table(doc, [(k, str(v)) for k, v in sorted(counts.items())])

    current = None
    table = None
    for item in items:
        if item["letter"] != current:
            current = item["letter"]
            doc.add_heading(f"{current}. {SECTION_TITLES[current]}", 1)
            table = header_table(doc, ["ID", "Question", "Status", "ISO ref"],
                                 [0.5, 3.6, 1.8, 1.3])
        cells = table.add_row().cells
        for i, value in enumerate(
            [item["id"], item["question"], item["status"], item["iso"]]
        ):
            run = cells[i].paragraphs[0].add_run(value)
            run.font.size = Pt(9)
    path = OUTDIR / "INDEX.docx"
    doc.save(path)
    return path


# --------------------------------------------------------------------------- #
# Combined report
# --------------------------------------------------------------------------- #

def write_combined(items):
    doc = new_document(
        "ISO/IEC 27001:2022 Security Assessment Report", landscape=True
    )
    for label, value in [
        ("Application", APP_NAME),
        ("Standard", "ISO/IEC 27001:2022 — Information security management systems"),
        ("Report type", "Application-level pre-deployment conformity assessment"),
        ("Assessment date", "2026-10-19"),
        ("Report date", "2026-11-20"),
        ("Report status", "Draft — pre-deployment baseline"),
    ]:
        add_label_value(doc, label, value)
    add_para(doc, (
        "This report is an application-level assessment mapped to ISO/IEC "
        "27001:2022 Annex A controls. It does not replace the YOUR CAPSTONE-wide "
        "ISMS assessment, risk assessment, Statement of Applicability, internal "
        "audit, or authorized VAPT. Annex A references are mapping aids; final "
        "applicability must be confirmed against the approved ISMS scope."
    ), size=9, italic=True)

    doc.add_heading("1. Executive summary", 1)
    add_para(doc, (
        "RISE is a school-based predictive analytics platform for Guimba Senior "
        "High School. It predicts student risk of academic underperformance "
        "(High/Moderate/Low) from grades, attendance, and learner attributes, and "
        "supports case notes, interventions, meetings, escalations, parent consent, "
        "and parent–teacher messaging for early intervention."
    ))
    add_para(doc, (
        "The application processes personal data of minors (student identity, "
        "academic, and attendance records) plus staff/guardian contact data and "
        "confidential case notes. It is assessed as Medium criticality — a "
        "decision-support tool, not a financial- or safety-critical system."
    ))
    add_para(doc, (
        "Overall assessment: PARTIAL — not ready for production hosting. "
        "Application-layer controls are largely in place; organizational and "
        "operational controls that depend on production infrastructure are not "
        "yet in place and are marked Planned or Not Implemented."
    ))

    doc.add_heading("2. Scope and method", 1)
    add_keyvalue_table(doc, [
        ("Scope", "Frontend, REST API (/api/v1/), SQLite database, local ML "
                  "predictor, authentication, logging, backup tooling"),
        ("Environment", "Development / Demo — single local Windows workstation"),
        ("Method", "Structured questionnaire (63 items, A1–K4) mapped to "
                   "ISO/IEC 27001:2022 Annex A controls; verified against code, "
                   "configuration, tests, and process evidence"),
        ("Evidence base", "docs/SECURITY-ASSESSMENT-QUESTIONNAIRE.md; "
                          "docs/DEPLOYMENT-SECURITY-CHECKLIST.md; source code; "
                          "129-test automated suite"),
    ])

    doc.add_heading("3. Status summary", 1)
    counts = {}
    for item in items:
        key = base_status(item["status"])
        counts[key] = counts.get(key, 0) + 1
    add_keyvalue_table(doc, [(k, str(v)) for k, v in sorted(counts.items())])

    doc.add_heading("4. Detailed findings (all 63 items)", 1)
    current = None
    table = None
    for item in items:
        if item["letter"] != current:
            current = item["letter"]
            doc.add_heading(f"{current}. {SECTION_TITLES[current]}", 2)
            table = header_table(
                doc,
                ["ID", "Question", "ISO ref", "Status",
                 "Finding / gap", "Corrective action", "Owner", "Due"],
                [0.4, 2.1, 1.0, 1.1, 3.0, 2.4, 0.8, 0.9],
            )
        cells = table.add_row().cells
        values = [
            item["id"], item["question"], item["iso"], item["status"],
            item["detail"], item["action"], item["owner"], item["due"],
        ]
        for i, value in enumerate(values):
            run = cells[i].paragraphs[0].add_run(value)
            run.font.size = Pt(8)

    doc.add_heading("5. Conformity conclusion", 1)
    add_para(doc, (
        "RISE is partially conformant with the ISO/IEC 27001:2022 controls "
        "mapped in this assessment. Application-layer controls — access control, "
        "secure authentication, secure coding, and logging of administrative "
        "actions — are implemented and verified by an automated 129-test suite. "
        "Organizational and operational controls that depend on production "
        "infrastructure are not yet in place."
    ))
    add_para(doc, (
        "Production readiness: NOT READY. No internet exposure should occur "
        "until the pre-deployment and at-deployment corrective actions are "
        "completed. Residual risk: Medium."
    ))

    doc.add_heading("6. Record approval", 1)
    add_keyvalue_table(doc, [
        ("Assessor", "*(TBD)*"),
        ("Risk owner", "*(TBD — assign at review meeting)*"),
        ("YOUR CAPSTONE IT representative", "*(TBD)*"),
        ("Date", "2026-11-20"),
    ])

    doc.save(COMBINED)
    return COMBINED


if __name__ == "__main__":
    OUTDIR.mkdir(exist_ok=True)
    parsed = parse_items()
    reports = [write_item_report(item) for item in parsed]
    index = write_index(parsed)
    combined = write_combined(parsed)
    print(f"Items parsed: {len(parsed)}")
    print(f"Per-question reports: {len(reports)}")
    print(f"Index: {index}")
    print(f"Combined report: {combined}")
