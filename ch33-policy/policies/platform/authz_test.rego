package platform.authz_test

import rego.v1

import data.platform.authz

base_input := {
	"action": "tool.invoke",
	"subject": {
		"tenant_id": "t-acme",
		"roles": ["business_user"],
		"permissions": ["runs:read", "runs:create", "knowledge:read"],
	},
	"resource": {
		"type": "tool",
		"tenant_id": "t-acme",
		"risk": "read_only",
		"required_permissions": ["runs:read"],
		"enabled": true,
		"trust_level": "first_party",
	},
	"context": {"approved": false, "allowed_classifications": ["public", "internal"]},
}

test_read_only_tool_allowed_for_same_tenant if {
	authz.result.allow with input as base_input
}

test_cross_tenant_denied if {
	inp := object.union(base_input, {"resource": object.union(base_input.resource, {"tenant_id": "t-globex"})})
	not authz.result.allow with input as inp
	"tenant_mismatch" in authz.result.reasons with input as inp
}

test_disabled_tool_denied if {
	inp := object.union(base_input, {"resource": object.union(base_input.resource, {"enabled": false})})
	"tool_disabled" in authz.result.reasons with input as inp
}

test_missing_permission_denied if {
	inp := object.union(base_input, {"resource": object.union(base_input.resource, {"required_permissions": ["policies:read"]})})
	"missing_permissions" in authz.result.reasons with input as inp
}

test_external_write_requires_approval if {
	inp := object.union(base_input, {"resource": object.union(base_input.resource, {"risk": "external_write"})})
	"approval_required" in authz.result.reasons with input as inp
	not authz.result.allow with input as inp
}

test_external_write_allowed_after_approval if {
	inp := object.union(base_input, {
		"resource": object.union(base_input.resource, {"risk": "external_write"}),
		"context": {"approved": true, "allowed_classifications": ["internal"]},
	})
	authz.result.allow with input as inp
}

test_destructive_needs_platform_admin_even_when_approved if {
	inp := object.union(base_input, {
		"resource": object.union(base_input.resource, {"risk": "destructive"}),
		"context": {"approved": true, "allowed_classifications": []},
	})
	"high_impact_requires_platform_admin" in authz.result.reasons with input as inp
	not authz.result.allow with input as inp
}

test_restricted_document_denied_for_business_user if {
	inp := {
		"action": "knowledge.read",
		"subject": {"tenant_id": "t-acme", "roles": ["business_user"], "permissions": []},
		"resource": {"type": "document", "tenant_id": "t-acme", "classification": "restricted"},
		"context": {"approved": false, "allowed_classifications": ["public", "internal"]},
	}
	"classification_not_permitted" in authz.result.reasons with input as inp
}

test_untrusted_tool_denied if {
	inp := object.union(base_input, {"resource": object.union(base_input.resource, {"trust_level": "untrusted"})})
	"untrusted_tool" in authz.result.reasons with input as inp
}
