"""Document versions: list, save (check in) and restore, all as the signed-in user."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel

from .auth import current_credentials, get_openarch_client
from .library import _translate
from .models import Credentials
from .openarch import OpenArchClient

router = APIRouter(prefix="/api")

VERSIONABLE = "SysVersionable"
ENRICHED = "SysHasEmbeddings"


class SaveVersion(BaseModel):
    minor: bool = False


def _safe(doc_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9-]", "", doc_id)


def _version(doc: dict[str, Any]) -> dict[str, Any]:
    contributor = doc.get("sys_lastContributor")
    return {
        "id": doc.get("sys_id"),
        "label": f"{doc.get('sysver_version', 0)}.{doc.get('sysver_minorVersion', 0)}",
        "title": doc.get("sys_title") or doc.get("sys_name"),
        "created": doc.get("sysver_created"),
        "createdBy": contributor.get("username") if isinstance(contributor, dict) else None,
    }


@router.get("/documents/{doc_id}/versions")
async def list_versions(doc_id: str, client: OpenArchClient = Depends(get_openarch_client)) -> dict[str, Any]:
    query = (
        f"SELECT * FROM SysContent WHERE sys_ancestorIds = '{_safe(doc_id)}' AND sysver_isVersion = true "
        "ORDER BY sysver_created DESC"
    )
    try:
        found = await client.query({"query": query, "limit": 100})
    except Exception as exc:  # noqa: BLE001 - mapped to HTTP below
        raise _translate(exc) from exc
    return {"versions": [_version(d) for d in found.get("documents", [])]}


@router.post("/documents/{doc_id}/versions", status_code=status.HTTP_201_CREATED)
async def save_version(
    doc_id: str, body: SaveVersion, client: OpenArchClient = Depends(get_openarch_client)
) -> dict[str, Any]:
    try:
        # OpenArch only versions documents that opt in via this mixin.
        await client.ensure_mixin(doc_id, VERSIONABLE)
        version = await client.checkin(doc_id, minor=body.minor)
        await client.wait_for_indexing()
    except Exception as exc:  # noqa: BLE001
        raise _translate(exc) from exc
    return {"version": _version(version)}


@router.post("/documents/{doc_id}/versions/{version_id}/restore")
async def restore_version(
    doc_id: str,
    version_id: str,
    request: Request,
    background: BackgroundTasks,
    client: OpenArchClient = Depends(get_openarch_client),
    credentials: Credentials = Depends(current_credentials),
) -> dict[str, Any]:
    service = None if getattr(request.app.state, "baseline_mode", False) else request.app.state.enrichment
    try:
        version = await client.get_document(version_id)
        if doc_id not in (version.get("sys_ancestorIds") or []):
            raise HTTPException(status_code=404, detail="Not a version of this document")
        live = await client.get_document(doc_id)
        await client.restore_version(version_id)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _translate(exc) from exc

    job_id = None
    if service is not None and ENRICHED in (live.get("sys_mixinTypes") or []):
        # The snapshot predates the document's embeddings, so restoring drops it from vector search.
        job = service.store.create(doc_id, str(live.get("sys_name") or live.get("sys_title") or doc_id), credentials.username)
        background.add_task(service.run, job, credentials)
        job_id = job.id
    return {"ok": True, "docId": doc_id, "versionId": version_id, "jobId": job_id}
