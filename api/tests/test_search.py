"""Search: keyword/HXQL hit /api/query, semantic adds an embedding step."""

from __future__ import annotations

import json

import httpx
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

ROOT = "http://openarch.test/api/documents/00000000-0000-0000-0000-000000000000"
QUERY = "http://openarch.test/api/query"
VECTOR_QUERY = "http://openarch.test/api/query/embeddings"
EMBED = "http://model.test/v1/embeddings"
RERANK = "http://reranker.test/rerank"


def _auth(client: TestClient) -> None:
    respx.get(ROOT).mock(return_value=httpx.Response(200, json={"sys_id": "root"}))
    client.post("/api/session", json={"username": "admin", "password": "p"})


@respx.mock
def test_keyword_search_filters_chunks_by_term(client: TestClient) -> None:
    _auth(client)
    respx.post(EMBED).mock(return_value=httpx.Response(200, json={"data": [{"embedding": [0.1]}]}))
    respx.post(QUERY).mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1"}]}))
    respx.post(VECTOR_QUERY).mock(
        return_value=httpx.Response(
            200,
            json={
                "embeddings": [
                    {"sysembed_docId": "d1", "sysembed_text": "the remote work policy", "sysembed_score": 0.7},
                    {"sysembed_docId": "d2", "sysembed_text": "unrelated office text", "sysembed_score": 0.6},
                ]
            },
        )
    )
    res = client.post("/api/search", json={"mode": "keyword", "query": "remote"})
    assert res.status_code == 200
    body = res.json()
    # Only the chunk that actually contains the term survives.
    assert [r["id"] for r in body["results"]] == ["d1"]
    assert body["provenance"]["extendedBy"] == "Studio full-text filter"


@respx.mock
def test_search_hits_carry_document_titles(client: TestClient) -> None:
    _auth(client)
    respx.post(EMBED).mock(return_value=httpx.Response(200, json={"data": [{"embedding": [0.1]}]}))
    query = respx.post(QUERY).mock(
        return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1", "sys_title": "Remote policy.md"}]})
    )
    respx.post(VECTOR_QUERY).mock(
        return_value=httpx.Response(
            200,
            json={
                "embeddings": [
                    {"sysembed_docId": "d1", "sysembed_text": "remote work", "sysembed_score": 0.7},
                    {"sysembed_docId": "d1", "sysembed_text": "more remote work", "sysembed_score": 0.6},
                ]
            },
        )
    )
    body = client.post("/api/search", json={"mode": "keyword", "query": "remote"}).json()
    assert [r["title"] for r in body["results"]] == ["Remote policy.md", "Remote policy.md"]
    sent = json.loads(query.calls.last.request.read())["query"]
    assert sent.count("'d1'") == 1  # one lookup, deduplicated by document


@respx.mock
def test_keyword_search_limit_not_capped_without_reranker(client: TestClient) -> None:
    _auth(client)
    respx.post(EMBED).mock(return_value=httpx.Response(200, json={"data": [{"embedding": [0.1]}]}))
    respx.post(QUERY).mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1"}]}))
    hits = [{"sysembed_docId": f"d{i}", "sysembed_text": "remote", "sysembed_score": 0.5} for i in range(25)]
    respx.post(VECTOR_QUERY).mock(return_value=httpx.Response(200, json={"embeddings": hits}))
    body = client.post("/api/search", json={"mode": "keyword", "query": "remote", "limit": 20}).json()
    assert len(body["results"]) == 20


@respx.mock
def test_semantic_search_embeds_then_calls_vector_api(client: TestClient) -> None:
    _auth(client)
    respx.post(EMBED).mock(return_value=httpx.Response(200, json={"data": [{"embedding": [0.1, 0.2]}]}))
    respx.post(QUERY).mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1"}]}))
    vector_route = respx.post(VECTOR_QUERY).mock(
        return_value=httpx.Response(
            200,
            json={
                "embeddings": [
                    {
                        "sysembed_docId": "d1",
                        "sysembed_text": "a chunk",
                        "sysembed_score": 0.9,
                        "sysembed_location": {"text": {"page": 2, "paragraph": 1}},
                    }
                ]
            },
        )
    )
    res = client.post("/api/search", json={"mode": "semantic", "query": "what is the policy"})
    assert res.status_code == 200
    body = res.json()
    assert body["results"][0] == {
        "id": "d1", "title": None, "snippet": "a chunk", "score": 0.9, "vectorScore": 0.9, "page": 2
    }
    assert body["provenance"]["extendedBy"] == "Studio embedding"
    assert body["provenance"]["rerank"] == "skipped (not configured)"
    # The query vector is normalized to OpenArch's stored width.
    sent = vector_route.calls.last.request.read()
    assert len(json.loads(sent)["vector"]) == 1024


@respx.mock
def test_semantic_search_is_one_repository_wide_vector_query(client: TestClient) -> None:
    _auth(client)
    respx.post(EMBED).mock(return_value=httpx.Response(200, json={"data": [{"embedding": [0.1]}]}))
    enumerate_docs = respx.post(QUERY)
    vector_route = respx.post(VECTOR_QUERY).mock(return_value=httpx.Response(200, json={"embeddings": []}))

    client.post("/api/search", json={"mode": "semantic", "query": "q", "scope": "f1'; DROP"})

    assert vector_route.call_count == 1 and not enumerate_docs.called
    sent = json.loads(vector_route.calls.last.request.read())
    assert sent["query"] == (
        "SELECT * FROM SysContent WHERE sys_mixinTypes = 'SysHasEmbeddings' AND sys_ancestorIds = 'f1DROP'"
    )
    assert "chunkFTS" not in sent


@respx.mock
def test_hybrid_search_sends_query_text_as_chunk_fts(client: TestClient) -> None:
    _auth(client)
    respx.post(EMBED).mock(return_value=httpx.Response(200, json={"data": [{"embedding": [0.1]}]}))
    respx.post(QUERY).mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1"}]}))
    vector_route = respx.post(VECTOR_QUERY).mock(
        return_value=httpx.Response(
            200, json={"embeddings": [{"sysembed_docId": "d1", "sysembed_text": "INV-2209", "sysembed_score": 0.0328}]}
        )
    )

    body = client.post("/api/search", json={"mode": "hybrid", "query": "invoice INV-2209"}).json()

    assert json.loads(vector_route.calls.last.request.read())["chunkFTS"] == "invoice INV-2209"
    [hit] = body["results"]
    # RRF scores are rank-based, so there is no cosine score to show.
    assert (hit["id"], hit["score"], hit["vectorScore"]) == ("d1", 0.0328, None)
    assert body["provenance"]["providedBy"] == "OpenArch hybrid search (kNN + BM25, RRF)"


def _rerank_client() -> TestClient:
    return TestClient(
        create_app(
            Settings(
                openarch_url="http://openarch.test",
                tika_url="http://tika.test",
                model_base_url="http://model.test/v1",
                reranker_url="http://reranker.test",
            )
        )
    )


def _two_hits() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "embeddings": [
                {"sysembed_docId": "d1", "sysembed_text": "remote one", "sysembed_score": 0.9},
                {"sysembed_docId": "d2", "sysembed_text": "remote two", "sysembed_score": 0.8},
            ]
        },
    )


@respx.mock
def test_semantic_search_reports_rerank_status() -> None:
    client = _rerank_client()
    _auth(client)
    respx.post(EMBED).mock(return_value=httpx.Response(200, json={"data": [{"embedding": [0.1]}]}))
    respx.post(QUERY).mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1"}]}))
    vector_route = respx.post(VECTOR_QUERY).mock(return_value=_two_hits())
    respx.post(RERANK).mock(
        return_value=httpx.Response(200, json=[{"index": 1, "score": 0.95}, {"index": 0, "score": 0.1}])
    )
    body = client.post("/api/search", json={"mode": "semantic", "query": "q", "limit": 1}).json()
    assert json.loads(vector_route.calls.last.request.read())["limit"] == 2
    assert body["provenance"]["rerank"] == "reranked"
    [top] = body["results"]
    assert (top["id"], top["score"], top["vectorScore"]) == ("d2", 0.95, 0.8)


@respx.mock
def test_keyword_search_reranks_filtered_hits() -> None:
    client = _rerank_client()
    _auth(client)
    respx.post(EMBED).mock(return_value=httpx.Response(200, json={"data": [{"embedding": [0.1]}]}))
    respx.post(QUERY).mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1"}]}))
    respx.post(VECTOR_QUERY).mock(return_value=_two_hits())
    respx.post(RERANK).mock(
        return_value=httpx.Response(200, json=[{"index": 1, "score": 0.95}, {"index": 0, "score": 0.1}])
    )
    body = client.post("/api/search", json={"mode": "keyword", "query": "remote"}).json()
    assert [r["id"] for r in body["results"]] == ["d2", "d1"]
    assert body["provenance"]["rerank"] == "reranked"


@respx.mock
def test_reranker_down_keeps_vector_order() -> None:
    client = _rerank_client()
    _auth(client)
    respx.post(EMBED).mock(return_value=httpx.Response(200, json={"data": [{"embedding": [0.1]}]}))
    respx.post(QUERY).mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1"}]}))
    respx.post(VECTOR_QUERY).mock(return_value=_two_hits())
    respx.post(RERANK).mock(return_value=httpx.Response(503))
    body = client.post("/api/search", json={"mode": "semantic", "query": "q"}).json()
    assert body["provenance"]["rerank"].startswith("skipped")
    assert [(r["id"], r["score"]) for r in body["results"]] == [("d1", 0.9), ("d2", 0.8)]


@respx.mock
def test_hxql_search_is_not_reranked(client: TestClient) -> None:
    _auth(client)
    respx.post(QUERY).mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1"}]}))
    body = client.post("/api/search", json={"mode": "hxql", "query": "select"}).json()
    assert body["provenance"]["rerank"] is None


@respx.mock
def test_baseline_mode_never_reaches_reranker() -> None:
    client = TestClient(
        create_app(
            Settings(
                openarch_url="http://openarch.test",
                model_base_url="http://model.test/v1",
                reranker_url="http://reranker.test",
                baseline_mode=True,
            )
        )
    )
    rerank_route = respx.post(RERANK).mock(return_value=httpx.Response(200, json=[]))
    assert client.post("/api/search", json={"mode": "semantic", "query": "q"}).status_code == 403
    assert not rerank_route.called


@respx.mock
def test_vector_modes_need_a_model_but_keyword_and_hxql_do_not() -> None:
    client = TestClient(
        create_app(Settings(openarch_url="http://openarch.test", tika_url="http://tika.test", model_base_url=""))
    )
    _auth(client)
    respx.post(QUERY).mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "d1"}]}))
    vector_route = respx.post(VECTOR_QUERY).mock(
        return_value=httpx.Response(
            200,
            json={
                "embeddings": [
                    {"sysembed_docId": "d1", "sysembed_text": "the remote work policy", "sysembed_score": 0.7},
                    {"sysembed_docId": "d2", "sysembed_text": "unrelated office text", "sysembed_score": 0.6},
                ]
            },
        )
    )
    for mode in ("semantic", "hybrid"):
        res = client.post("/api/search", json={"mode": mode, "query": "q"})
        assert res.status_code == 400 and "Keyword or HXQL" in res.json()["detail"]
    assert client.post("/api/search", json={"mode": "hxql", "query": "select"}).status_code == 200

    res = client.post("/api/search", json={"mode": "keyword", "query": "remote"})
    assert res.status_code == 200
    assert [r["id"] for r in res.json()["results"]] == ["d1"]
    sent = json.loads(vector_route.calls.last.request.read())
    assert sent["chunkFTS"] == "remote" and set(sent["vector"]) == {0.0}


@respx.mock
def test_empty_query_is_rejected(client: TestClient) -> None:
    _auth(client)
    assert client.post("/api/search", json={"mode": "keyword", "query": "  "}).status_code == 400


@respx.mock
def test_forbidden_search_maps_to_403(client: TestClient) -> None:
    _auth(client)
    respx.post(QUERY).mock(return_value=httpx.Response(403))
    res = client.post("/api/search", json={"mode": "hxql", "query": "SELECT * FROM SysContent"})
    assert res.status_code == 403


def test_search_requires_authentication(client: TestClient) -> None:
    assert client.post("/api/search", json={"mode": "keyword", "query": "x"}).status_code == 401


@respx.mock
def test_semantic_search_excludes_unauthorized_results(client: TestClient) -> None:
    # Two identities, two different ACL-filtered result sets from OpenArch.
    _auth(client)
    respx.post(EMBED).mock(return_value=httpx.Response(200, json={"data": [{"embedding": [0.1]}]}))
    respx.post(QUERY).mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "admin-doc"}]}))
    respx.post(VECTOR_QUERY).mock(
        return_value=httpx.Response(
            200, json={"embeddings": [{"sysembed_docId": "admin-doc", "sysembed_text": "secret"}]}
        )
    )
    admin = client.post("/api/search", json={"mode": "semantic", "query": "q"}).json()
    assert admin["results"][0]["id"] == "admin-doc"

    # A second user whose ACL yields nothing.
    respx.post(VECTOR_QUERY).mock(return_value=httpx.Response(200, json={"embeddings": []}))
    other = client.post("/api/search", json={"mode": "semantic", "query": "q"}).json()
    assert other["results"] == []


AGGREGATE = "http://openarch.test/api/query/termsAggregation"


def _buckets(*pairs: tuple[str, int]) -> httpx.Response:
    return httpx.Response(200, json={"aggregationsBuckets": [{"key": k, "docCount": n} for k, n in pairs]})


@respx.mock
def test_facets_count_results_by_folder_type_and_enrichment(client: TestClient) -> None:
    _auth(client)

    def aggregate(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.read())
        assert body["query"] == {"query": "SELECT * FROM SysFile ORDER BY sys_title"}
        return {
            # "doc1" is a file (the parent of its embeddings), so it is not a folder to offer.
            "sys_parentId": _buckets(("f1", 3), ("doc1", 4), ("00000000-0000-0000-0000-000000000000", 1)),
            "sys_primaryType": _buckets(("SysFile", 4), ("SysEmbeddings", 4)),
            "sys_mixinTypes": _buckets(("SysFilish", 4), ("SysHasEmbeddings", 3)),
        }[body["termsAggregationProperty"]]

    respx.post(AGGREGATE).mock(side_effect=aggregate)
    respx.post(QUERY).mock(
        return_value=httpx.Response(
            200,
            json={"documents": [
                {"sys_id": "f1", "sys_title": "Sales", "sys_isFolderish": True},
                {"sys_id": "doc1", "sys_title": "q4-pricing.md", "sys_isFolderish": False},
            ]},
        )
    )

    res = client.post("/api/search/facets", json={"query": "SELECT * FROM SysFile ORDER BY sys_title"})

    assert res.status_code == 200
    facets = {f["id"]: f for f in res.json()["facets"]}
    assert [(b["label"], b["count"]) for b in facets["folder"]["buckets"]] == [("Sales", 3), ("Library root", 1)]
    assert facets["folder"]["buckets"][0]["condition"] == "sys_parentId = 'f1'"
    # SysEmbeddings is Studio's internal child type, not something to browse by.
    assert [(b["label"], b["count"]) for b in facets["type"]["buckets"]] == [("SysFile", 4)]
    # Only the mixin that means something to a user is offered.
    assert [(b["label"], b["count"], b["condition"]) for b in facets["enrichment"]["buckets"]] == [
        ("AI-ready (enriched)", 3, "sys_mixinTypes = 'SysHasEmbeddings'")
    ]


@respx.mock
def test_facets_for_an_invalid_query_are_empty_not_an_error(client: TestClient) -> None:
    _auth(client)
    respx.post(AGGREGATE).mock(return_value=httpx.Response(400, json={"message": "bad"}))
    res = client.post("/api/search/facets", json={"query": "SELEC nonsense"})
    assert res.status_code == 200 and res.json() == {"facets": []}
