import io
import zipfile
import pytest

from agentic.core.errors import AppError
from agentic.knowledge.ingestion.parsers import Segment, parse, scan
from agentic.knowledge.ingestion.preprocess import chunk_segments, classify, normalize_text
from agentic.knowledge.service import fuse_rrf




def test_scan_accepts_markdown_and_reports_detail():
    kind, detail = scan("handbook.md", b"# Title\n\nSome text.")
    assert kind == "text/markdown"
    assert "heuristic" in detail


def test_scan_rejects_unsupported_extension():
    with pytest.raises(AppError) as exc:
        scan("payload.exe", b"MZ....")
    assert exc.value.status_code == 415


def test_scan_blocks_executable_disguised_as_text_is_only_for_text_types():
    with pytest.raises(AppError) as exc:
        scan("notes.pdf", b"MZ\x90\x00 not a pdf")
    assert exc.value.code == "SCAN_BLOCKED"


def test_scan_rejects_docx_without_word_package():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("evil.txt", "x")
    with pytest.raises(AppError) as exc:
        scan("report.docx", buf.getvalue())
    assert exc.value.code == "SCAN_BLOCKED"


def test_parse_markdown_tracks_sections():
    segs = parse("text/markdown", b"# Leave\n\nSixteen weeks paid.\n\n## Travel\n\nBook early.")
    assert [(s.section, s.text) for s in segs] == [("Leave", "Sixteen weeks paid."), ("Travel", "Book early.")]


def test_parse_html_drops_scripts_and_keeps_headings():
    html = b"<html><script>alert(1)</script><h1>Sev</h1><p>Page on call in 15 minutes.</p></html>"
    segs = parse("text/html", html)
    assert all("alert" not in s.text for s in segs)
    assert segs[0].section == "Sev" and "15 minutes" in segs[0].text


def test_parse_docx_roundtrip(tmp_path):
    from docx import Document

    doc = Document()
    doc.add_heading("Travel", level=1)
    doc.add_paragraph("Hotels are capped at 220 USD per night.")
    path = tmp_path / "t.docx"
    doc.save(path)
    segs = parse("application/vnd.openxmlformats-officedocument.wordprocessingml.document", path.read_bytes())
    assert segs[0].section == "Travel"
    assert "220 USD" in segs[0].text


def test_normalize_removes_control_chars_and_collapses_space():
    assert normalize_text("a\x00b   c\r\n\r\n\r\n\r\nd") == "a b c\n\nd"


@pytest.mark.parametrize("text,level", [
    ("Plain public text about lunch.", "public"),
    ("This memo is INTERNAL ONLY for staff.", "internal"),
    ("CONFIDENTIAL roadmap details.", "confidential"),
    ("RESTRICTED compensation bands.", "restricted"),
    ("Card 4111 1111 1111 1111 on file.", "restricted"),
    ("Contact jane@example.com for access.", "internal"),
])
def test_classify_levels(text, level):
    assert classify([Segment(text=text)]).level == level


def test_classify_records_finding_types_not_values():
    verdict = classify([Segment(text="SSN 123-45-6789 appears here")])
    assert verdict.level == "restricted"
    assert "pii:national_id" in verdict.findings
    assert "123-45-6789" not in " ".join(verdict.findings)


def test_chunking_respects_target_and_keeps_provenance():
    text = " ".join(f"Sentence number {i} explains policy detail." for i in range(200))
    chunks = chunk_segments([Segment(text=text, page=3, section="Policy")], target=300, overlap=40)
    assert len(chunks) > 1
    assert all(len(c.content) <= 300 for c in chunks)
    assert all(c.page == 3 and c.section == "Policy" for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_chunk_rejects_overlap_not_smaller_than_target():
    with pytest.raises(ValueError):
        chunk_segments([Segment(text="x")], target=100, overlap=100)


def test_rrf_fuses_and_prefers_items_found_by_both_retrievers():
    vec = [{"chunk_id": "a", "document_id": "d", "file_name": "f.md", "chunk_index": 0, "page": None,
            "section": None, "content": "A", "classification": "internal", "vector_score": 0.9},
           {"chunk_id": "b", "document_id": "d", "file_name": "f.md", "chunk_index": 1, "page": None,
            "section": None, "content": "B", "classification": "internal", "vector_score": 0.5}]
    lex = [{"chunk_id": "b", "document_id": "d", "file_name": "f.md", "chunk_index": 1, "page": 2,
            "section": "S", "content": "B", "classification": "internal", "lexical_score": 0.7}]
    hits = fuse_rrf(vec, lex, top_k=2)
    assert hits[0]["chunk_id"] == "b"
    assert hits[0]["citation"] == "f.md, p.2 § S"

