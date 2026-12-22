"""Generate the VTU / MIT Mysore Mini Project Report (.docx) for CodeProof.

Usage (PowerShell):
    & "$env:USERPROFILE\\.venvs\\codeproof\\Scripts\\python.exe" -m pip install python-docx pillow
    & "$env:USERPROFILE\\.venvs\\codeproof\\Scripts\\python.exe" scripts\\build_report_docx.py
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor
except ImportError:
    sys.exit("Missing python-docx. Install it with: pip install python-docx pillow")

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = None

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
FIG_DIR = DOCS_DIR / "figures"
OUT_DOCX = DOCS_DIR / "CodeProof_Mini_Project_Report.docx"


# ---------------------------------------------------------------------------
# Flowchart generator (Figures 5.2.1, 5.2.2, 5.2.3)
# ---------------------------------------------------------------------------

def _font(size: int, bold: bool = False):
    if Image is None:
        return None
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _centered_text(draw, box, text, font, fill):
    x0, y0, x1, y1 = box
    lines = text.split("\n")
    line_h = draw.textbbox((0, 0), "Ag", font=font)[3] + 6
    total_h = line_h * len(lines)
    y = y0 + (y1 - y0 - total_h) / 2
    for line in lines:
        w = draw.textbbox((0, 0), line, font=font)[2]
        draw.text((x0 + (x1 - x0 - w) / 2, y), line, font=font, fill=fill)
        y += line_h


def _arrow(draw, start, end, color=(20, 35, 65), width=3):
    draw.line([start, end], fill=color, width=width)
    ex, ey = end
    sx, sy = start
    if abs(ey - sy) >= abs(ex - sx):
        d = 1 if ey > sy else -1
        draw.polygon([(ex, ey), (ex - 7, ey - 11 * d), (ex + 7, ey - 11 * d)], fill=color)
    else:
        d = 1 if ex > sx else -1
        draw.polygon([(ex, ey), (ex - 11 * d, ey - 7), (ex - 11 * d, ey + 7)], fill=color)


def _generate_figures() -> dict[str, Path]:
    if Image is None:
        return {}
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    title_f = _font(26, bold=True)
    box_f = _font(20, bold=True)
    sub_f = _font(17, bold=False)

    blue = (24, 119, 242)
    light_blue = (219, 234, 254)
    navy = (15, 23, 42)
    white = (255, 255, 255)
    dark_border = (30, 64, 175)

    paths: dict[str, Path] = {}

    # Figure 5.2.1: Frontend Workflow
    img = Image.new("RGB", (820, 980), white)
    d = ImageDraw.Draw(img)
    _centered_text(d, (40, 20, 780, 70), "CODEPROOF - FRONTEND WORKFLOW", title_f, navy)
    steps_fe = [
        (100, 170, "User Opens Web Dashboard / Signs In"),
        (220, 305, "Upload Source Files, ZIP, or\nPublic GitHub Repository URL"),
        (355, 445, "Flask Validates Limits & Reads Files\nin Memory (Max 50 MB)"),
        (495, 585, "View Originality Report:\nIdentical / Renamed / Partly Edited"),
        (635, 735, "MetaMask Commit-Reveal Signing\n(Step 1 Commit -> Step 2 Reveal)"),
        (785, 885, "View Explorer, QR Certificate,\nor Download Single-File Proof"),
    ]
    for idx, (y0, y1, label) in enumerate(steps_fe):
        d.rounded_rectangle((130, y0, 690, y1), radius=18, fill=blue)
        _centered_text(d, (130, y0, 690, y1), label, box_f, white)
        if idx < len(steps_fe) - 1:
            _arrow(d, (410, y1), (410, steps_fe[idx + 1][0]))
    p1 = FIG_DIR / "fig_5_2_1_frontend_flow.png"
    img.save(p1)
    paths["fe"] = p1

    # Figure 5.2.2: Backend Workflow
    img = Image.new("RGB", (860, 980), white)
    d = ImageDraw.Draw(img)
    _centered_text(d, (40, 20, 820, 70), "CODEPROOF - BACKEND WORKFLOW", title_f, navy)
    d.rounded_rectangle((230, 100, 630, 175), radius=18, fill=blue)
    _centered_text(d, (230, 100, 630, 175), "Source Files Received in Memory", box_f, white)
    _arrow(d, (430, 175), (430, 225))

    d.rounded_rectangle((180, 225, 680, 315), radius=18, fill=blue)
    _centered_text(d, (180, 225, 680, 315), "AST & Tree-sitter Parsing\n(Python, Java, JS, C, C++)", box_f, white)
    _arrow(d, (430, 315), (220, 380))
    _arrow(d, (430, 315), (640, 380))

    d.rounded_rectangle((60, 380, 390, 480), radius=16, fill=light_blue, outline=dark_border, width=3)
    _centered_text(d, (60, 380, 390, 480), "Fingerprinting Engine\nExact, Structural & Winnowing\n(k=10, w=4)", sub_f, navy)

    d.rounded_rectangle((470, 380, 800, 480), radius=16, fill=light_blue, outline=dark_border, width=3)
    _centered_text(d, (470, 380, 800, 480), "Merkle Tree Digest\nSHA-256 Leaf & Root\n(Optional CodeBERT AI)", sub_f, navy)

    _arrow(d, (225, 480), (430, 545))
    _arrow(d, (635, 480), (430, 545))

    d.rounded_rectangle((180, 545, 680, 635), radius=18, fill=blue)
    _centered_text(d, (180, 545, 680, 635), "One-to-One Similarity Engine\nJaccard & Containment Scoring", box_f, white)
    _arrow(d, (430, 635), (220, 710))
    _arrow(d, (430, 635), (640, 710))

    d.rounded_rectangle((60, 710, 390, 815), radius=16, fill=light_blue, outline=dark_border, width=3)
    _centered_text(d, (60, 710, 390, 815), "SQLite Storage\nFingerprints & Reports Only\n(Source Code Discarded)", sub_f, navy)

    d.rounded_rectangle((470, 710, 800, 815), radius=16, fill=blue)
    _centered_text(d, (470, 710, 800, 815), "Sepolia Smart Contract\nCodeProofRegistry\nCommit-Reveal Verification", sub_f, white)

    p2 = FIG_DIR / "fig_5_2_2_backend_flow.png"
    img.save(p2)
    paths["be"] = p2

    # Figure 5.2.3: Three-Layer System Architecture
    img = Image.new("RGB", (820, 900), white)
    d = ImageDraw.Draw(img)
    _centered_text(d, (40, 20, 780, 70), "CODEPROOF - SYSTEM ARCHITECTURE", title_f, navy)
    layers = [
        (100, 300, "Presentation & Wallet Layer (Browser + MetaMask)",
         "Dashboard UI, Drag-and-Drop Upload, GitHub Import\nMetaMask Transaction Signing (Commit / Reveal / Transfer)\nPrintable PDF Similarity Reports & QR Certificates"),
        (360, 610, "Application & Analysis Layer (Python / Flask)",
         "Project Reader & Merkle Root Generator (project.py)\nPython AST & Tree-sitter Parsers (analyzer.py, languages.py)\nWinnowing & Jaccard Similarity Engine (fingerprints.py, similarity.py)\nOptional CodeBERT AI Module (ai.py) & Web3 Bridge (chain.py)"),
        (670, 845, "Persistence & Blockchain Layer",
         "SQLite Database (users, fingerprints, reports - zero source code)\nEthereum Sepolia Smart Contract (CodeProofRegistry.sol)"),
    ]
    for idx, (y0, y1, head, body) in enumerate(layers):
        d.rounded_rectangle((90, y0, 730, y1), radius=16, fill=light_blue, outline=navy, width=3)
        d.rectangle((90, y0 + 52, 730, y0 + 54), fill=navy)
        _centered_text(d, (90, y0 + 4, 730, y0 + 52), head, box_f, navy)
        _centered_text(d, (105, y0 + 58, 715, y1 - 8), body, sub_f, navy)
        if idx < len(layers) - 1:
            _arrow(d, (410, y1), (410, layers[idx + 1][0]))
    p3 = FIG_DIR / "fig_5_2_3_architecture.png"
    img.save(p3)
    paths["arch"] = p3
    return paths


# ---------------------------------------------------------------------------
# Document styling helpers
# ---------------------------------------------------------------------------

def _set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tcPr.append(shd)


def _add_p(doc: Document, text: str = "", *, bold: bool = False, italic: bool = False,
           size: int = 12, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after: int = 6,
           color: RGBColor | None = None, line_spacing: float = 1.5):
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.line_spacing = line_spacing
    if text:
        run = p.add_run(text)
        run.bold = bold
        run.italic = italic
        run.font.name = "Times New Roman"
        run.font.size = Pt(size)
        if color:
            run.font.color.rgb = color
    return p


def _chapter_title(doc: Document, chapter_no: str, title: str):
    p1 = _add_p(doc, chapter_no, bold=True, size=16, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    p2 = _add_p(doc, title, bold=True, size=15, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
    return p1, p2


def _section_heading(doc: Document, text: str):
    return _add_p(doc, text, bold=True, size=13, align=WD_ALIGN_PARAGRAPH.LEFT, space_after=6)


def _sub_heading(doc: Document, text: str):
    return _add_p(doc, text, bold=True, size=12, align=WD_ALIGN_PARAGRAPH.LEFT, space_after=4)


def _bullets(doc: Document, items: list[str]):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.35
        run = p.add_run(item)
        run.font.name = "Times New Roman"
        run.font.size = Pt(12)


def _code_block(doc: Document, title: str, code: str):
    _sub_heading(doc, title)
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    _set_cell_shading(cell, "F3F4F6")
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.1
    run = p.add_run(code.strip())
    run.font.name = "Consolas"
    run.font.size = Pt(9.5)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def _table(doc: Document, headers: list[str], rows: list[list[str]]):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c_idx, h in enumerate(headers):
        cell = tbl.rows[0].cells[c_idx]
        _set_cell_shading(cell, "E5E7EB")
        p = cell.paragraphs[0]
        r = p.add_run(h)
        r.bold = True
        r.font.name = "Times New Roman"
        r.font.size = Pt(11)
    for r_idx, row in enumerate(rows, start=1):
        for c_idx, val in enumerate(row):
            p = tbl.rows[r_idx].cells[c_idx].paragraphs[0]
            r = p.add_run(val)
            r.font.name = "Times New Roman"
            r.font.size = Pt(11)
    doc.add_paragraph().paragraph_format.space_after = Pt(6)


def _figure(doc: Document, path: Path | None, caption: str, width_in: float = 4.6):
    if path and path.exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(4)
        p.add_run().add_picture(str(path), width=Inches(width_in))
    else:
        _add_p(doc, f"[Insert {caption} here]", italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    _add_p(doc, caption, bold=True, size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)


def build() -> Path:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    figs = _generate_figures()

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.1)
        section.right_margin = Inches(1.0)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)

    # ------------------------------------------------------------------
    # COVER PAGE
    # ------------------------------------------------------------------
    _add_p(doc, "VISVESVARAYA TECHNOLOGICAL UNIVERSITY", bold=True, size=15, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    _add_p(doc, "JNANA SANGAMA, BELAGAVI-590018", bold=True, size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
    _add_p(doc, "[INSERT VTU LOGO HERE]", italic=True, size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=16)

    _add_p(doc, "A Mini Project Report On", italic=True, size=13, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    _add_p(doc, "“CODEPROOF”", bold=True, size=18, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
    _add_p(
        doc,
        "Submitted in partial fulfilment for the award of Degree of Bachelor of Engineering in\n"
        "Department of CSE-IoT & CyberSecurity including Blockchain Technology",
        size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=14,
    )
    _add_p(doc, "Submitted by", bold=True, size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    _add_p(
        doc,
        "Mohan Shetty (4MH24IC025)\nSanidhya S (4MH24IC039)\nSinchana D (4MH24IC045)",
        bold=True, size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=14,
    )
    _add_p(doc, "Under the guidance of", italic=True, size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    _add_p(
        doc,
        "Prof. Thejaswini N\nAssistant Professor\nDepartment of CSE-IC, MITM",
        bold=True, size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=18,
    )
    _add_p(doc, "[INSERT NBA / MIT MYSORE / NAAC LOGOS HERE]", italic=True, size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=18)
    _add_p(
        doc,
        "DEPARTMENT OF CSE-IoT & CYBERSECURITY INCLUDING BLOCKCHAIN TECHNOLOGY\n"
        "MAHARAJA INSTITUTE OF TECHNOLOGY MYSORE\n"
        "An Autonomous Institute, Affiliated to VTU, Belagavi\n"
        "BELAWADI, SRIRANGAPATNA TALUK, MANDYA-571477",
        bold=True, size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6,
    )
    doc.add_page_break()

    # ------------------------------------------------------------------
    # CERTIFICATE
    # ------------------------------------------------------------------
    _add_p(doc, "VISVESVARAYA TECHNOLOGICAL UNIVERSITY", bold=True, size=14, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)
    _add_p(doc, "[INSERT VTU LOGO HERE]", italic=True, size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
    _add_p(doc, "CERTIFICATE", bold=True, size=16, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=14)
    _add_p(
        doc,
        "Certify that the Project entitled “CODEPROOF: BLOCKCHAIN-BASED CODE ORIGINALITY & COPYRIGHT "
        "MANAGEMENT SYSTEM” has been successfully carried out by Mohan Shetty, Sanidhya S, Sinchana D "
        "bearing USNs (4MH24IC025), (4MH24IC039), (4MH24IC045), bonafide students of Maharaja Institute "
        "of Technology Mysore in partial fulfilment of the requirements for the Degree of Bachelor of "
        "Engineering in CSE-IoT & CyberSecurity including Blockchain Technology of Visvesvaraya "
        "Technological University, Belagavi during the academic year 2026-2027. It is certified that all "
        "corrections/suggestions indicated for the Internal Assessment have been incorporated in the report "
        "deposited in the department library. The project report has been approved as it satisfies the "
        "academic requirements with respect to the project work prescribed for Bachelor of Engineering Degree.",
        size=12, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=36,
    )
    sig_tbl = doc.add_table(rows=1, cols=2)
    sig_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    sig_tbl.rows[0].cells[0].paragraphs[0].add_run(
        "Signature of the HOD\n\nDr. Bharath K\nProfessor & Head\nDept. of CSE-IC"
    ).font.size = Pt(11)
    p_right = sig_tbl.rows[0].cells[1].paragraphs[0]
    p_right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_right.add_run(
        "Signature of the Guide\n\nProf. Thejaswini N\nAssistant Professor\nDept. of CSE-IC"
    ).font.size = Pt(11)
    doc.add_page_break()

    # ------------------------------------------------------------------
    # ACKNOWLEDGEMENT
    # ------------------------------------------------------------------
    _add_p(doc, "ACKNOWLEDGEMENT", bold=True, size=15, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=14)
    _add_p(doc, "We sincerely owe our gratitude to all the persons who helped and guided us in completing this mini project work.")
    _add_p(doc, "We are thankful to Dr. Murali S, Principal, Maharaja Institute of Technology Mysore, for having supported us in our academic endeavors.")
    _add_p(doc, "We are extremely thankful to Dr. Bharath K, Professor and Head, Department of CSE-IoT & CyberSecurity including Blockchain Technology, for his valuable support and timely inquiries into the progress of the work.")
    _add_p(doc, "We are greatly indebted to our guide Prof. Thejaswini N, Assistant Professor, Department of CSE-IoT & CyberSecurity including Blockchain Technology, for the consistent co-operation and support.")
    _add_p(doc, "We are obliged to all teaching and non-teaching staff members, Department of CSE-IoT & CyberSecurity including Blockchain Technology, for the valuable information provided by them in their respective fields. We are grateful for their co-operation during the period of our mini project.", space_after=24)
    _add_p(
        doc,
        "Mohan Shetty (4MH24IC025)\nSanidhya S (4MH24IC039)\nSinchana D (4MH24IC045)",
        bold=True, align=WD_ALIGN_PARAGRAPH.RIGHT,
    )
    doc.add_page_break()

    # ------------------------------------------------------------------
    # ABSTRACT
    # ------------------------------------------------------------------
    _add_p(doc, "ABSTRACT", bold=True, size=15, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=14)
    _add_p(
        doc,
        "Open-source software and collaborative code repositories face growing risks of unauthorized code reuse, "
        "plagiarism, and false authorship claims. Traditional code similarity detectors operate centrally without "
        "providing verifiable, tamper-proof timestamped proof of authorship, while naive single-step blockchain "
        "registrations expose project hashes in the public mempool and are vulnerable to front-running attacks."
    )
    _add_p(
        doc,
        "This project presents CodeProof, a blockchain-based source-code originality checking and copyright "
        "management platform inspired by Jin and Ling (2025). CodeProof combines multi-language structural code "
        "analysis with a front-running-proof commit-reveal smart contract on Ethereum. Source files are parsed "
        "in memory using Python's built-in Abstract Syntax Tree (AST) and tree-sitter grammars for Java, "
        "JavaScript, C, and C++, and fingerprinted at three granularities: exact SHA-256 hash, structural hash "
        "(detecting renamed variables and functions), and MOSS-style winnowing over k-gram shingles (k=10, "
        "window=4) to detect partially edited code, optionally augmented with CodeBERT semantic embeddings."
    )
    _add_p(
        doc,
        "To protect privacy, source code is never stored on the server or on chain. Instead, only fingerprints, "
        "per-file hashes, and a SHA-256 Merkle root digest are computed, enabling single-file Merkle inclusion "
        "proofs without revealing other project files. Authorship registration uses a two-step commit-reveal "
        "protocol in Solidity (CodeProofRegistry.sol) signed directly by the developer's MetaMask wallet so the "
        "server never holds private keys and earlier commitments always defeat mempool front-runners."
    )
    _add_p(
        doc,
        "Implemented with Python (Flask), Web3.py, SQLite, and Solidity 0.8.24, and deployed publicly on "
        "Render with the smart contract live on Ethereum Sepolia, CodeProof achieves 100% detection on identical "
        "and renamed sample projects, only 0.002% false matches across 815,533 unrelated standard-library "
        "function pairs, and 131 passing automated tests including real blockchain front-running scenarios."
    )
    doc.add_page_break()

    # ------------------------------------------------------------------
    # CONTENTS
    # ------------------------------------------------------------------
    _add_p(doc, "CONTENTS", bold=True, size=15, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
    _table(
        doc,
        ["TITLE", "SECTION"],
        [
            ["ABSTRACT", "Preliminary"],
            ["Chapter 1: INTRODUCTION\n  Overview, Problem Statement, Existing System, Proposed System", "Chapter 1"],
            ["Chapter 2: LITERATURE SURVEY\n  Review of Literature Survey, Summary", "Chapter 2"],
            ["Chapter 3: SYSTEM ANALYSIS\n  Introduction, Study of Feasibility", "Chapter 3"],
            ["Chapter 4: SOFTWARE REQUIREMENT SPECIFICATION\n  Purpose, Scope, Overall Description, Functional, Non-Functional & System Requirements", "Chapter 4"],
            ["Chapter 5: SYSTEM DESIGN\n  Introduction, System Architecture, Methodology, Algorithms Used, Phase 3 Enhancements, Source Code", "Chapter 5"],
            ["Chapter 6: RESULTS\n  Live Deployment & Verification Screenshots", "Chapter 6"],
            ["CONCLUSION AND FUTURE ENHANCEMENT", "Closing"],
            ["BIBLIOGRAPHY", "References"],
        ],
    )
    doc.add_page_break()

    # ------------------------------------------------------------------
    # CHAPTER 1: INTRODUCTION
    # ------------------------------------------------------------------
    _chapter_title(doc, "CHAPTER 1", "INTRODUCTION")
    _section_heading(doc, "1.1 Overview")
    _add_p(
        doc,
        "Open-source software and academic/industry codebases rely heavily on shared libraries, public Git "
        "repositories, and rapid collaboration. While open sharing accelerates innovation, it also makes source "
        "code easy to copy, rename, or republish without attribution. Developers and student teams lack a "
        "lightweight, privacy-preserving mechanism that both detects reused code across languages and establishes "
        "an immutable timestamped ownership record."
    )
    _add_p(
        doc,
        "CodeProof addresses both needs in a single platform. It inspects uploaded archives, loose source files, "
        "or public GitHub repositories entirely in memory across five languages—Python, Java, JavaScript, C, and "
        "C++—and compares functions one-to-one using AST structural normalization, winnowing fingerprints, and "
        "Jaccard similarity. Once reviewed, the developer seals the project's Merkle root digest onto the "
        "CodeProofRegistry smart contract on Ethereum using MetaMask via a two-step commit-reveal protocol."
    )

    _section_heading(doc, "1.2 Problem Statement")
    _add_p(
        doc,
        "Software creators and researchers face three major problems when proving code originality and ownership: "
        "(1) simple text or hash comparisons fail as soon as variables are renamed, comments are altered, or "
        "functions are partially edited; (2) centralized plagiarism tools require storing raw source code on "
        "third-party servers, creating intellectual-property leakage risks; and (3) naive one-step blockchain "
        "registration exposes the project digest in the public mempool before mining, allowing attackers to "
        "front-run the transaction with a higher gas fee."
    )

    _section_heading(doc, "1.3 Existing System")
    _add_p(
        doc,
        "Existing code similarity systems such as MOSS and Dolos focus purely on offline or educational plagiarism "
        "comparison and offer no cryptographic ownership registry, public verification certificate, or "
        "single-file inclusion proof. Conversely, generic blockchain timestamping services store raw file hashes "
        "without structural similarity detection, cannot detect renamed or edited copies, and often rely on "
        "single-step registration calls vulnerable to mempool front-running."
    )

    _section_heading(doc, "1.4 Proposed System")
    _add_p(
        doc,
        "The proposed system, CodeProof, integrates multi-language AST structural fingerprinting with an "
        "Ethereum commit-reveal copyright registry. Key features include:"
    )
    _bullets(doc, [
        "Five-language analysis: Python via built-in AST; Java, JavaScript, C, and C++ via tree-sitter.",
        "Three-level per-function detection: Identical, Renamed copy, and Partly edited (winnowing k=10, w=4), plus optional CodeBERT AI embeddings.",
        "Privacy by design: Source code is processed in memory and discarded; only fingerprints and file hashes are stored.",
        "Front-running-proof registration: Two-step commit-reveal signed via MetaMask (CodeProofRegistry.sol).",
        "Single-file Merkle proofs, ownership transfer preserving the original registrant, live On-Chain Explorer, and printable QR-coded certificates & PDF similarity reports.",
    ])
    doc.add_page_break()

    # ------------------------------------------------------------------
    # CHAPTER 2: LITERATURE SURVEY
    # ------------------------------------------------------------------
    _chapter_title(doc, "CHAPTER 2", "LITERATURE SURVEY")
    _section_heading(doc, "2.1 Review of Literature Survey")
    _add_p(
        doc,
        "Jin and Ling (2025) proposed a blockchain-based copyright management scheme for open-source software "
        "and hardware designs in Tsinghua Science and Technology, combining code representation with similarity "
        "detection and consortium blockchain registration. CodeProof adapts this scheme to public Ethereum "
        "networks by pairing AST/tree-sitter function fingerprinting with MetaMask-signed commit-reveal records."
    )
    _add_p(
        doc,
        "Schleimer, Wilkerson, and Aiken (SIGMOD 2003) introduced the Winnowing algorithm for local document "
        "fingerprinting—the foundation of MOSS—guaranteeing detection of any shared substring exceeding the "
        "window threshold. Maertens et al. (SoftwareX 2024) demonstrated in Dolos that a unified tree-sitter "
        "tokenizer scales structural plagiarism detection cleanly across multiple programming languages."
    )
    _add_p(
        doc,
        "Eskandari, Moosavi, and Clark (Financial Cryptography 2019) analyzed mempool front-running attacks on "
        "public blockchains and established commit-reveal as an effective countermeasure. Meanwhile, transformer "
        "code models such as CodeBERT, GraphCodeBERT (Guo et al., ICLR 2021), and UniXcoder (Guo et al., ACL 2022) "
        "provide semantic code embeddings, though strict low-false-positive calibration keeps them as an auxiliary signal."
    )

    _section_heading(doc, "2.2 Summary")
    _add_p(
        doc,
        "The survey establishes that combining tree-sitter structural normalization, MOSS winnowing, Merkle "
        "inclusion proofs, and commit-reveal smart contracts overcomes the limitations of isolated plagiarism "
        "checkers and vulnerable one-step blockchain timestamping."
    )
    doc.add_page_break()

    # ------------------------------------------------------------------
    # CHAPTER 3: SYSTEM ANALYSIS
    # ------------------------------------------------------------------
    _chapter_title(doc, "CHAPTER 3", "SYSTEM ANALYSIS")
    _section_heading(doc, "3.1 Introduction")
    _add_p(
        doc,
        "System analysis evaluates the technical architecture, security constraints, and practical feasibility "
        "of CodeProof across its code-parsing pipeline, web server, database, and Ethereum Sepolia smart contract."
    )

    _section_heading(doc, "3.2 Study of Feasibility")
    _bullets(doc, [
        "Technical Feasibility: Built on mature open-source tools—Python 3.14, Flask, tree-sitter, Web3.py, py-solc-x, SQLite, and Solidity 0.8.24—with local Ganache support and public Sepolia deployment.",
        "Economic Feasibility: Uses free open-source dependencies, free-tier Render hosting, and free Ethereum Sepolia test ETH, resulting in zero deployment cost.",
        "Operational Feasibility: Clean browser interface with drag-and-drop/GitHub import, MetaMask prompts, public Explorer, and one-click PDF/QR verification.",
        "Legal & Privacy Feasibility: Source code is never persisted on disk or chain; only mathematical fingerprints and digests are recorded, with explicit human-review disclaimers.",
        "Schedule Feasibility: Modularly implemented across AST parsing, similarity scoring, commit-reveal smart contract, verification proofs, and automated testing.",
    ])
    doc.add_page_break()

    # ------------------------------------------------------------------
    # CHAPTER 4: SOFTWARE REQUIREMENT SPECIFICATION
    # ------------------------------------------------------------------
    _chapter_title(doc, "CHAPTER 4", "SOFTWARE REQUIREMENT SPECIFICATION")
    _section_heading(doc, "4.1 Purpose and Scope")
    _add_p(
        doc,
        "This SRS specifies the functional, non-functional, and environment requirements for CodeProof, covering "
        "user authentication, project upload/GitHub import, five-language AST fingerprinting, similarity reporting, "
        "commit-reveal registration, ownership transfer, single-file Merkle proofs, and public verification."
    )

    _section_heading(doc, "4.2 Overall Description")
    _add_p(
        doc,
        "CodeProof operates as a Flask web application connected to an Ethereum JSON-RPC node (Ganache locally "
        "or Sepolia via Alchemy/PublicNode in production). Users interact through any modern browser with MetaMask, "
        "while public visitors can verify projects, inspect certificates, or browse the On-Chain Explorer without an account."
    )

    _section_heading(doc, "4.3 Functional Requirements")
    _bullets(doc, [
        "Account Security: Signup, login, logout, PBKDF2/Werkzeug password hashing, CSRF protection, and 10-minute lockout after 5 failed login attempts.",
        "Code Ingestion: Upload loose files, ZIP archives (up to 50 MB / 5,000 files / 2 MB per file), or public GitHub repository URLs.",
        "Similarity Analysis: Extract functions/methods in Python, Java, JS, C, and C++; compute exact, structural, and winnowed matches; report containment and Jaccard scores.",
        "Blockchain Registration & Transfer: Prepare unsigned commit, reveal, and transferOwnership transactions for MetaMask; verify emitted events on chain.",
        "Verification & Proofs: Public digest/project verification (/verify), single-file Merkle inclusion proof download & verification (/verify/file), live On-Chain Explorer (/explorer), and QR-coded printable certificates (/certificate/<digest>).",
    ])

    _section_heading(doc, "4.4 Non-Functional Requirements")
    _bullets(doc, [
        "Privacy & Security: Zero source-code persistence; Content-Security-Policy (default-src 'self'), HttpOnly/SameSite/Secure cookies, and server never handles user private keys.",
        "Accuracy: Low false-positive calibration (0.002% false matches across 815,533 unrelated function pairs).",
        "Portability & Maintainability: Runs locally via Flask + Ganache or publicly on Render + Gunicorn + Sepolia via environment variables.",
    ])

    _section_heading(doc, "4.5 System Requirements")
    _table(
        doc,
        ["Component", "Specification"],
        [
            ["Runtime & Language", "Python 3.14, Solidity 0.8.24, Node.js (Ganache for local chain)"],
            ["Backend & Web3 Libraries", "Flask >= 3.1, Web3.py >= 8, py-solc-x >= 2.1, tree-sitter >= 0.25, segno, gunicorn"],
            ["Database & Storage", "SQLite (fingerprints, file hashes, reports; zero source code)"],
            ["Client Requirements", "Modern web browser with MetaMask extension (Sepolia testnet)"],
            ["Cloud Hosting", "Render.com (Free Web Service) + Sepolia RPC (Alchemy / PublicNode)"],
        ],
    )
    doc.add_page_break()

    # ------------------------------------------------------------------
    # CHAPTER 5: SYSTEM DESIGN
    # ------------------------------------------------------------------
    _chapter_title(doc, "CHAPTER 5", "SYSTEM DESIGN")
    _section_heading(doc, "5.1 Introduction")
    _add_p(
        doc,
        "CodeProof follows a three-layer architecture separating client-side MetaMask signing and visualization, "
        "Flask-based AST fingerprinting and verification logic, and SQLite + Ethereum Sepolia persistence."
    )

    _section_heading(doc, "5.2 System Architecture")
    _bullets(doc, [
        "Frontend & Wallet Layer: Web templates, drag-and-drop/GitHub upload, 3D dashboard visualizations, and MetaMask transaction signing (register.js).",
        "Backend & Analysis Layer: Project reader & Merkle tree (project.py), Python AST & tree-sitter tokenizers (analyzer.py, languages.py), fingerprinting & similarity (fingerprints.py, similarity.py), optional CodeBERT module (ai.py), and Web3 interface (chain.py).",
        "Data & Blockchain Layer: SQLite metadata storage (db.py) and CodeProofRegistry.sol deployed on Sepolia at 0xB61729EB06dEAEfec22E5AA84428E11611C31F91.",
    ])
    _figure(doc, figs.get("fe"), "Figure 5.2.1: CodeProof Frontend Workflow")
    _figure(doc, figs.get("be"), "Figure 5.2.2: CodeProof Backend Workflow")
    _figure(doc, figs.get("arch"), "Figure 5.2.3: CodeProof Three-Layer System Architecture")

    _section_heading(doc, "5.3 Methodology")
    _add_p(
        doc,
        "1. Ingestion & Normalization: Source files are read in memory with path-traversal protection and \\r\\n "
        "normalization. Each file produces a SHA-256 leaf hash and the sorted leaves build the project's Merkle root.\n"
        "2. Structural Tokenization: Comments, formatting, docstrings, type annotations, and optional braces are "
        "removed; identifiers are indexed sequentially by first appearance (ID0, ID1, ...).\n"
        "3. Multi-Tier Matching: Submitted sections are matched one-to-one against registered projects using exact "
        "hash, structural hash, winnowing Jaccard overlap (>= 0.3), and optional CodeBERT cosine (>= 0.997).\n"
        "4. Commit-Reveal Registration: The user commits keccak256(digest, wallet, salt) in block N and reveals "
        "(digest, salt, projectName) in a later block, anchoring ownership to the earlier commitment block."
    )

    _section_heading(doc, "5.4 Algorithms Used and Their Purpose")
    _add_p(
        doc,
        "CodeProof combines structural parsing, document fingerprinting, set similarity, cryptographic commitments, "
        "Merkle trees, and optional neural embeddings. Table 5.1 summarizes every algorithm used and its exact role:"
    )
    _table(
        doc,
        ["Algorithm / Primitive", "Module / File", "Where & Why It Is Used"],
        [
            ["Python AST Traversal (ast.parse)", "codeproof/analyzer.py",
             "Parses Python functions, methods, and top-level scripts into syntax nodes while ignoring comments, formatting, docstrings, and type annotations."],
            ["Tree-sitter Grammar Parsing", "codeproof/languages.py",
             "Parses Java, JavaScript, C, and C++ iteratively into uniform syntax token streams without hitting recursion limits."],
            ["Alpha-Renaming Normalization", "analyzer.py, languages.py",
             "Renumbers identifiers by first appearance (ID0, ID1, ...) and masks literal values (CONST:type) so renamed copies produce identical structural tokens."],
            ["SHA-256 Exact & Structural Hashing", "codeproof/fingerprints.py, project.py",
             "Computes exact_hash (whitespace/comment-free), structural_hash (rename-invariant), normalized file content_hash, and the project Merkle root."],
            ["MOSS Winnowing + BLAKE2b (k=10, w=4)", "codeproof/fingerprints.py",
             "Hashes 10-token shingles with 8-byte BLAKE2b and picks the rightmost minimum hash in every 4-hash window; catches any >=13-token shared run (0.002% FPR)."],
            ["Jaccard Similarity & Greedy 1-to-1 Matching", "codeproof/similarity.py",
             "Scores partial matches (threshold >= 0.30) and computes whole-project Jaccard |A n B| / |A u B| and containment shared / |submitted|."],
            ["SHA-256 Merkle Tree & Inclusion Proof", "codeproof/project.py, web.py",
             "Domain-separated leaves (0x00 || path || 0x00 || hash) and nodes (0x01 || left || right) allow proving one file belongs to a project without exposing others."],
            ["CodeBERT Cosine Similarity (threshold 0.997)", "codeproof/ai.py, similarity.py",
             "Optional semantic embedding check (evaluated alongside GraphCodeBERT and UniXcoder) to flag heavily rewritten code when hashing does not match."],
            ["Keccak-256 Commit-Reveal Protocol", "contracts/CodeProofRegistry.sol, chain.py",
             "Seals keccak256(abi.encode(digest, msg.sender, salt)) in block N before revealing in block > N, defeating mempool front-running attacks."],
            ["Adaptive Event-Log Chunking (Phase 3)", "codeproof/chain.py",
             "Queries ProjectRegistered logs in descending 5,000-block chunks (auto-halving down to 10 blocks and falling back to public RPC) so Explorer scales across long-lived Sepolia chains."],
            ["Security Primitives (PBKDF2/scrypt, HMAC, Sliding Window, QR)", "codeproof/web.py",
             "Salted password hashing, constant-time CSRF token validation, 5-attempt/10-min LoginLimiter, CSP headers, and SVG QR code generation (segno)."],
        ],
    )
    _add_p(
        doc,
        "Step-by-Step Winnowing & Multi-Level Detection Workflow:\n"
        "1. Filter functions/sections with at least MIN_TOKENS = 30 tokens.\n"
        "2. Compute exact_hash = SHA-256(exact_text) and structural_hash = SHA-256(normalized_tokens).\n"
        "3. Generate 10-token shingles (KGRAM_SIZE = 10), hash with 8-byte BLAKE2b, and select the rightmost minimum "
        "hash in each sliding window of WINDOW = 4 (GUARANTEE_THRESHOLD = 13 tokens).\n"
        "4. Pair sections greedily one-to-one by highest score: Exact (1.0), Renamed (1.0), Partly Edited "
        "(Jaccard >= 0.3), or AI (cosine >= 0.997).\n"
        "5. Compute project Jaccard similarity = shared / (|A| + |B| - shared) and containment = shared / |submitted|."
    )

    _section_heading(doc, "5.5 Phase 3 Enhancements (Working Demo & UI Upgrades)")
    _bullets(doc, [
        "3D AI Cybersecurity Dashboard UI: Upgraded the web interface with glassmorphic styling, a 3D holographic blockchain sphere canvas, interactive 3D Tree-sitter syntax tree viewer, Commit-Reveal status timeline, Ownership Transfer wallet graph, and 3D AI model comparison charts—all compliant with strict CSP (default-src 'self').",
        "Adaptive Sepolia Log Chunking (_fetch_registered_events in codeproof/chain.py): Resolves free-tier RPC eth_getLogs block-span caps (e.g., Alchemy 10-block limit and PublicNode 5,000-block limit) so On-Chain Explorer and Ownership Transfer stay live over weeks of Sepolia blocks.",
        "Live Cloud + Testnet Deployment: Hosted publicly on Render (https://codeproof-t4uh.onrender.com) with Gunicorn + Flask connected to CodeProofRegistry on Ethereum Sepolia (0xB61729EB06dEAEfec22E5AA84428E11611C31F91).",
    ])

    _section_heading(doc, "5.6 Source Code")
    _code_block(
        doc,
        "5.6.1 Smart Contract Commit-Reveal (contracts/CodeProofRegistry.sol)",
        """
function commitmentFor(bytes32 digest, address owner, bytes32 salt)
    public pure returns (bytes32)
{
    return keccak256(abi.encode(digest, owner, salt));
}

function commit(bytes32 commitment) external {
    if (commitment == bytes32(0)) revert EmptyValue();
    if (commitments[commitment].timestamp != 0) revert AlreadyCommitted();
    uint64 timestamp = uint64(block.timestamp);
    commitments[commitment] = Commitment(timestamp, uint64(block.number));
    emit Committed(commitment, msg.sender, timestamp);
}

function reveal(bytes32 digest, bytes32 salt, string calldata projectName) external {
    bytes32 key = commitmentFor(digest, msg.sender, salt);
    Commitment memory commitment = commitments[key];
    if (commitment.timestamp == 0) revert NoCommitment();
    if (block.number <= commitment.blockNumber) revert RevealTooEarly();
    delete commitments[key];
    Record storage existing = records[digest];
    if (existing.registrant != address(0) && existing.commitBlock <= commitment.blockNumber) {
        revert AlreadyRegistered(digest, existing.owner, existing.committedAt);
    }
    records[digest] = Record(
        msg.sender, msg.sender, commitment.timestamp, commitment.blockNumber, projectName
    );
    emit ProjectRegistered(digest, msg.sender, commitment.timestamp, projectName);
}
        """,
    )
    _code_block(
        doc,
        "5.6.2 Winnowing Fingerprinting (codeproof/fingerprints.py)",
        """
KGRAM_SIZE = 10
WINDOW = 4
MIN_TOKENS = 30

def winnow(tokens: list[str]) -> list[str]:
    hashes = _kgram_hashes(tokens)
    if len(hashes) <= WINDOW:
        return [f"{min(hashes):016x}"] if hashes else []
    selected = set()
    for start in range(len(hashes) - WINDOW + 1):
        window = hashes[start : start + WINDOW]
        smallest = min(window)
        selected.add(start + WINDOW - 1 - window[::-1].index(smallest))
    return sorted({f"{hashes[position]:016x}" for position in selected})
        """,
    )
    _code_block(
        doc,
        "5.6.3 Merkle Tree Inclusion Proof (codeproof/project.py)",
        """
def leaf_hash(path: str, content: bytes) -> bytes:
    return hashlib.sha256(b"\\x00" + path.encode("utf-8") + b"\\x00" + content).digest()

def root_from_proof(leaf: bytes, proof: list[dict]) -> bytes:
    current = leaf
    for step in proof:
        sibling = bytes.fromhex(step["hash"])
        current = _node(sibling, current) if step["side"] == "left" else _node(current, sibling)
    return current
        """,
    )
    doc.add_page_break()

    # ------------------------------------------------------------------
    # CHAPTER 6: RESULTS
    # ------------------------------------------------------------------
    _chapter_title(doc, "CHAPTER 6", "RESULTS")
    _add_p(
        doc,
        "CodeProof was evaluated on multi-language sample test suites, 30 Python standard-library modules "
        "(815,533 unrelated function pairs), 40 hand-written rewrite pairs, and 131 automated tests (including "
        "19 real Ganache front-running contract tests). The live web application is deployed on Render at "
        "https://codeproof-t4uh.onrender.com with the smart contract deployed on Ethereum Sepolia at "
        "0xB61729EB06dEAEfec22E5AA84428E11611C31F91."
    )
    _table(
        doc,
        ["Test Case (Compared vs. Original)", "Jaccard", "Code Matched", "Detection Type"],
        [
            ["Identical (Python)", "100%", "100%", "Identical"],
            ["Everything Renamed (Python)", "100%", "100%", "Renamed copy"],
            ["Renamed & Partly Edited (Python)", "45%", "62%", "Partly edited"],
            ["Unrelated Project (Python)", "0%", "0%", "None"],
            ["Renamed, Braces & Comments Changed (Java)", "100%", "100%", "Renamed / Partly edited"],
            ["Renamed, Braces & Comments Changed (JavaScript)", "100%", "100%", "Renamed / Partly edited"],
            ["JavaScript Compared with Java", "0%", "0%", "None (cross-language safe)"],
        ],
    )
    _add_p(
        doc,
        "False-Match Calibration: Out of 815,533 unrelated pairs across 1,314 standard-library functions, only "
        "16 pairs (0.002%) reached the 30% winnowing threshold. In AI model benchmarking (at 0.1% unrelated FPR), "
        "UniXcoder ranked rewrites above wrong pairs 96% of the time vs. 91% for GraphCodeBERT and 60% for CodeBERT."
    )
    for idx, cap in enumerate([
        "Fig 1: CodeProof Home Dashboard & Live Statistics",
        "Fig 2: Code Upload & Similarity Analysis Report",
        "Fig 3: MetaMask Commit-Reveal Registration on Sepolia",
        "Fig 4: Public On-Chain Explorer & Verification Result",
        "Fig 5: Printable Ownership Certificate with QR Code",
    ], start=1):
        _add_p(doc, f"[Insert Screenshot for {cap}]", italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
        _add_p(doc, cap, bold=True, size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
    doc.add_page_break()

    # ------------------------------------------------------------------
    # CONCLUSION AND FUTURE ENHANCEMENT
    # ------------------------------------------------------------------
    _chapter_title(doc, "CONCLUSION AND FUTURE ENHANCEMENT", "")
    _section_heading(doc, "Conclusion")
    _add_p(
        doc,
        "CodeProof successfully delivers a privacy-preserving, front-running-proof source-code originality and "
        "copyright management platform. By uniting multi-language AST/tree-sitter parsing, MOSS winnowing, "
        "Merkle single-file inclusion proofs, and Ethereum commit-reveal smart contracts, it enables developers "
        "to detect code reuse and establish verifiable timestamped ownership without exposing raw source code."
    )

    _section_heading(doc, "Future Enhancement")
    _bullets(doc, [
        "Higher-Rank AI Models: Upgrade the optional semantic detector from CodeBERT to UniXcoder or GraphCodeBERT on GPU-backed hosting.",
        "Adaptive Block-Chunked Explorer: Paginate eth_getLogs queries across large Sepolia block ranges for long-lived contracts.",
        "Additional Languages: Add tree-sitter grammars for Rust, Go, TypeScript, and Solidity.",
        "IDE & CI/CD Plugins: Integrate VS Code and GitHub Actions hooks for automated pre-release originality checks and registration.",
    ])
    doc.add_page_break()

    # ------------------------------------------------------------------
    # BIBLIOGRAPHY
    # ------------------------------------------------------------------
    _chapter_title(doc, "BIBLIOGRAPHY", "")
    _bullets(doc, [
        "Jin, Ling. 'A Blockchain-Based Copyright Management Scheme for Open-Source Software and Hardware Designs.' Tsinghua Science and Technology 30(3):1157-1173, 2025. doi:10.26599/TST.2023.9010112.",
        "Schleimer, S., Wilkerson, D. S., & Aiken, A. 'Winnowing: Local Algorithms for Document Fingerprinting.' ACM SIGMOD, 2003.",
        "Maertens, R., et al. 'Discovering and exploring cases of educational source code plagiarism with Dolos.' SoftwareX, 2024. doi:10.1016/j.softx.2024.101755.",
        "Eskandari, S., Moosavi, S., & Clark, J. 'SoK: Transparent Dishonesty: front-running attacks on Blockchain.' Financial Cryptography, 2019. arXiv:1902.05164.",
        "Guo, D., et al. 'GraphCodeBERT: Pre-training Code Representations with Data Flow.' ICLR, 2021. arXiv:2009.08366.",
        "Guo, D., et al. 'UniXcoder: Unified Cross-Modal Pre-training for Code Representation.' ACL, 2022. arXiv:2203.03850.",
        "Flask Web Framework Documentation: https://flask.palletsprojects.com",
        "Web3.py & Solidity Documentation: https://web3py.readthedocs.io | https://docs.soliditylang.org",
    ])

    doc.save(OUT_DOCX)
    print(f"Generated: {OUT_DOCX}")
    return OUT_DOCX


if __name__ == "__main__":
    build()
