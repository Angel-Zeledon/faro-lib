"""Optional modules: off by default, switched by the company's administrator only."""
import pytest

from backend.db.connection import query, query_one
from backend.errors import AppError
from backend.modules import service
from backend.modules.registry import KEYS

URL = "/api/v1/modules"


def _row(tid, key):
    return query_one("SELECT enabled, changed_by FROM tenant_modules WHERE tenant_id=%s AND module_key=%s", (tid, key))


def test_every_module_is_off_for_a_company_that_never_switched_one(client, viewer_headers, test_tenant):
    r = client.get(URL, headers=viewer_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    assert {m["key"] for m in data} == set(KEYS)
    assert not any(m["enabled"] for m in data)
    assert query("SELECT 1 FROM tenant_modules WHERE tenant_id=%s", (test_tenant["id"],)) == []


def test_admin_switches_a_module_on_and_off_and_it_is_recorded(client, auth_headers, test_tenant):
    tid = test_tenant["id"]
    r = client.put(f"{URL}/pricing", json={"enabled": True}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert next(m for m in r.json()["data"] if m["key"] == "pricing")["enabled"] is True
    assert _row(tid, "pricing")["enabled"] is True
    assert service.is_enabled(tid, "pricing")
    r = client.put(f"{URL}/pricing", json={"enabled": False}, headers=auth_headers)
    assert r.status_code == 200
    assert _row(tid, "pricing")["enabled"] is False
    events = query("SELECT action FROM activity_logs WHERE tenant_id=%s AND action LIKE 'module.%%' ORDER BY created_at",
                   (tid,))
    assert [e["action"] for e in events] == ["module.enabled", "module.disabled"]


@pytest.mark.parametrize("who", ["analyst_headers", "viewer_headers"])
def test_only_an_admin_switches_a_module(client, request, test_tenant, who):
    r = client.put(f"{URL}/quality", json={"enabled": True}, headers=request.getfixturevalue(who))
    assert r.status_code == 403
    assert _row(test_tenant["id"], "quality") is None


def test_an_unknown_module_is_404_and_nothing_is_stored(client, auth_headers, test_tenant):
    r = client.put(f"{URL}/nope", json={"enabled": True}, headers=auth_headers)
    assert r.status_code == 404 and r.json()["error_code"] == "module_not_found"
    assert _row(test_tenant["id"], "nope") is None


def test_a_module_route_answers_only_when_the_company_switched_it_on(test_tenant):
    tid = test_tenant["id"]
    with pytest.raises(AppError) as exc:
        service.require_enabled(tid, "procurement")
    assert exc.value.code == "module_not_enabled" and exc.value.params == {"module": "procurement"}
    service.set_enabled(tid, "usr_test", "procurement", True)
    service.require_enabled(tid, "procurement")


def test_one_company_switching_does_not_switch_another(client, auth_headers, test_tenant):
    client.put(f"{URL}/quality", json={"enabled": True}, headers=auth_headers)
    assert not service.is_enabled("ten_someone_else", "quality")
