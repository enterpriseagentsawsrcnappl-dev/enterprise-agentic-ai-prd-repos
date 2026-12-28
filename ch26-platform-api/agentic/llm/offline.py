"""Offline chat model: a deterministic LangChain BaseChatModel for local development, CI and the demo.

It is NOT a language model. It performs extractive answering: it selects the sentences
from the <untrusted_context> blocks that share the most terms with the question, and
cites them by their [n] marker. It exists so the whole platform (graphs, approvals,
citations, evaluations) runs without cloud credentials. The UI and /v1/meta/build label
it clearly as "offline-extractive".
"""

from __future__ import annotations

import re
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult

_CONTEXT = re.compile(r'<untrusted_context id="(\d+)" source="([^"]*)">(.*?)</untrusted_context>', re.S)
_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset("a an and are as at be by can do does for from how i in is it of on or the to what when which who why with".split())
MAX_SENTENCES = 3

NO_EVIDENCE = "I could not find supporting evidence for this question in the approved knowledge base."


def _terms(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP and len(w) > 1}


def extract_answer(question: str, context_blocks: list[tuple[str, str, str]]) -> tuple[str, list[str]]:
    """Return (answer, cited_ids). Each selected sentence keeps the [n] id of its source block."""
    q_terms = _terms(question)
    scored: list[tuple[int, float, str, str]] = []
    for block_id, _source, body in context_blocks:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
            sentence = sentence.strip()
            if len(sentence) < 20:
                continue
            overlap = len(q_terms & _terms(sentence))
            if overlap:
                scored.append((overlap, -len(sentence), block_id, sentence))
    if not scored:
        return NO_EVIDENCE, []
    scored.sort(reverse=True)
    chosen: list[tuple[str, str]] = []
    seen: set[str] = set()
    for _overlap, _len, block_id, sentence in scored:
        if sentence in seen:
            continue
        seen.add(sentence)
        chosen.append((block_id, sentence))
        if len(chosen) == MAX_SENTENCES:
            break
    answer = " ".join(f"{s} [{b}]" for b, s in chosen)
    return answer, sorted({b for b, _ in chosen})


class OfflineChatModel(BaseChatModel):
    model_name: str = "offline-extractive-v1"

    @property
    def _llm_type(self) -> str:
        return "offline-extractive"

    def _generate(self, messages: list[BaseMessage], stop: list[str] | None = None, **kwargs: Any) -> ChatResult:
        human = next((m for m in reversed(messages) if isinstance(m, HumanMessage)), None)
        text = human.content if human is not None and isinstance(human.content, str) else ""
        question_match = re.search(r"QUESTION:\s*(.*?)(?:\n|$)", text)
        question = question_match.group(1).strip() if question_match else text.strip()[:500]
        blocks = [(m.group(1), m.group(2), m.group(3).strip()) for m in _CONTEXT.finditer(text)]
        answer, _cited = extract_answer(question, blocks)
        message = AIMessage(content=answer, response_metadata={"model_name": self.model_name})
        return ChatResult(generations=[ChatGeneration(message=message)])
