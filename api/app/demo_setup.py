"""One-click demo setup and reset: permission-separated folders plus synthetic sample documents."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import csv
import hashlib
import json
import re
import asyncio

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status

from .acl import Principal, RuleIn, to_sys_acl
from .auth import origin_credentials, require_demo_admin
from .config import Settings
from .demo import DemoUsers
from .library import SUPPORTED_TYPES, _translate, store_and_enrich
from .models import Credentials
from .openarch import ROOT_DOCUMENT_ID, OpenArchClient
from .graph import DocGraph
from .baseline import require_extensions

router = APIRouter(prefix="/api/demo")


COMICVERSE_PROVENANCE = (
    "Derived from the retained Comicverse Neo4j graph. Original graph is unchanged; "
    "source descriptions and artwork retain their original rights."
)
UNIVERSE_PROVENANCE = "A synthetic character profile from the Meridian Saga demo universe, written for this demo."


def comicverse_profiles(directory: Path) -> list[dict[str, Any]]:
    return character_profiles(directory, COMICVERSE_PROVENANCE)


def universe_profiles(directory: Path) -> list[dict[str, Any]]:
    return character_profiles(directory, UNIVERSE_PROVENANCE)


def character_profiles(directory: Path, provenance: str) -> list[dict[str, Any]]:
    """Markdown profiles plus a ready-made graph for each character in a characters/relationships export."""
    with (directory / "characters.csv").open(newline="") as handle:
        characters = list(csv.DictReader(handle, skipinitialspace=True))
    with (directory / "relationships.csv").open(newline="") as handle:
        relationships = list(csv.DictReader(handle, skipinitialspace=True))
    types = {"Character": "Person", "Creator": "Person", "Team": "Organization", "Publisher": "Organization", "Universe": "Location"}
    profiles = []
    for character in characters:
        identifier, name = character["id"], character["name"]
        related = [relation for relation in relationships if relation["sourceId"] == identifier]
        publisher = next((relation["targetName"] for relation in related if relation["relation"] == "PUBLISHED_BY"), "")
        collection = "Marvel" if "marvel" in publisher.lower() else "DC" if "dc" in publisher.lower() else "Other"
        graph = DocGraph(entities={identifier: {"label": name, "type": "Person"}})
        facts = []
        for relation in related:
            target_id, target_name = relation["targetId"], relation["targetName"]
            if not target_id or not target_name or target_id == "NULL" or target_name == "NULL":
                continue
            graph.entities[target_id] = {"label": target_name, "type": types.get(relation["targetType"], "Concept")}
            graph.relations.append((identifier, target_id, relation["relation"]))
            facts.append(f"- {name} {relation['relation']} {target_name} ({target_id})")
        fields = [f"# {name}", f"Collection: {collection}", f"Source record: {identifier}"]
        for key in ("realName", "deck", "source", "sourceUrl", "method"):
            value = character.get(key)
            if value and value != "NULL":
                fields.append(f"{key}: {value}")
        text = "\n\n".join(fields) + "\n\n## Relationships\n\n" + "\n".join(facts) + f"\n\n{provenance}\n"
        slug = re.sub(r"[^a-zA-Z0-9-]+", "-", name).strip("-")[:60] or "character"
        suffix = hashlib.sha256(identifier.encode()).hexdigest()[:10]
        profiles.append({"id": identifier, "collection": collection, "filename": f"{slug}-{suffix}.md", "text": text, "graph": graph})
    return profiles


@router.get("/comicverse/available", dependencies=[Depends(require_extensions)])
async def comicverse_available(request: Request) -> dict[str, bool]:
    """Check if Comicverse CSV files are staged and ready."""
    settings: Settings = request.app.state.settings
    source = Path(settings.comicverse_dir)
    available = all((source / filename).is_file() for filename in ("characters.csv", "relationships.csv"))
    return {"available": available}


@router.post("/comicverse", dependencies=[Depends(require_extensions)])
async def setup_comicverse(
    request: Request,
    background: BackgroundTasks,
    demo: DemoUsers = Depends(require_demo_admin),
    origin: Credentials = Depends(origin_credentials),
) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    source = Path(settings.comicverse_dir)
    if not all((source / filename).is_file() for filename in ("characters.csv", "relationships.csv")):
        raise HTTPException(503, "Comicverse CSV files not found. Stage characters.csv and relationships.csv in /data/comicverse/ to enable this feature.")
    profiles = comicverse_profiles(source)
    if len(profiles) > 200:
        raise HTTPException(422, "Comicverse export exceeds the demo limit")
    client = OpenArchClient(settings.openarch_url, origin)
    service = request.app.state.enrichment
    manifest_path = source / "manifest.json"

    async def enrich_profile(job, content: bytes, graph: DocGraph) -> None:
        try:
            await service.run(job, origin, content=content, mime="text/markdown")
        finally:
            request.app.state.graph.store.put(job.doc_id, graph)

    async with request.app.state.comicverse_lock:
        manifest = json.loads(manifest_path.read_text()) if manifest_path.is_file() else {"folders": {}, "documents": {}}
        groups = {"Marvel": "finance", "DC": "hr", "Other": "members"}
        jobs = []

        def enqueue(doc_id: str, profile: dict[str, Any]) -> None:
            if any(job.doc_id == doc_id and job.state == "running" for job in service.store.list_for(origin.username)):
                return
            job = service.store.create(doc_id, profile["filename"], origin.username)
            task = asyncio.create_task(enrich_profile(job, profile["text"].encode(), profile["graph"]))
            request.app.state.comicverse_tasks.add(task)
            task.add_done_callback(request.app.state.comicverse_tasks.discard)
            jobs.append(job.id)

        for collection in sorted({profile["collection"] for profile in profiles}):
            manifest["folders"][collection] = await _ensure_folder(
                client, ROOT_DOCUMENT_ID, f"Comicverse · {collection}", _group_read(demo, groups[collection])
            )
        for profile in profiles:
            doc_id = manifest["documents"].get(profile["id"])
            if doc_id is not None:
                try:
                    document = await client.get_document(doc_id)
                    request.app.state.graph.store.put(doc_id, profile["graph"])
                    ready = "SysHasEmbeddings" in document.get("sys_mixinTypes", []) and bool(await client.list_embedding_child_ids(doc_id))
                    if not ready:
                        enqueue(doc_id, profile)
                    continue
                except Exception as error:
                    from .openarch import OpenArchNotFound

                    if not isinstance(error, OpenArchNotFound):
                        raise _translate(error) from error
            document = await store_and_enrich(
                client, manifest["folders"][profile["collection"]], profile["filename"],
                profile["text"].encode(), origin, background, service=None,
            )
            doc_id = document["sys_id"]
            manifest["documents"][profile["id"]] = doc_id
            request.app.state.graph.store.put(doc_id, profile["graph"])
            temporary = manifest_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(manifest, indent=2))
            temporary.replace(manifest_path)
            enqueue(doc_id, profile)
        return {"folders": manifest["folders"], "documents": len(manifest["documents"]), "jobs": jobs}

# Department -> group that can read its root-level folder. No shared parent: ACEs are additive down
# the tree, so a parent grant to `members` would expose every department folder.
FOLDER_GROUPS = {"Company": "members", "Finance": "finance", "HR": "hr", "Sales": "sales", "Formats": "members"}
# Document-level Read granted to a persona on one sample (the live time limit is added by hand).
PERSONA_READS = {("Sales", "q4-pricing.md"): "cory"}


def _title(name: str) -> str:
    return f"Demo \u00b7 {name}"


def _group_read(demo: DemoUsers, group: str) -> list[RuleIn]:
    return [RuleIn(principal=Principal(kind="group", id=demo.group_ids[group]), permission="Read")]


async def _find_child(client: OpenArchClient, parent_id: str, title: str) -> str | None:
    escaped = title.replace("'", "''")
    result = await client.query(
        {
            "query": (
                "SELECT * FROM SysContent "
                f"WHERE sys_parentId = '{parent_id}' AND sys_title = '{escaped}'"
            ),
            "limit": 1,
            "offset": 0,
        }
    )
    for doc in result.get("documents", []):
        if doc.get("sys_title") == title:
            return doc["sys_id"]
    return None


async def _ensure_folder(
    client: OpenArchClient, parent_id: str, title: str, rules: list[RuleIn]
) -> str:
    existing = await _find_child(client, parent_id, title)
    if existing is not None:
        return existing
    created = await client.create_document(
        parent_id,
        {
            "sys_primaryType": "SysFolder",
            "sys_title": title,
            "sys_name": title,
            "sys_acl": to_sys_acl(rules),
        },
    )
    return created["sys_id"]


# ---- extra packs, set up alongside the department folders -------------------------------
LEGAL, UNIVERSE = "Legal", "Story Universe"
PACK_FOLDERS = {LEGAL: ("sales", "finance"), UNIVERSE: ("members",)}
CONTRACT = "northwind-contoso-msa.md"
# Each step replaces the content, then saves a version: draft 1.0, redline 1.1, signed 2.0.
CONTRACT_STEPS = (("1-draft.md", False), ("2-redline.md", True), ("3-signed.md", False))


def _groups_read(demo: DemoUsers, groups: tuple[str, ...]) -> list[RuleIn]:
    return [rule for group in groups for rule in _group_read(demo, group)]


def _start_enrichment(service: Any, background: BackgroundTasks, origin: Credentials, doc_id: str,
                      filename: str, content: bytes, mime: str, after: Any = None) -> str:
    job = service.store.create(doc_id, filename, origin.username)

    async def run() -> None:
        try:
            await service.run(job, origin, content=content, mime=mime)
        finally:
            if after is not None:
                after()

    background.add_task(run)
    return job.id


async def _setup_contract(client: OpenArchClient, demo: DemoUsers, origin: Credentials, source: Path,
                          service: Any, background: BackgroundTasks) -> list[str]:
    folder = await _ensure_folder(client, ROOT_DOCUMENT_ID, _title(LEGAL), _groups_read(demo, PACK_FOLDERS[LEGAL]))
    if await _find_child(client, folder, CONTRACT) is not None:
        return []
    steps = [(source / name).read_bytes() for name, _ in CONTRACT_STEPS]
    created = await client.create_document(folder, {
        "sys_primaryType": "SysFile", "sys_title": CONTRACT, "sys_name": CONTRACT,
        "sys_mixinTypes": ["SysFilish", "SysVersionable"],
        "sysfile_blob": {"uploadId": await client.upload_binary(CONTRACT, "text/markdown", steps[0])},
    })
    doc_id = created["sys_id"]
    for index, ((_, minor), content) in enumerate(zip(CONTRACT_STEPS, steps)):
        if index:
            upload = await client.upload_binary(CONTRACT, "text/markdown", content)
            await client.update_document(doc_id, {"sysfile_blob": {"uploadId": upload}})
        await client.checkin(doc_id, minor=minor)
    await client.wait_for_indexing()
    if service is None:
        return []
    return [_start_enrichment(service, background, origin, doc_id, CONTRACT, steps[-1], "text/markdown")]


async def _setup_universe(client: OpenArchClient, demo: DemoUsers, origin: Credentials, source: Path,
                          store: Any, service: Any, background: BackgroundTasks) -> list[str]:
    folder = await _ensure_folder(client, ROOT_DOCUMENT_ID, _title(UNIVERSE), _groups_read(demo, PACK_FOLDERS[UNIVERSE]))
    jobs = []
    for profile in universe_profiles(source):
        doc_id = await _find_child(client, folder, profile["filename"])
        if doc_id is None:
            content = profile["text"].encode()
            document = await store_and_enrich(client, folder, profile["filename"], content, origin, background, service=None)
            doc_id = document["sys_id"]
            if service is not None:
                # Enrichment with a model extracts its own graph; the authored one wins.
                restore = lambda d=doc_id, g=profile["graph"]: store.put(d, g)
                jobs.append(_start_enrichment(service, background, origin, doc_id, profile["filename"], content,
                                              "text/markdown", after=restore))
        store.put(doc_id, profile["graph"])
    return jobs


async def _setup_vocabularies(client: OpenArchClient, spec: dict[str, Any]) -> None:
    existing = {v["sysvocab_id"] for v in await client.request_json("GET", "/api/vocabularies")}
    for vocabulary, definition in spec.items():
        if vocabulary not in existing:
            await client.request_json("POST", "/api/vocabularies",
                                      json={"sysvocab_id": vocabulary, "sysvocab_label": definition["label"]})
        keys = {e["sysvocab_key"] for e in await client.request_json("GET", f"/api/vocabularies/{vocabulary}")}
        for key, label in definition["entries"].items():
            if key not in keys:
                await client.request_json("POST", f"/api/vocabularies/{vocabulary}",
                                          json={"sysvocab_id": vocabulary, "sysvocab_key": key, "sysvocab_label": label})


async def _reset_vocabularies(client: OpenArchClient, spec: dict[str, Any]) -> None:
    from .openarch import OpenArchNotFound

    for vocabulary in spec:
        try:
            await client.request_json("DELETE", f"/api/vocabularies/{vocabulary}")
        except OpenArchNotFound:
            pass


def _vocabulary_spec(samples: Path) -> dict[str, Any]:
    path = samples / "packs" / "vocabularies.json"
    return json.loads(path.read_text()) if path.is_file() else {}


def _samples_dir(settings: Settings) -> Path:
    path = Path(settings.demo_samples_dir) if settings.demo_samples_dir else None
    if path is None or not path.is_dir():
        raise HTTPException(
            status_code=500,
            detail="Demo samples not found (set STUDIO_DEMO_SAMPLES_DIR)",
        )
    return path


@router.post("/setup")
async def setup_demo(
    request: Request,
    background: BackgroundTasks,
    demo: DemoUsers = Depends(require_demo_admin),
    origin: Credentials = Depends(origin_credentials),
) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    samples = _samples_dir(settings)
    # The signed-in admin does the setup, even while acting as a persona.
    client = OpenArchClient(settings.openarch_url, origin)
    service = None if getattr(request.app.state, "baseline_mode", False) else request.app.state.enrichment

    folders: dict[str, str] = {}
    jobs: list[str] = []
    try:
        for name, group in FOLDER_GROUPS.items():
            folder_id = await _ensure_folder(
                client, ROOT_DOCUMENT_ID, _title(name), _group_read(demo, group)
            )
            folders[name] = folder_id
            for path in sorted((samples / name).glob("*")):
                if path.suffix.lower() not in SUPPORTED_TYPES:
                    continue
                if await _find_child(client, folder_id, path.name) is not None:
                    continue
                reader = PERSONA_READS.get((name, path.name))
                access = (
                    [
                        RuleIn(
                            principal=Principal(kind="user", id=demo.personas[reader].user_id),
                            permission="Read",
                        )
                    ]
                    if reader
                    else None
                )
                document = await store_and_enrich(
                    client, folder_id, path.name, path.read_bytes(), origin, background, access,
                    service=service,
                )
                if "_studioJobId" in document:
                    jobs.append(document["_studioJobId"])
        packs = samples / "packs"
        if (packs / "contract").is_dir():
            jobs += await _setup_contract(client, demo, origin, packs / "contract", service, background)
        if (packs / "universe").is_dir():
            jobs += await _setup_universe(client, demo, origin, packs / "universe",
                                          request.app.state.graph.store, service, background)
        await _setup_vocabularies(client, _vocabulary_spec(samples))
    except Exception as exc:  # noqa: BLE001
        raise _translate(exc) from exc
    return {"folders": folders, "jobs": jobs}


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def reset_demo(
    request: Request,
    _demo: DemoUsers = Depends(require_demo_admin),
    origin: Credentials = Depends(origin_credentials),
) -> Response:
    settings: Settings = request.app.state.settings
    client = OpenArchClient(settings.openarch_url, origin)
    try:
        graph = request.app.state.graph.store
        for name in [*FOLDER_GROUPS, *PACK_FOLDERS]:
            folder_id = await _find_child(client, ROOT_DOCUMENT_ID, _title(name))
            if folder_id is None:
                continue
            for doc in (await client.browse_children(folder_id)).get("documents", []):
                graph.remove(doc["sys_id"])
            await client.delete_document(folder_id)
        if settings.demo_samples_dir:
            await _reset_vocabularies(client, _vocabulary_spec(Path(settings.demo_samples_dir)))
    except Exception as exc:  # noqa: BLE001
        raise _translate(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
