"""Regenerate the binary synthetic samples (DOCX and PDF) used by the demo seed and the tests.

Run from the project root:  python scripts/build_samples.py
All content is fictional (Acme Corp).
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "samples" / "docs"


def make_docx(path: Path) -> None:
    from docx import Document

    doc = Document()
    doc.add_heading("Travel policy", level=1)
    doc.add_paragraph("Book flights through the corporate travel portal before any trip is confirmed.")
    doc.add_heading("Hotels", level=2)
    doc.add_paragraph("Hotels are capped at 220 USD per night in major cities. Upgrades require director approval.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Region"
    table.cell(0, 1).text = "Nightly cap (USD)"
    table.cell(1, 0).text = "Europe"
    table.cell(1, 1).text = "200"
    doc.save(path)


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(path: Path, lines: list[str]) -> None:
    """Write a minimal single-page text PDF with a correct cross-reference table."""
    body = "BT /F1 12 Tf 72 720 Td " + " ".join(f"({_pdf_escape(l)}) Tj 0 -18 Td" for l in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(body)} >>\nstream\n{body}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = "%PDF-1.4\n"
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(out.encode("latin-1")))
        out += f"{number} 0 obj\n{obj}\nendobj\n"
    xref = len(out.encode("latin-1"))
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    path.write_bytes(out.encode("latin-1"))


if __name__ == "__main__":
    make_docx(ROOT / "travel-policy.docx")
    make_pdf(ROOT / "benefits-summary.pdf", [
        "Acme Corp Benefits Summary",
        "Medical, dental and vision coverage starts on the first day of employment.",
        "Retirement matching is 4 percent of base salary after one year of service.",
    ])
    print("samples written")
