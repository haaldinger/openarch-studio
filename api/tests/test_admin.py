"""Admin: content model, security policies and vocabularies, all as the signed-in user."""

from __future__ import annotations

import json

import httpx
import respx
from fastapi.testclient import TestClient

BASE = "http://openarch.test/api"
ROOT = f"{BASE}/documents/00000000-0000-0000-0000-000000000000"

MODEL = {
    "version": 3,
    "schemas": {
        "sysfile": {"fields": {"sysfile_blob": {"type": "blob"}}, "prefix": "sysfile"},
        "system": {"fields": {"sys_title": {"type": "string"}, "sys_id": {"extends": "string"}}, "prefix": "sys"},
    },
    "mixinTypes": {"SysFilish": {"schemas": ["sysfile"]}, "SysHasEmbeddings": {}},
    "primaryTypes": {
        "SysContent": {"schemas": ["system"]},
        "SysFile": {"extends": "SysContent", "schemas": [], "mixins": ["SysFilish"]},
    },
}


def _auth(client: TestClient) -> None:
    respx.get(ROOT).mock(return_value=httpx.Response(200, json={"sys_id": "root"}))
    client.post("/api/session", json={"username": "admin", "password": "p"})


@respx.mock
def test_model_lists_types_with_inherited_fields(client: TestClient) -> None:
    _auth(client)
    respx.get(f"{BASE}/v2/repository/model").mock(return_value=httpx.Response(200, json=MODEL))

    body = client.get("/api/admin/model").json()

    assert body["version"] == 3
    types = {t["name"]: t for t in body["types"]}
    assert types["SysFile"]["extends"] == "SysContent"
    # A type's fields include those of its parent type and of its mixins.
    assert {f["name"] for f in types["SysFile"]["fields"]} == {"sys_title", "sys_id", "sysfile_blob"}
    assert [m["name"] for m in body["mixins"]] == ["SysFilish", "SysHasEmbeddings"]


@respx.mock
def test_policies_are_listed_by_name(client: TestClient) -> None:
    _auth(client)
    respx.get(f"{BASE}/v2/repository/security/policies").mock(
        return_value=httpx.Response(200, json={"version": 1, "policies": {"hr-only": {"rules": []}}})
    )
    assert client.get("/api/admin/policies").json() == {"version": 1, "policies": [{"name": "hr-only"}]}


@respx.mock
def test_vocabulary_lifecycle(client: TestClient) -> None:
    _auth(client)
    respx.get(f"{BASE}/vocabularies").mock(return_value=httpx.Response(200, json=[{"sysvocab_id": "regions"}]))
    create = respx.post(f"{BASE}/vocabularies").mock(return_value=httpx.Response(201, json={"sysvocab_id": "regions"}))
    entries = respx.get(f"{BASE}/vocabularies/regions").mock(
        return_value=httpx.Response(200, json=[{"sysvocab_id": "regions", "sysvocab_key": "emea", "sysvocab_label": "EMEA"}])
    )
    add = respx.post(f"{BASE}/vocabularies/regions").mock(return_value=httpx.Response(201, json={}))
    drop_entry = respx.delete(f"{BASE}/vocabularies/regions/emea").mock(return_value=httpx.Response(204))
    drop = respx.delete(f"{BASE}/vocabularies/regions").mock(return_value=httpx.Response(204))

    assert client.get("/api/admin/vocabularies").json() == {"vocabularies": [{"id": "regions"}]}
    assert client.post("/api/admin/vocabularies", json={"id": "regions", "label": "Regions"}).status_code == 201
    assert json.loads(create.calls.last.request.read()) == {"sysvocab_id": "regions", "sysvocab_label": "Regions"}
    assert client.get("/api/admin/vocabularies/regions").json() == {"entries": [{"key": "emea", "label": "EMEA"}]}
    assert entries.called
    assert client.post("/api/admin/vocabularies/regions", json={"key": "amer", "label": "Americas"}).status_code == 201
    assert json.loads(add.calls.last.request.read()) == {
        "sysvocab_id": "regions", "sysvocab_key": "amer", "sysvocab_label": "Americas",
    }
    assert client.delete("/api/admin/vocabularies/regions/emea").status_code == 204 and drop_entry.called
    assert client.delete("/api/admin/vocabularies/regions").status_code == 204 and drop.called


@respx.mock
def test_vocabularies_need_admin_rights(client: TestClient) -> None:
    _auth(client)
    respx.get(f"{BASE}/vocabularies").mock(return_value=httpx.Response(403, json={"message": "no"}))
    assert client.get("/api/admin/vocabularies").status_code == 403


def test_vocabulary_ids_and_keys_are_restricted(client: TestClient) -> None:
    assert client.post("/api/admin/vocabularies", json={"id": "a/b"}).status_code in (401, 422)
    with respx.mock:
        _auth(client)
        assert client.post("/api/admin/vocabularies", json={"id": "bad id!"}).status_code == 422
        assert client.post("/api/admin/vocabularies/ok", json={"key": "../x", "label": "x"}).status_code == 422
