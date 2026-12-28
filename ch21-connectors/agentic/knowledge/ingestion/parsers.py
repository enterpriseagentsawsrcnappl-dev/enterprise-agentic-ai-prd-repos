"""Content-type detection and parsing (PRD-006: scan -> parse).

Type is decided from the file extension AND the leading bytes, so a renamed
executable or a zip disguised as a PDF is rejected before any parser runs.
Supported: PDF, DOCX, HTML, Markdown, plain text.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass

from bs4 import BeautifulSoup

from agentic.core.errors import AppError

_BLOCKED_MAGIC = (b"MZ", b"\x7fELF", b"\xca\xfe\xba\xbe", b"#!")


@dataclass(frozen=True)
class Segment:
    text: str
    page: int | None = None
    section: str | None = None


_EXT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".html": "text/html",
    ".htm": "text/html",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".txt": "text/plain",
}


def scan(file_name: str, data: bytes) -> tuple[str, str]:
    """Return (kind, detail). Raises AppError on unsupported or blocked content."""
    lower = file_name.lower()
    ext = next((e for e in _EXT_TYPES if lower.endswith(e)), None)
    if ext is None:
        raise AppError(415, "UNSUPPORTED_MEDIA_TYPE", f"File type for '{file_name}' is not supported",
                       {"supported": sorted(_EXT_TYPES)})
    if not data:
        raise AppError(422, "EMPTY_FILE", "The uploaded file is empty")
    for magic in _BLOCKED_MAGIC:
        if data.startswith(magic) and ext not in (".md", ".markdown", ".txt"):
            raise AppError(422, "SCAN_BLOCKED", "Content signature does not match an allowed document type")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise AppError(422, "SCAN_BLOCKED", "PDF signature missing; file rejected")
    if ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise AppError(422, "SCAN_BLOCKED", "DOCX package is missing word/document.xml")
        except zipfile.BadZipFile as exc:
            raise AppError(422, "SCAN_BLOCKED", "DOCX container is not a valid zip package") from exc
    kind = _EXT_TYPES[ext]
    detail = f"type={kind} bytes={len(data)} magic=ok; heuristic signature scan only (no AV engine configured)"
    return kind, detail


def parse(content_type: str, data: bytes) -> list[Segment]:
    if content_type == "application/pdf":
        return _parse_pdf(data)
    if content_type.endswith("wordprocessingml.document"):
        return _parse_docx(data)
    if content_type == "text/html":
        return _parse_html(data)
    return _parse_markdown_text(data.decode("utf-8", errors="replace"))


def _parse_pdf(data: bytes) -> list[Segment]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    out: list[Segment] = []
    for number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            out.append(Segment(text=text, page=number))
    return out


def _parse_docx(data: bytes) -> list[Segment]:
    from docx import Document
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(io.BytesIO(data))
    section: str | None = None
    out: list[Segment] = []
    # Walk the body in document order so a table is attributed to the heading above it, not the last one.
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            para = Paragraph(child, doc)
            text = para.text.strip()
            if not text:
                continue
            style = para.style.name if para.style is not None else ""
            if style.lower().startswith("heading") or style == "Title":
                section = text
                continue
            out.append(Segment(text=text, section=section))
        elif child.tag == qn("w:tbl"):
            table = Table(child, doc)
            rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
            if rows:
                out.append(Segment(text="\n".join(rows), section=section))
    return out


def _parse_html(data: bytes) -> list[Segment]:
    soup = BeautifulSoup(data, "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    section: str | None = None
    out: list[Segment] = []
    for node in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "pre", "td"]):
        text = node.get_text(" ", strip=True)
        if not text:
            continue
        if node.name.startswith("h"):
            section = text
        else:
            out.append(Segment(text=text, section=section))
    return out


def _parse_markdown_text(text: str) -> list[Segment]:
    section: str | None = None
    out: list[Segment] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            out.append(Segment(text="\n".join(buffer).strip(), section=section))
            buffer.clear()

    for line in text.splitlines():
        heading = re.match(r"^#{1,6}\s+(.*)$", line)
        if heading:
            flush()
            section = heading.group(1).strip()
            continue
        if not line.strip():
            flush()
            continue
        buffer.append(line)
    flush()
    return [s for s in out if s.text]
