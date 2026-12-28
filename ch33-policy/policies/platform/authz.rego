package platform.authz

# Policy decision point bundle (PRD-010). Versioned: bump policy_version with every change
# and run `opa test policies` in CI before a bundle is signed and published.
#
# Input contract (built by backend/policy/pdp.py):
#   input.action                      "tool.invoke" | "tool.discover" | "knowledge.read" | "agent.publish"
#   input.subject.tenant_id           tenant of the caller (from verified token claims)
#   input.subject.roles               RBAC roles
#   input.subject.permissions         permissions derived from roles
#   input.resource.tenant_id          tenant that owns the resource
#   input.resource.type               "tool" | "document" | "agent"
#   input.resource.risk               read_only | internal_write | external_write | destructive | financial
#   input.resource.required_permissions
#   input.resource.enabled            boolean (tool enablement for the tenant)
#   input.resource.trust_level        first_party | approved_third_party | untrusted
#   input.resource.classification     public | internal | confidential | restricted (documents)
#   input.context.approved            true only when a human approval gate has passed
#   input.context.allowed_classifications  list, derived from the caller's roles

import rego.v1

policy_version := "2026.12.1"

default allow := false

side_effect_risks := {"internal_write", "external_write"}
high_impact_risks := {"destructive", "financial"}

deny_reasons contains "tenant_mismatch" if input.subject.tenant_id != input.resource.tenant_id

deny_reasons contains "tool_disabled" if input.resource.enabled == false

deny_reasons contains "untrusted_tool" if input.resource.trust_level == "untrusted"

deny_reasons contains "missing_permissions" if {
	some p in input.resource.required_permissions
	not p in input.subject.permissions
}

deny_reasons contains "classification_not_permitted" if {
	input.action == "knowledge.read"
	not input.resource.classification in input.context.allowed_classifications
}

deny_reasons contains "approval_required" if {
	input.action == "tool.invoke"
	input.resource.risk in side_effect_risks
	input.context.approved != true
}

deny_reasons contains "high_impact_requires_platform_admin" if {
	input.action == "tool.invoke"
	input.resource.risk in high_impact_risks
	not "platform_admin" in input.subject.roles
}

deny_reasons contains "high_impact_requires_approval" if {
	input.action == "tool.invoke"
	input.resource.risk in high_impact_risks
	input.context.approved != true
}

allow if {
	count(deny_reasons) == 0
}

reasons := sort([r | some r in deny_reasons])

result := {
	"allow": allow,
	"reasons": reasons,
	"policy_version": policy_version,
}
