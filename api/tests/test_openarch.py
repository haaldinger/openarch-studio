"""Typed OpenArch client: auth probe, status mapping, and transport errors."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from app.models import Credentials
from app.openarch import (
    OpenArchAuthError,
    OpenArchClient,
    OpenArchNotFound,
    OpenArchUnavailable,
)

ROOT = "http://openarch.test/api/documents/00000000-0000-0000-0000-000000000000"


def make_client() -> OpenArchClient:
    return OpenArchClient("http://openarch.test", Credentials(username="admin", password="password"))


@respx.mock
async def test_list_embedding_child_ids_sanitizes_the_document_id() -> None:
    route = respx.post("http://openarch.test/api/query").mock(
        return_value=httpx.Response(200, json={"documents": [{"sys_id": "e1"}, {}]})
    )
    ids = await make_client().list_embedding_child_ids("abc-123' OR 1=1 --")
    assert ids == ["e1"]
    assert json.loads(route.calls.last.request.content)["query"] == (
        "SELECT * FROM SysEmbeddings WHERE sys_parentId = 'abc-123OR11--'"
    )


@respx.mock
async def test_embedded_document_listing_excludes_saved_versions() -> None:
    route = respx.post("http://openarch.test/api/query").mock(
        return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1"}]})
    )
    assert await make_client().list_embedded_doc_ids("f1") == ["d1"]
    query = json.loads(route.calls.last.request.read())["query"]
    # A saved version is a copy of the document and carries the same mixin.
    assert "sysver_isVersion IS NULL" in query and "sys_ancestorIds = 'f1'" in query


@respx.mock
async def test_small_uploads_stay_a_single_request() -> None:
    route = respx.post("http://openarch.test/api/upload").mock(return_value=httpx.Response(201, json={"id": "u1"}))
    assert await make_client().upload_binary("a.txt", "text/plain", b"hello") == "u1"
    assert route.call_count == 1
    assert "chunked" not in route.calls.last.request.url.params


@respx.mock
async def test_large_uploads_are_sent_in_chunks_that_reassemble_in_order() -> None:
    seen: list[httpx.Request] = []

    def accept(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        done = int(request.url.params["chunkIndex"]) == int(request.url.params["chunkCount"]) - 1
        return httpx.Response(201 if done else 202, json={"id": "u9"})

    respx.post("http://openarch.test/api/upload").mock(side_effect=accept)

    upload_id = await make_client().upload_binary("big.bin", "application/octet-stream", b"0123456789", chunk_size=4)

    assert upload_id == "u9"
    assert [(r.url.params["chunkIndex"], r.url.params["chunkCount"]) for r in seen] == [("0", "3"), ("1", "3"), ("2", "3")]
    assert [r.read() for r in seen] == [b"0123", b"4567", b"89"]
    assert "id" not in seen[0].url.params  # the first chunk creates the upload
    assert all(r.url.params["id"] == "u9" and r.url.params["chunked"] == "true" for r in seen[1:])


@respx.mock
async def test_authenticate_returns_username_on_200() -> None:
    respx.get(ROOT).mock(return_value=httpx.Response(200, json={"sys_id": "root"}))
    assert await make_client().authenticate() == "admin"


@respx.mock
async def test_authenticate_sends_basic_auth_and_repository_header() -> None:
    route = respx.get(ROOT).mock(return_value=httpx.Response(200, json={}))
    await make_client().authenticate()
    request = route.calls.last.request
    assert request.headers["authorization"].startswith("Basic ")
    assert request.headers["HXCS-Repository"] == "default"


@respx.mock
async def test_status_codes_map_to_typed_errors() -> None:
    respx.get(ROOT).mock(return_value=httpx.Response(401))
    with pytest.raises(OpenArchAuthError):
        await make_client().authenticate()

    respx.get(ROOT).mock(return_value=httpx.Response(403))
    assert await make_client().authenticate() == "admin"

    respx.get(ROOT).mock(return_value=httpx.Response(404))
    with pytest.raises(OpenArchNotFound):
        await make_client().authenticate()

    respx.get(ROOT).mock(return_value=httpx.Response(503))
    with pytest.raises(OpenArchUnavailable):
        await make_client().authenticate()


@respx.mock
async def test_transport_failure_maps_to_unavailable() -> None:
    respx.get(ROOT).mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(OpenArchUnavailable):
        await make_client().authenticate()


@respx.mock
async def test_query_posts_payload_and_returns_json() -> None:
    route = respx.post("http://openarch.test/api/query").mock(
        return_value=httpx.Response(200, json={"documents": [], "totalCount": 0})
    )
    result = await make_client().query({"query": "SELECT * FROM SysContent", "limit": 5})
    assert result["totalCount"] == 0
    assert route.calls.last.request.headers["HXCS-Repository"] == "default"


@respx.mock
async def test_ensure_mixin_adds_once_and_skips_when_present() -> None:
    doc = "http://openarch.test/api/documents/d1"
    get = respx.get(doc).mock(return_value=httpx.Response(200, json={"sys_mixinTypes": ["SysHasEmbeddings"]}))
    put = respx.put(doc).mock(return_value=httpx.Response(200, json={}))
    await make_client().ensure_mixin("d1", "CinContext")
    assert json.loads(put.calls.last.request.content) == {
        "sys_mixinTypes": ["SysHasEmbeddings", "CinContext"]
    }

    get.mock(return_value=httpx.Response(200, json={"sys_mixinTypes": ["CinContext"]}))
    put.reset()
    await make_client().ensure_mixin("d1", "CinContext")
    assert put.call_count == 0
