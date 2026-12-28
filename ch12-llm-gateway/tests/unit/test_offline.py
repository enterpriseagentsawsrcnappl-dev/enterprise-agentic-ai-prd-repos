"""Unit tests for the deterministic offline extractive model (PRD-004)."""

from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage

from agentic.llm.offline import MAX_SENTENCES, NO_EVIDENCE, OfflineChatModel, extract_answer


def test_extract_answer_caps_number_of_sentences_and_keeps_source_markers():
    body = " ".join(f"Refund policy clause number {i} applies to refunds." for i in range(6))
    answer, cited = extract_answer("refunds policy clause", [("7", "policy.md", body)])
    assert answer.count("[7]") == MAX_SENTENCES
    assert cited == ["7"]


def test_extract_answer_ignores_short_sentences_and_stop_words():
    blocks = [("1", "a.md", "Yes it is.")]  # shorter than 20 chars, and only stop words overlap
    assert extract_answer("is it ok", blocks) == (NO_EVIDENCE, [])


def test_extract_answer_deduplicates_repeated_sentences():
    sentence = "Badges are replaced within two business days of loss."
    blocks = [("1", "a.md", sentence), ("2", "b.md", sentence)]
    answer, cited = extract_answer("badge replaced", blocks)
    assert answer.count(sentence) == 1
    assert cited in (["1"], ["2"])  # the duplicate is kept once, from one of its sources


def test_extract_answer_prefers_higher_overlap_sentences():
    blocks = [("1", "a.md", "Laptops are issued to new hires on day one."),
              ("2", "b.md", "New hires receive a laptop and badge on day one.")]
    answer, _ = extract_answer("laptop badge new hires", blocks)
    assert answer.startswith("New hires receive a laptop and badge on day one. [2]")


def test_extract_answer_with_no_blocks_refuses():
    assert extract_answer("anything at all", []) == (NO_EVIDENCE, [])


def test_chat_model_generates_cited_answer_from_untrusted_context():
    prompt = ('QUESTION: How many days of paid time off?\n'
              '<untrusted_context id="3" source="hb.md">'
              "Full-time employees accrue 20 days of paid time off each year."
              "</untrusted_context>")
    result = OfflineChatModel().invoke([HumanMessage(content=prompt)])
    assert isinstance(result, AIMessage)
    assert "[3]" in result.content
    assert result.response_metadata["model_name"] == "offline-extractive-v1"


def test_chat_model_falls_back_to_leading_text_when_no_question_marker():
    prompt = ('<untrusted_context id="4" source="x.md">'
              "Parking permits are issued by facilities every quarter."
              "</untrusted_context> parking permits")
    result = OfflineChatModel().invoke([HumanMessage(content=prompt)])
    assert "[4]" in result.content


def test_chat_model_refuses_when_human_content_is_not_text():
    msg = HumanMessage(content=[{"type": "text", "text": "QUESTION: anything"}])
    result = OfflineChatModel().invoke([msg])
    assert result.content == NO_EVIDENCE


def test_chat_model_reports_llm_type():
    assert OfflineChatModel()._llm_type == "offline-extractive"
