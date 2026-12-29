from agentic.agents import registry
from agentic.agents.registry import TEMPLATES, default_configuration
from agentic.workflows import workflow_agent


def test_workflow_template_can_be_registered_by_the_host():
    registry.register_template(workflow_agent)
    assert TEMPLATES["workflow"] is workflow_agent


def test_workflow_default_configuration_includes_ticket_creation():
    registry.register_template(workflow_agent)
    assert set(default_configuration("workflow")["tools"]) >= {"tickets.create"}
