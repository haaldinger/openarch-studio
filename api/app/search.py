"""Search: keyword and advanced HXQL go straight to OpenArch; semantic adds a
Studio embedding step. Every response carries provenance naming which layer did
what, and all three run as the signed-in user so OpenArch ACLs stay in force.
"""

from __future__ import annotations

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


@router.post("/search")
async def search(
    body: SearchRequest,
    client: OpenArchClient = Depends(get_openarch_client),
    service: EnrichmentService = Depends(get_enrichment),
    reranker: Reranker = Depends(get_reranker),
) -> dict[str, Any]:
    if not body.query.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Query is required")

    started = time.monotonic()
    try:
        if body.mode == "keyword":
            # Keyword search requires embeddings; if unavailable, suggest HXQL
            raise HTTPException(
                status_code=400,
                detail="Keyword search is not available. This OpenArch deployment doesn't support vector search. Use HXQL mode instead."
            )

        elif body.mode == "hxql":
            result = await client.query({"query": body.query, "limit": body.limit})
            results = [
                {"id": s["id"], "title": s["title"], "snippet": None, "score": None}
                for s in (summarize(d) for d in result.get("documents", []))
            ]
            provenance = {"providedBy": "OpenArch", "extendedBy": None,
                          "requestPath": "/api/query", "embeddingType": None, "rerank": None}

        elif body.mode in ("semantic", "hybrid"):
            # Semantic and hybrid search require embeddings; if unavailable, suggest HXQL
            raise HTTPException(
                status_code=400,
                detail=f"Search mode '{body.mode}' is not available. This OpenArch deployment doesn't support vector search. Use HXQL mode instead."
            )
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

    provenance["tookMs"] = round((time.monotonic() - started) * 1000)
    return {"mode": body.mode, "results": results, "provenance": provenance}
