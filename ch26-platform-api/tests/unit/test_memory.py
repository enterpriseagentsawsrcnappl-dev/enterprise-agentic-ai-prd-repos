"""Agent memory: list, write, export, erase and the tenant switch (routes/memory.py)."""

from __future__ import annotations

from tests.unit.platform_fakes import OTHER_USER_ID, TENANT_ID, USER_ID, memory_row, page

MEMORY = "/v1/memory"
BODY = {"principal_id": USER_ID, "memory_type": "semantic", "content": {"fact": "Prefers metric units"},
        "provenance": {"source": "chat", "confidence": 0.9}}


def test_list_defaults_to_callers_own_memory(client, container, auth):
    container.memory.list.return_value = page([memory_row()])
    r = client.get(MEMORY, headers=auth("business_user"))
    assert r.status_code == 200
    assert r.json()["items"][0]["memory_type"] == "semantic"
    kwargs = container.memory.list.call_args.kwargs
    assert kwargs["principal_id"] == USER_ID and kwargs["tenant_id"] == TENANT_ID


def test_list_for_another_principal_is_forbidden_without_governance(client, container, auth):
    r = client.get(f"{MEMORY}?principal_id={OTHER_USER_ID}", headers=auth("business_user"))
    assert r.status_code == 403
    assert r.json()["message"] == "You may only access your own memory"
    container.memory.list.assert_not_called()


def test_security_admin_may_list_any_principal(client, container, auth):
    container.memory.list.return_value = page([memory_row(OTHER_USER_ID)], next_cursor="next")
    r = client.get(f"{MEMORY}?principal_id={OTHER_USER_ID}&memory_type=semantic&limit=5&cursor=c",
                   headers=auth("security_admin"))
    assert r.status_code == 200 and r.json()["next_cursor"] == "next"
    kwargs = container.memory.list.call_args.kwargs
    assert kwargs["principal_id"] == OTHER_USER_ID and kwargs["memory_type"] == "semantic"
    assert kwargs["limit"] == 5 and kwargs["cursor"] == "c"


def test_governance_reader_without_principal_sees_tenant_scope(client, container, auth):
    container.memory.list.return_value = page([])
    r = client.get(MEMORY, headers=auth("sre", "security_admin"))
    assert r.status_code == 200
    assert container.memory.list.call_args.kwargs["principal_id"] is None


def test_list_rejects_unknown_memory_type(client, auth):
    assert client.get(f"{MEMORY}?memory_type=dreams", headers=auth("business_user")).status_code == 422


def test_list_requires_memory_read(client, auth):
    assert client.get(MEMORY, headers=auth("sre")).status_code == 403


def test_write_semantic_memory_audits_with_provenance(client, container, auth):
    container.memory.write.return_value = memory_row()
    r = client.post(MEMORY, headers=auth("business_user", "security_admin"), json=BODY)
    assert r.status_code == 201
    kwargs = container.memory.write.call_args.kwargs
    assert kwargs["principal_id"] == USER_ID and kwargs["memory_type"] == "semantic"
    assert kwargs["provenance"] == {"source": "chat", "confidence": 0.9}
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "memory.written" and audit["event"]["memory_type"] == "semantic"


def test_write_requires_memory_write_permission(client, container, auth):
    assert client.post(MEMORY, headers=auth("business_user"), json=BODY).status_code == 403
    container.memory.write.assert_not_called()


def test_write_requires_fact_string(client, container, auth):
    body = dict(BODY, content={"fact": 42})
    r = client.post(MEMORY, headers=auth("security_admin"), json=body)
    assert r.status_code == 422 and r.json()["message"] == "content.fact must be a string"
    container.memory.write.assert_not_called()


def test_write_requires_provenance_source_and_confidence(client, container, auth):
    body = dict(BODY, provenance={"source": "chat"})
    r = client.post(MEMORY, headers=auth("security_admin"), json=body)
    assert r.status_code == 422 and "provenance requires" in r.json()["message"]


def test_export_returns_all_records_and_audits_count(client, container, auth):
    container.memory.export.return_value = [memory_row()]
    r = client.get(f"{MEMORY}/principals/{USER_ID}/export", headers=auth("business_user"))
    assert r.status_code == 200
    body = r.json()
    assert body["principal_id"] == USER_ID and len(body["records"]) == 1
    assert container.audit.record.call_args.kwargs["event"] == {"records": 1}
    assert container.audit.record.call_args.kwargs["action"] == "memory.exported"


def test_export_of_another_principal_is_forbidden(client, container, auth):
    r = client.get(f"{MEMORY}/principals/{OTHER_USER_ID}/export", headers=auth("business_user"))
    assert r.status_code == 403
    container.memory.export.assert_not_called()


def test_erase_deletes_and_audits(client, container, auth):
    container.memory.delete_principal.return_value = 3
    r = client.delete(f"{MEMORY}/principals/{USER_ID}", headers=auth("business_user"))
    assert r.status_code == 200 and r.json() == {"deleted": 3}
    container.memory.delete_principal.assert_called_once_with(TENANT_ID, USER_ID)
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "memory.erased" and audit["event"] == {"deleted": 3}


def test_erase_other_principal_is_forbidden(client, container, auth):
    r = client.delete(f"{MEMORY}/principals/{OTHER_USER_ID}", headers=auth("business_user"))
    assert r.status_code == 403
    container.memory.delete_principal.assert_not_called()


def test_erase_by_security_admin_for_any_principal(client, container, auth):
    container.memory.delete_principal.return_value = 0
    r = client.delete(f"{MEMORY}/principals/{OTHER_USER_ID}", headers=auth("security_admin"))
    assert r.status_code == 200 and r.json() == {"deleted": 0}


def test_settings_read_reports_tenant_switch(client, container, auth):
    container.memory.enabled.return_value = False
    r = client.get(f"{MEMORY}/settings", headers=auth("business_user"))
    assert r.status_code == 200 and r.json() == {"enabled": False}
    container.memory.enabled.assert_called_once_with(TENANT_ID)


def test_settings_update_requires_tenants_manage(client, container, auth):
    r = client.put(f"{MEMORY}/settings", headers=auth("security_admin"), json={"enabled": False})
    assert r.status_code == 403
    container.memory.set_enabled.assert_not_called()


def test_settings_update_by_platform_admin_is_audited(client, container, auth):
    container.memory.set_enabled.return_value = False
    r = client.put(f"{MEMORY}/settings", headers=auth("platform_admin"), json={"enabled": False})
    assert r.status_code == 200 and r.json() == {"enabled": False}
    container.memory.set_enabled.assert_called_once_with(TENANT_ID, False)
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "memory.setting_changed" and audit["event"] == {"enabled": False}
