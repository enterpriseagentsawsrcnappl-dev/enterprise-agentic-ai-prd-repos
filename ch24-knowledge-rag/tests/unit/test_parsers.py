"""Scan and parse behaviour on real, small files built in memory or in tmp_path."""

import io
import zipfile

import pytest
from docx import Document

from agentic.core.errors import AppError
from agentic.knowledge.ingestion.parsers import Segment, parse, scan

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def make_pdf(pages):
    """Hand-built PDF with one Helvetica text line per page (an empty string gives a blank page)."""
    n = len(pages)
    objs = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: f"<< /Type /Pages /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(n))}] /Count {n} >>".encode(),
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    for i, text in enumerate(pages):
        page_id, content_id = 4 + 2 * i, 5 + 2 * i
        objs[page_id] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                         f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>").encode()
        stream = f"BT /F1 24 Tf 72 720 Td ({text}) Tj ET".encode()
        objs[content_id] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for num in sorted(objs):
        offsets[num] = len(out)
        out += f"{num} 0 obj\n".encode() + objs[num] + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for num in sorted(objs):
        out += f"{offsets[num]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def make_docx(tmp_path):
    doc = Document()
    doc.add_heading("Travel", level=1)
    doc.add_paragraph("Hotels are capped at 220 USD per night.")
    doc.add_paragraph("")  # empty paragraphs are skipped
    doc.add_paragraph("Flights need manager approval.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Grade"
    table.cell(0, 1).text = "Cap"
    table.cell(1, 0).text = "L3"
    table.cell(1, 1).text = "400"
    doc.add_heading("Leave", level=2)
    doc.add_paragraph("Sixteen weeks of paid leave.")
    path = tmp_path / "policy.docx"
    doc.save(path)
    return path.read_bytes()


# ---- scan ----------------------------------------------------------------

@pytest.mark.parametrize("name,kind", [
    ("HANDBOOK.MD", "text/markdown"),
    ("notes.markdown", "text/markdown"),
    ("readme.txt", "text/plain"),
    ("page.htm", "text/html"),
    ("page.html", "text/html"),
])
def test_scan_maps_extensions_case_insensitively(name, kind):
    assert scan(name, b"hello world")[0] == kind


def test_scan_pdf_requires_pdf_signature():
    kind, detail = scan("doc.pdf", make_pdf(["hi"]))
    assert kind == "application/pdf"
    assert "bytes=" in detail and "magic=ok" in detail
    with pytest.raises(AppError) as exc:
        scan("doc.pdf", b"not really a pdf")
    assert exc.value.code == "SCAN_BLOCKED"


def test_scan_rejects_empty_file_before_content_checks():
    with pytest.raises(AppError) as exc:
        scan("empty.md", b"")
    assert exc.value.code == "EMPTY_FILE" and exc.value.status_code == 422


@pytest.mark.parametrize("name,payload", [
    ("page.html", b"MZ\x90\x00 windows executable"),
    ("tool.pdf", b"\x7fELF binary"),
    ("data.docx", b"\xca\xfe\xba\xbe"),
    ("run.html", b"#!/bin/sh\necho hi"),
])
def test_scan_blocks_executable_signatures_for_non_text_types(name, payload):
    with pytest.raises(AppError) as exc:
        scan(name, payload)
    assert exc.value.code == "SCAN_BLOCKED"


def test_scan_allows_shebang_text_in_plain_text_and_markdown():
    assert scan("script-notes.txt", b"#!/bin/sh\nlist files")[0] == "text/plain"
    assert scan("howto.md", b"#!/bin/sh\nlist files")[0] == "text/markdown"


def test_scan_rejects_docx_that_is_not_a_zip_container():
    with pytest.raises(AppError) as exc:
        scan("report.docx", b"plain bytes, not a zip package")
    assert exc.value.code == "SCAN_BLOCKED"
    assert "not a valid zip" in exc.value.message


def test_scan_accepts_docx_package_with_document_part(tmp_path):
    kind, detail = scan("policy.docx", make_docx(tmp_path))
    assert kind == DOCX and "heuristic" in detail


def test_scan_rejects_zip_without_word_document_part():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("payload.bin", "x")
    with pytest.raises(AppError) as exc:
        scan("fake.docx", buf.getvalue())
    assert "word/document.xml" in exc.value.message


# ---- parse ---------------------------------------------------------------

def test_parse_pdf_yields_one_segment_per_non_blank_page():
    segs = parse("application/pdf", make_pdf(["Alpha policy", "", "Beta policy"]))
    assert [s.page for s in segs] == [1, 3]
    assert "Alpha" in segs[0].text and "Beta" in segs[1].text


def test_parse_docx_tracks_headings_paragraphs_and_tables(tmp_path):
    segs = parse(DOCX, make_docx(tmp_path))
    texts = [(s.section, s.text) for s in segs]
    assert ("Travel", "Hotels are capped at 220 USD per night.") in texts
    assert ("Travel", "Flights need manager approval.") in texts
    table_seg = next(s for s in segs if "Grade" in s.text)
    assert table_seg.text == "Grade | Cap\nL3 | 400"
    assert table_seg.section == "Travel"  # the table sits under "Travel", before the "Leave" heading
    assert segs[-1] == Segment(text="Sixteen weeks of paid leave.", section="Leave")
    assert all(s.text.strip() for s in segs)


def test_parse_html_extracts_text_with_section_and_skips_non_content_tags():
    html = (b"<html><head><style>p{color:red}</style></head><body>"
            b"<template>hidden</template><noscript>no js</noscript>"
            b"<h2>Expenses</h2><p>Keep receipts.</p><ul><li>Meals</li></ul>"
            b"<h3>Empty</h3><p>   </p><table><tr><td>Cell value</td></tr></table>"
            b"<pre>code block</pre><script>alert(1)</script></body></html>")
    segs = parse("text/html", html)
    texts = [s.text for s in segs]
    assert "Keep receipts." in texts and "Meals" in texts and "Cell value" in texts and "code block" in texts
    assert not any(t in texts for t in ("hidden", "no js", "alert(1)", "p{color:red}"))
    assert segs[0] == Segment(text="Keep receipts.", section="Expenses")
    cell = next(s for s in segs if s.text == "Cell value")
    assert cell.section == "Empty"  # a heading with text always starts a new section


def test_parse_html_heading_without_body_still_updates_section_for_following_items():
    segs = parse("text/html", b"<h1>One</h1><h2>Two</h2><li>item</li>")
    assert segs == [Segment(text="item", page=None, section="Two")]


def test_parse_markdown_splits_on_blank_lines_and_headings():
    md = b"Intro line one\nintro line two\n\n# Part A\n\nBody A.\n\n\n## Part B\nBody B line 1\nBody B line 2\n"
    segs = parse("text/markdown", md)
    assert segs == [
        Segment(text="Intro line one\nintro line two", section=None),
        Segment(text="Body A.", section="Part A"),
        Segment(text="Body B line 1\nBody B line 2", section="Part B"),
    ]


def test_parse_markdown_ignores_whitespace_only_sections():
    assert parse("text/markdown", b"# Only a heading\n\n   \n") == []


def test_parse_unknown_type_falls_back_to_text_and_replaces_bad_utf8():
    segs = parse("text/plain", b"caf\xc3\xa9 \xff bad byte\n\nsecond")
    assert len(segs) == 2
    assert "�" in segs[0].text and segs[0].text.startswith("café")
    assert segs[1].text == "second"
