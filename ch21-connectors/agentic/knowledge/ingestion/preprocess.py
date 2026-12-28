"""Normalization, sensitivity classification and chunking (PRD-006: normalize, classify, chunk)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from agentic.knowledge.ingestion.parsers import Segment

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD = re.compile(r"\b(?:\d[ -]?){13,16}\b")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
_MARKERS = (
    ("restricted", re.compile(r"\bRESTRICTED\b")),
    ("confidential", re.compile(r"\bCONFIDENTIAL\b")),
    ("internal", re.compile(r"\bINTERNAL\s+ONLY\b", re.IGNORECASE)),
)
_RANK = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL.sub(" ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_segments(segments: list[Segment]) -> list[Segment]:
    out: list[Segment] = []
    for seg in segments:
        cleaned = normalize_text(seg.text)
        if cleaned:
            out.append(Segment(text=cleaned, page=seg.page, section=seg.section))
    return out


def _luhn(number: str) -> bool:
    digits = [int(c) for c in re.sub(r"\D", "", number)]
    if not 13 <= len(digits) <= 16:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


@dataclass(frozen=True)
class Classification:
    level: str
    findings: tuple[str, ...]  # finding TYPES only; matched values are never recorded


def classify(segments: list[Segment]) -> Classification:
    """Rule-based sensitivity classification. Returns the highest level found.

    Rules: explicit markers in the text, Social-Security-style numbers and Luhn-valid
    card numbers -> restricted/confidential; email addresses -> internal.
    """
    text = "\n".join(s.text for s in segments)
    level = "internal"
    findings: list[str] = []
    for name, pattern in _MARKERS:
        if pattern.search(text):
            findings.append(f"marker:{name}")
            if _RANK[name] > _RANK[level]:
                level = name
    if _SSN.search(text):
        findings.append("pii:national_id")
        level = "restricted"
    if any(_luhn(m.group(0)) for m in _CARD.finditer(text)):
        findings.append("pii:payment_card")
        level = "restricted"
    if _EMAIL.search(text):
        findings.append("pii:email")
    if not findings:
        level = "public"
    return Classification(level=level, findings=tuple(sorted(set(findings))))


@dataclass(frozen=True)
class Chunk:
    chunk_index: int
    content: str
    section: str | None
    page: int | None


def chunk_segments(segments: list[Segment], target: int = 800, overlap: int = 120) -> list[Chunk]:
    """Paragraph-aware chunking. Chunks never span two segments (page or section boundary)."""
    if target <= overlap:
        raise ValueError("target must be greater than overlap")
    chunks: list[Chunk] = []
    for seg in segments:
        buffer = ""
        for para in [p.strip() for p in seg.text.split("\n\n") if p.strip()]:
            for piece in _split_long(para, target):
                if buffer and len(buffer) + 2 + len(piece) > target:
                    chunks.append(Chunk(len(chunks), buffer, seg.section, seg.page))
                    carry = buffer[-overlap:].split(" ", 1)[-1] if overlap else ""
                    # The overlap is kept only when carry + piece still fits the target size.
                    buffer = f"{carry}\n\n{piece}" if carry and len(carry) + 2 + len(piece) <= target else piece
                else:
                    buffer = f"{buffer}\n\n{piece}".strip() if buffer else piece
        if buffer:
            chunks.append(Chunk(len(chunks), buffer, seg.section, seg.page))
    return chunks


def _split_long(text: str, target: int) -> list[str]:
    if len(text) <= target:
        return [text]
    pieces: list[str] = []
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        while len(sentence) > target:
            head, sentence = sentence[:target], sentence[target:]
            if current:
                pieces.append(current)
                current = ""
            pieces.append(head)
        if current and len(current) + 1 + len(sentence) > target:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces
