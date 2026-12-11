"""Admin: the repository content model, security policies and vocabularies, as the signed-in user.

OpenArch decides who may do what; a refusal comes back as 403 and the UI explains it.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from .auth import get_openarch_client
from .library import _translate
from .openarch import OpenArchClient

router = APIRouter(prefix="/api/admin")

_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def _checked(value: str) -> str:
    if not _NAME.fullmatch(value):
        raise HTTPException(status_code=422, detail="Use letters, digits, '.', '_' or '-' (up to 64 characters)")
    return value


async def _call(client: OpenArchClient, method: str, path: str, **kwargs: Any) -> Any:
    try:
        return await client.request_json(method, path, **kwargs)
    except Exception as exc:  # noqa: BLE001 - mapped to HTTP below
        raise _translate(exc) from exc


def _fields(model: dict[str, Any], type_name: str, seen: set[str] | None = None) -> dict[str, str]:
    """Field name -> type for a primary type, including its parent type and its mixins."""
    seen = seen if seen is not None else set()
    definition = model["primaryTypes"].get(type_name)
    if definition is None or type_name in seen:
        return {}
    seen.add(type_name)
    fields: dict[str, str] = {}
    if definition.get("extends"):
        fields.update(_fields(model, definition["extends"], seen))
    schemas = list(definition.get("schemas") or [])
    for mixin in definition.get("mixins") or []:
        schemas += (model["mixinTypes"].get(mixin) or {}).get("schemas") or []
    for schema in schemas:
        for name, spec in (model["schemas"].get(schema) or {}).get("fields", {}).items():
            fields[name] = spec.get("type") or spec.get("extends") or "any"
    return fields


@router.get("/model")
async def content_model(client: OpenArchClient = Depends(get_openarch_client)) -> dict[str, Any]:
    model = await _call(client, "GET", "/api/v2/repository/model")
    types = [
        {
            "name": name,
            "extends": definition.get("extends"),
            "mixins": definition.get("mixins") or [],
            "fields": [{"name": f, "type": t} for f, t in sorted(_fields(model, name).items())],
        }
        for name, definition in sorted(model["primaryTypes"].items())
    ]
    mixins = [{"name": name, "schemas": d.get("schemas") or []} for name, d in sorted(model["mixinTypes"].items())]
    return {"version": model.get("version"), "types": types, "mixins": mixins}


@router.get("/policies")
async def security_policies(client: OpenArchClient = Depends(get_openarch_client)) -> dict[str, Any]:
    result = await _call(client, "GET", "/api/v2/repository/security/policies")
    return {"version": result.get("version"), "policies": [{"name": n} for n in sorted(result.get("policies") or {})]}


class VocabularyIn(BaseModel):
    id: str
    label: str | None = Field(default=None, max_length=256)


class EntryIn(BaseModel):
    key: str
    label: str = Field(max_length=256)


@router.get("/vocabularies")
async def list_vocabularies(client: OpenArchClient = Depends(get_openarch_client)) -> dict[str, Any]:
    found = await _call(client, "GET", "/api/vocabularies")
    return {"vocabularies": [{"id": v["sysvocab_id"]} for v in found]}


@router.post("/vocabularies", status_code=status.HTTP_201_CREATED)
async def create_vocabulary(body: VocabularyIn, client: OpenArchClient = Depends(get_openarch_client)) -> dict[str, Any]:
    payload = {"sysvocab_id": _checked(body.id), **({"sysvocab_label": body.label} if body.label else {})}
    await _call(client, "POST", "/api/vocabularies", json=payload)
    return {"id": body.id}


@router.delete("/vocabularies/{vocabulary_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_vocabulary(vocabulary_id: str, client: OpenArchClient = Depends(get_openarch_client)) -> Response:
    await _call(client, "DELETE", f"/api/vocabularies/{_checked(vocabulary_id)}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/vocabularies/{vocabulary_id}")
async def vocabulary_entries(vocabulary_id: str, client: OpenArchClient = Depends(get_openarch_client)) -> dict[str, Any]:
    found = await _call(client, "GET", f"/api/vocabularies/{_checked(vocabulary_id)}")
    return {"entries": [{"key": e["sysvocab_key"], "label": e.get("sysvocab_label")} for e in found]}


@router.post("/vocabularies/{vocabulary_id}", status_code=status.HTTP_201_CREATED)
async def add_entry(vocabulary_id: str, body: EntryIn, client: OpenArchClient = Depends(get_openarch_client)) -> dict[str, Any]:
    payload = {"sysvocab_id": _checked(vocabulary_id), "sysvocab_key": _checked(body.key), "sysvocab_label": body.label}
    await _call(client, "POST", f"/api/vocabularies/{vocabulary_id}", json=payload)
    return {"key": body.key, "label": body.label}


@router.delete("/vocabularies/{vocabulary_id}/{key}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_entry(vocabulary_id: str, key: str, client: OpenArchClient = Depends(get_openarch_client)) -> Response:
    await _call(client, "DELETE", f"/api/vocabularies/{_checked(vocabulary_id)}/{_checked(key)}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
