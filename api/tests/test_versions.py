"""Document versions (list, save, restore) and copy, through OpenArch."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import httpx
import respx
from fastapi.testclient import TestClient

BASE = "http://openarch.test/api"
ROOT = f"{BASE}/documents/00000000-0000-0000-0000-000000000000"
QUERY = f"{BASE}/query"
INDEXED = f"{BASE}/query/waitForFullTextSearchIndexing"


def _auth(client: TestClient) -> None:
    respx.get(ROOT).mock(return_value=httpx.Response(200, json={"sys_id": "root"}))
    client.post("/api/session", json={"username": "admin", "password": "p"})


def _version(vid: str, major: int, minor: int, **extra: object) -> dict:
    return {
        "sys_id": vid,
        "sys_title": "Policy",
        "sys_ancestorIds": ["root", "d1"],
        "sysver_version": major,
        "sysver_minorVersion": minor,
        "sysver_created": "2026-12-11T01:35:00.415Z",
        "sys_lastContributor": {"username": "admin"},
        **extra,
    }


@respx.mock
def test_lists_versions_of_a_document_newest_first(client: TestClient) -> None:
    _auth(client)
    query = respx.post(QUERY).mock(
        return_value=httpx.Response(200, json={"documents": [_version("v2", 2, 0), _version("v1", 1, 1)]})
    )

    res = client.get("/api/documents/d1/versions")

    assert res.status_code == 200
    assert [(v["id"], v["label"], v["createdBy"]) for v in res.json()["versions"]] == [
        ("v2", "2.0", "admin"),
        ("v1", "1.1", "admin"),
    ]
    hxql = json.loads(query.calls.last.request.read())["query"]
    assert "sys_ancestorIds = 'd1'" in hxql and "sysver_isVersion = true" in hxql


@respx.mock
def test_saving_a_version_makes_the_document_versionable_first(client: TestClient) -> None:
    _auth(client)
    respx.get(f"{BASE}/documents/d1").mock(return_value=httpx.Response(200, json={"sys_id": "d1", "sys_mixinTypes": ["SysFilish"]}))
    update = respx.put(f"{BASE}/documents/d1").mock(return_value=httpx.Response(200, json={"sys_id": "d1"}))
    checkin = respx.post(f"{BASE}/documents/d1/checkin").mock(return_value=httpx.Response(200, json=_version("v1", 1, 0)))
    respx.get(INDEXED).mock(return_value=httpx.Response(200, json={}))

    res = client.post("/api/documents/d1/versions", json={"minor": True})

    assert res.status_code == 201
    assert json.loads(update.calls.last.request.read())["sys_mixinTypes"] == ["SysFilish", "SysVersionable"]
    assert checkin.calls.last.request.url.params["minor"] == "true"
    assert res.json()["version"]["label"] == "1.0"


@respx.mock
def test_saving_a_version_reports_openarch_rejections(client: TestClient) -> None:
    _auth(client)
    respx.get(f"{BASE}/documents/d1").mock(return_value=httpx.Response(200, json={"sys_id": "d1", "sys_mixinTypes": ["SysVersionable"]}))
    respx.post(f"{BASE}/documents/d1/checkin").mock(
        return_value=httpx.Response(412, json={"message": "Not versionable: d1"})
    )
    res = client.post("/api/documents/d1/versions", json={})
    assert res.status_code == 409 and "Not versionable" in res.json()["detail"]


@respx.mock
def test_restore_only_accepts_a_version_of_that_document(client: TestClient) -> None:
    _auth(client)
    respx.get(f"{BASE}/documents/d1").mock(return_value=httpx.Response(200, json={"sys_id": "d1", "sys_mixinTypes": []}))
    respx.get(f"{BASE}/documents/other-v").mock(
        return_value=httpx.Response(200, json=_version("other-v", 1, 0, sys_ancestorIds=["root", "d9"]))
    )
    assert client.post("/api/documents/d1/versions/other-v/restore").status_code == 404

    respx.get(f"{BASE}/documents/v1").mock(return_value=httpx.Response(200, json=_version("v1", 1, 0)))
    restore = respx.post(f"{BASE}/documents/v1/restore").mock(return_value=httpx.Response(200, json={"sys_id": "d1"}))
    res = client.post("/api/documents/d1/versions/v1/restore")
    assert res.status_code == 200 and res.json() == {"ok": True, "docId": "d1", "versionId": "v1", "jobId": None}
    assert restore.called


@respx.mock
def test_copy_keeps_the_visible_title_in_step_with_the_new_name(client: TestClient) -> None:
    _auth(client)
    copy = respx.post(f"{BASE}/documents/d1/copy").mock(
        return_value=httpx.Response(200, json={"sys_id": "c1", "sys_title": "Policy", "sys_name": "Policy copy"})
    )
    rename = respx.put(f"{BASE}/documents/c1").mock(return_value=httpx.Response(200, json={"sys_id": "c1"}))
    respx.get(INDEXED).mock(return_value=httpx.Response(200, json={"indexing": "done"}))

    res = client.post("/api/documents/d1/copy", json={"targetParentId": "f2", "name": "Policy copy"})

    assert res.status_code == 201
    assert json.loads(copy.calls.last.request.read()) == {"targetParentId": "f2", "name": "Policy copy"}
    assert json.loads(rename.calls.last.request.read()) == {"sys_title": "Policy copy"}
    assert (res.json()["document"]["id"], res.json()["document"]["title"]) == ("c1", "Policy copy")


@respx.mock
def test_copy_requires_a_target_folder(client: TestClient) -> None:
    _auth(client)
    assert client.post("/api/documents/d1/copy", json={}).status_code == 400


@respx.mock
def test_saving_twice_without_changes_explains_itself(client: TestClient) -> None:
    _auth(client)
    respx.get(f"{BASE}/documents/d1").mock(return_value=httpx.Response(200, json={"sys_id": "d1", "sys_mixinTypes": ["SysVersionable"]}))
    respx.post(f"{BASE}/documents/d1/checkin").mock(return_value=httpx.Response(409, json={"message": "Already checked in"}))
    res = client.post("/api/documents/d1/versions", json={})
    assert res.status_code == 409 and "Nothing has changed" in res.json()["detail"]


def _restore_setup(client: TestClient, mixins: list[str]) -> None:
    _auth(client)
    respx.get(f"{BASE}/documents/d1").mock(return_value=httpx.Response(200, json={"sys_id": "d1", "sys_mixinTypes": mixins}))
    respx.get(f"{BASE}/documents/v1").mock(return_value=httpx.Response(200, json=_version("v1", 1, 0)))
    respx.post(f"{BASE}/documents/v1/restore").mock(return_value=httpx.Response(200, json={"sys_id": "d1"}))
    client.app.state.enrichment.run = AsyncMock()


@respx.mock
def test_restoring_an_enriched_document_queues_a_reindex(client: TestClient) -> None:
    # A restore rolls the document back to a snapshot that predates its embeddings, so search loses it.
    _restore_setup(client, ["SysHasEmbeddings"])

    res = client.post("/api/documents/d1/versions/v1/restore")

    assert res.status_code == 200
    jobs = client.get("/api/jobs").json()["jobs"]
    assert [j["id"] for j in jobs] == [res.json()["jobId"]]
    client.app.state.enrichment.run.assert_awaited_once()


@respx.mock
def test_restoring_a_document_that_was_never_enriched_queues_nothing(client: TestClient) -> None:
    _restore_setup(client, [])
    assert client.post("/api/documents/d1/versions/v1/restore").json()["jobId"] is None
    client.app.state.enrichment.run.assert_not_awaited()


@respx.mock
def test_restoring_in_baseline_mode_leaves_enrichment_off(client: TestClient) -> None:
    _restore_setup(client, ["SysHasEmbeddings"])
    client.app.state.baseline_mode = True
    assert client.post("/api/documents/d1/versions/v1/restore").json()["jobId"] is None
    client.app.state.enrichment.run.assert_not_awaited()
