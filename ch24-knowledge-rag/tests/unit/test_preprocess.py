"""Normalisation, sensitivity classification and chunking (PRD-006 normalize / classify / chunk)."""

import pytest

from agentic.knowledge.ingestion.parsers import Segment
from agentic.knowledge.ingestion.preprocess import (
    _luhn,
    _split_long,
    chunk_segments,
    classify,
    normalize_segments,
    normalize_text,
)


# ---- normalisation -------------------------------------------------------

def test_normalize_text_applies_nfkc_and_strips_edges():
    assert normalize_text("  ﬁnance  plan  ") == "finance plan"


def test_normalize_text_unifies_line_endings_and_caps_blank_runs():
    assert normalize_text("a\r\nb\rc\n\n\n\nd") == "a\nb\nc\n\nd"


def test_normalize_segments_keeps_metadata_and_drops_blank_segments():
    segs = [Segment(text="\x00\x01   ", page=1), Segment(text=" kept ", page=2, section="S")]
    assert normalize_segments(segs) == [Segment(text="kept", page=2, section="S")]


# ---- Luhn ----------------------------------------------------------------

@pytest.mark.parametrize("number,valid", [
    ("4111 1111 1111 1111", True),
    ("5555-5555-5555-4444", True),  # exercises the doubled-digit > 9 branch
    ("4111 1111 1111 1112", False),
    ("1234", False),  # too short to be a card number
    ("1" * 17, False),  # too long
])
def test_luhn_check(number, valid):
    assert _luhn(number) is valid


# ---- classification ------------------------------------------------------

def _level(text):
    return classify([Segment(text=text)])


def test_classify_public_text_has_no_findings():
    verdict = _level("Lunch is served at noon.")
    assert verdict.level == "public" and verdict.findings == ()


def test_classify_marker_strength_is_ordered_and_highest_wins():
    verdict = _level("INTERNAL ONLY memo, CONFIDENTIAL and RESTRICTED sections")
    assert verdict.level == "restricted"
    assert verdict.findings == ("marker:confidential", "marker:internal", "marker:restricted")


def test_classify_internal_only_marker_is_case_insensitive():
    assert _level("internal only, do not forward").level == "internal"


def test_classify_national_id_pattern_is_restricted():
    verdict = _level("Employee 123-45-6789 requested leave")
    assert verdict.level == "restricted"
    assert "pii:national_id" in verdict.findings


def test_classify_luhn_valid_card_is_restricted_but_invalid_number_is_not():
    assert _level("Card 4111 1111 1111 1111 on file").level == "restricted"
    assert _level("Order reference 4111 1111 1111 1112").level == "public"


def test_classify_email_is_internal_without_upgrading_public_text():
    verdict = _level("Contact jane.doe+ops@example.com for access")
    assert verdict.level == "internal"
    assert verdict.findings == ("pii:email",)


def test_classify_combines_segments_before_matching():
    segs = [Segment(text="RESTRICTED"), Segment(text="ordinary text")]
    assert classify(segs).level == "restricted"


# ---- chunking ------------------------------------------------------------

def test_chunk_segments_rejects_overlap_not_smaller_than_target():
    with pytest.raises(ValueError):
        chunk_segments([Segment(text="x")], target=100, overlap=100)


def test_chunk_segments_empty_input_yields_no_chunks():
    assert chunk_segments([]) == []
    assert chunk_segments([Segment(text="\n\n  \n\n")]) == []


def test_short_segments_become_one_chunk_each_and_keep_page_and_section():
    chunks = chunk_segments([Segment(text="one", section="A"), Segment(text="two", page=3)])
    assert [(c.chunk_index, c.content, c.section, c.page) for c in chunks] == [
        (0, "one", "A", None),
        (1, "two", None, 3),
    ]


def test_long_segment_is_split_into_bounded_overlapping_chunks():
    paragraphs = [f"Sentence number {i} has some words in it." for i in range(40)]
    chunks = chunk_segments([Segment(text="\n\n".join(paragraphs), page=2, section="S")])
    assert len(chunks) > 1
    assert all(len(c.content) <= 800 for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert all(c.page == 2 and c.section == "S" for c in chunks)
    # The overlap carries the tail of one chunk into the start of the next (the partial first word is dropped).
    assert chunks[1].content.startswith("number 16 has some words in it.")
    assert chunks[0].content.endswith("Sentence number 18 has some words in it.")


def test_chunks_never_span_two_segments():
    chunks = chunk_segments([Segment(text="alpha " * 10), Segment(text="beta " * 10)])
    assert all("alpha" not in c.content or "beta" not in c.content for c in chunks)


def test_oversized_single_token_is_hard_split_and_keeps_overlap_on_the_last_piece():
    chunks = chunk_segments([Segment(text="a" * 2000)])
    # 800 + 800 + 400 from the hard split; the tail chunk carries the 120-char overlap from the previous one.
    assert [len(c.content) for c in chunks] == [800, 800, 522]
    assert all(len(c.content) <= 800 for c in chunks)


def test_split_long_returns_text_unchanged_when_it_fits():
    assert _split_long("fits easily", 800) == ["fits easily"]


def test_split_long_packs_sentences_up_to_target():
    sentences = " ".join(f"Sentence {i} ends here." for i in range(200))
    pieces = _split_long(sentences, 300)
    assert all(len(p) <= 300 for p in pieces)
    assert " ".join(pieces).split() == sentences.split()  # no words lost or reordered


def test_split_long_flushes_pending_sentence_before_hard_splitting_an_oversized_one():
    pieces = _split_long("Short opener. " + "b" * 900, 800)
    assert pieces[0] == "Short opener."
    assert [len(p) for p in pieces[1:]] == [800, 100]
