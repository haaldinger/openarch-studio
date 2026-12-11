"""Search: keyword and advanced HXQL go straight to OpenArch; semantic adds a
Studio embedding step. Every response carries provenance naming which layer did
what, and all three run as the signed-in user so OpenArch ACLs stay in force.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from .agent import MAX_RERANK_CANDIDATES, candidate_count, hit_page
from .auth import get_openarch_client
from .enrichment import EnrichmentService
from .library import summarize
from .openarch import (
    OpenArchClient,
    OpenArchForbidden,
    OpenArchNotFound,
    OpenArchUnavailable,
)
from .parquet import VECTOR_SIZE
from .rerank import Reranker

router = APIRouter(prefix="/api")


class SearchRequest(BaseModel):
    mode: str  # keyword | hxql | semantic | hybrid
    query: str
    limit: int = 10
    scope: str | None = None  # folder id; restricts results to that subtree


def _escape(term: str) -> str:
    return term.replace("'", "''")


def get_enrichment(request: Request) -> EnrichmentService:
    return request.app.state.enrichment


def get_reranker(request: Request) -> Reranker:
    return request.app.state.reranker


def _result(hit: dict[str, Any], *, hybrid: bool = False) -> dict[str, Any]:
    return {
        "id": hit.get("sysembed_docId"),
        "title": None,
        "snippet": hit.get("sysembed_text"),
        "score": hit.get("sysembed_score"),
        "vectorScore": None if hybrid else hit.get("sysembed_score"),
        "page": hit_page(hit),
    }


async def _rerank(
    reranker: Reranker, query: str, results: list[dict[str, Any]], limit: int
) -> tuple[list[dict[str, Any]], str]:
    outcome = await reranker.rerank(query, [r["snippet"] or "" for r in results])
    if outcome.status != "reranked":
        return results[:limit], outcome.status
    ordered = [{**results[i], "score": outcome.scores[i]} for i in outcome.order]
    return ordered[:limit], outcome.status


def _quote_ids(ids: list[str]) -> str:
    return ",".join(f"'{re.sub(r'[^A-Za-z0-9-]', '', doc_id)}'" for doc_id in ids)


async def _lookup_documents(client: OpenArchClient, ids: list[str]) -> dict[str, dict[str, Any]]:
    """Summaries for document ids in one ACL-checked query; empty if OpenArch can't answer."""
    if not ids:
        return {}
    try:
        found = await client.query(
            {"query": f"SELECT * FROM SysContent WHERE sys_id IN ({_quote_ids(ids)})", "limit": len(ids)}
        )
    except (OpenArchForbidden, OpenArchNotFound, OpenArchUnavailable):
        return {}  # titles are cosmetic; the hit is still valid without one
    return {d["sys_id"]: summarize(d) for d in found.get("documents", [])}


async def _attach_titles(client: OpenArchClient, results: list[dict[str, Any]]) -> None:
    """Chunk hits only carry a document id."""
    found = await _lookup_documents(client, sorted({r["id"] for r in results if r.get("id") and not r.get("title")}))
    for result in results:
        result["title"] = result.get("title") or found.get(result["id"], {}).get("title")


ROOT_ID = "00000000-0000-0000-0000-000000000000"
ENRICHED = "SysHasEmbeddings"
INTERNAL_TYPE = "SysEmbeddings"
FACETS = (("folder", "Folder", "sys_parentId"), ("type", "Type", "sys_primaryType"), ("enrichment", "Enrichment", "sys_mixinTypes"))


class FacetRequest(BaseModel):
    query: str


@router.post("/search/facets")
async def search_facets(body: FacetRequest, client: OpenArchClient = Depends(get_openarch_client)) -> dict[str, Any]:
    """Counts of the caller's HXQL results by folder, type and enrichment, each with a refining condition."""
    try:
        raw = await asyncio.gather(*(client.terms_aggregation(body.query, prop) for _, _, prop in FACETS))
        parents = await _lookup_documents(client, [b["key"] for b in raw[0] if b["key"] != ROOT_ID])
    except OpenArchForbidden:
        raise HTTPException(status_code=403, detail="Not permitted") from None
    except OpenArchUnavailable:
        raise HTTPException(status_code=503, detail="OpenArch is unreachable") from None

    def folder(bucket: dict[str, Any]) -> dict[str, Any]:
        key = bucket["key"]
        label = "Library root" if key == ROOT_ID else parents[key]["title"] or key
        return {"label": label, "count": bucket["docCount"], "condition": f"sys_parentId = '{key}'"}

    shaped = {
        # A file is the parent of its embeddings, so only real folders (and the root) are offered.
        "folder": [folder(b) for b in raw[0] if b["key"] == ROOT_ID or parents.get(b["key"], {}).get("isFolderish")],
        "type": [
            {"label": b["key"], "count": b["docCount"], "condition": f"sys_primaryType = '{b['key']}'"}
            for b in raw[1]
            if b["key"] != INTERNAL_TYPE
        ],
        "enrichment": [
            {"label": "AI-ready (enriched)", "count": b["docCount"], "condition": f"sys_mixinTypes = '{ENRICHED}'"}
            for b in raw[2]
            if b["key"] == ENRICHED
        ],
    }
    facets = [
        {"id": facet_id, "label": label, "buckets": shaped[facet_id]} for facet_id, label, _ in FACETS if shaped[facet_id]
    ]
    return {"facets": facets}


@router.post("/search")
async def search(
    body: SearchRequest,
    request: Request,
    client: OpenArchClient = Depends(get_openarch_client),
    service: EnrichmentService = Depends(get_enrichment),
    reranker: Reranker = Depends(get_reranker),
) -> dict[str, Any]:
    if not body.query.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Query is required")

    has_model = bool(request.app.state.settings.model_base_url)
    if body.mode in ("semantic", "hybrid") and not has_model:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Search mode '{body.mode}' needs an embedding model, and none is configured. Use Keyword or HXQL mode instead.",
        )

    started = time.monotonic()
    try:
        if body.mode == "keyword":
            # OpenArch server-side fulltext isn't populated in every deployment, but Studio
            # indexes chunk text in the embeddings index — so keyword search retrieves from
            # there and keeps chunks that actually contain the term(s).
            # Without a model there is no query vector, so OpenArch's BM25 over the chunk
            # text (chunkFTS) does the retrieval and the vector is a placeholder.
            vector = await service.embed_query(body.query) if has_model else [0.0] * VECTOR_SIZE
            embedding_type = f"{service.embedding_type()}*"
            result = await client.semantic_search(
                vector, embedding_type=embedding_type, scope=body.scope, limit=50,
                chunk_fts=None if has_model else body.query,
            )
            terms = [t.lower() for t in body.query.split() if t]
            matched = [
                _result(hit)
                for hit in result.get("embeddings", [])
                if any(t in (hit.get("sysembed_text") or "").lower() for t in terms)
            ]
            results, rerank_status = await _rerank(
                reranker, body.query, matched[: max(body.limit, MAX_RERANK_CANDIDATES)], body.limit
            )
            provenance = {"providedBy": "OpenArch chunk index", "extendedBy": "Studio full-text filter",
                          "requestPath": "/api/query/embeddings", "embeddingType": embedding_type,
                          "rerank": rerank_status}

        elif body.mode == "hxql":
            result = await client.query({"query": body.query, "limit": body.limit})
            results = [
                {"id": s["id"], "title": s["title"], "snippet": None, "score": None}
                for s in (summarize(d) for d in result.get("documents", []))
            ]
            provenance = {"providedBy": "OpenArch", "extendedBy": None,
                          "requestPath": "/api/query", "embeddingType": None, "rerank": None}

        elif body.mode in ("semantic", "hybrid"):
            hybrid = body.mode == "hybrid"
            vector = await service.embed_query(body.query)
            embedding_type = f"{service.embedding_type()}*"
            result = await client.semantic_search(
                vector,
                embedding_type=embedding_type,
                scope=body.scope,
                limit=candidate_count(body.limit),
                chunk_fts=body.query if hybrid else None,
            )
            results, rerank_status = await _rerank(
                reranker,
                body.query,
                [_result(hit, hybrid=hybrid) for hit in result.get("embeddings", [])],
                body.limit,
            )
            provided_by = "OpenArch hybrid search (kNN + BM25, RRF)" if hybrid else "OpenArch vector search"
            provenance = {"providedBy": provided_by, "extendedBy": "Studio embedding",
                          "requestPath": "/api/query/embeddings", "embeddingType": embedding_type,
                          "rerank": rerank_status}
        else:
            raise HTTPException(status_code=400, detail=f"Unknown search mode: {body.mode}")
    except OpenArchForbidden:
        detail = "You no longer have access to this folder" if body.scope else "Not permitted"
        raise HTTPException(status_code=403, detail=detail) from None
    except OpenArchNotFound:
        detail = f"Search mode '{body.mode}' is not supported by this OpenArch deployment. Try HXQL mode instead."
        raise HTTPException(status_code=400, detail=detail) from None
    except OpenArchUnavailable:
        raise HTTPException(status_code=503, detail="OpenArch is unreachable") from None

    if body.mode != "hxql":
        await _attach_titles(client, results)
    provenance["tookMs"] = round((time.monotonic() - started) * 1000)
    return {"mode": body.mode, "results": results, "provenance": provenance}
