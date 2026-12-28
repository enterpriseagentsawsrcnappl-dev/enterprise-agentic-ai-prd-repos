"""Agent template registry: maps a template name to its LangGraph builder and default configuration.

One module per agent (research_agent.py, workflow_agent.py, knowledge_assistant.py).
This repo ships the research and knowledge templates. Other templates (the workflow agent
lives in ch20-workflows) are added by the host with register_template(), so this repo never
imports another chapter's code.
"""

from __future__ import annotations

from types import ModuleType
from typing import Any

from agentic.agents import knowledge_assistant, research_agent

TEMPLATES: dict[str, ModuleType] = {
    research_agent.TEMPLATE: research_agent,
    knowledge_assistant.TEMPLATE: knowledge_assistant,
}


def register_template(module: ModuleType) -> None:
    """Add a template module under its TEMPLATE name. Registering the same module twice is harmless."""
    TEMPLATES[module.TEMPLATE] = module

TEMPLATE_TOOLS: dict[str, list[str]] = {
    "research": ["knowledge.search"],
    "workflow": ["tickets.search", "tickets.create", "tickets.notify_stakeholder"],
    "knowledge": ["knowledge.search"],
}

# ADR-002 parity matrix: which frameworks can run which template in this release.
FRAMEWORK_SUPPORT: dict[str, frozenset[str]] = {
    "langgraph": frozenset({"research", "workflow", "knowledge"}),
    "strands": frozenset({"knowledge"}),
}


def default_configuration(template: str) -> dict[str, Any]:
    module = TEMPLATES[template]
    return {
        "system_prompt": module.DEFAULT_SYSTEM_PROMPT,
        "tools": list(TEMPLATE_TOOLS[template]),
        "max_steps": 8,
        "token_budget": 20000,
        "memory_enabled": True,
        "knowledge_collection_ids": [],
    }


def supports(framework: str, template: str) -> bool:
    return template in FRAMEWORK_SUPPORT.get(framework, frozenset())
