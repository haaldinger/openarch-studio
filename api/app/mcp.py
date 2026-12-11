from __future__ import annotations

import asyncio
import base64
import contextlib
import copy
import json
import os
import re
import tempfile
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from jsonschema import ValidationError, validate
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, ConfigDict, Field

from .auth import COOKIE_NAME, current_credentials, current_session, persona_credentials, require_demo_admin
from .config import Settings
from .demo import DemoUsers
from .models import Credentials

router = APIRouter(prefix="/api/mcp")
CLI_VERSION = "0.15.0"
ALLOWED = {
    "api_ping": set(),
    "version": set(),
    "query": {"query", "limit", "offset"},
    "documents_get": {"id_or_path"},
    "documents_list": {"folder", "limit", "offset"},
    "config_whoami": set(),
    "documents_create": {"parent", "title", "name", "description", "type"},
    "documents_update": {"document", "title", "description"},
}
# These change data as the caller; OpenArch still enforces that caller's permissions.
WRITE_TOOLS = {"documents_create", "documents_update"}


class ToolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: str = Field(max_length=64)
    arguments: dict[str, Any] = Field(default_factory=dict)


class CompareRequest(ToolRequest):
    personas: list[str] = Field(min_length=2, max_length=2)


def prepare_arguments(tool: str, arguments: dict[str, Any], *, allow_write: bool = True) -> dict[str, Any]:
    if tool not in ALLOWED or set(arguments) - ALLOWED[tool]:
        raise HTTPException(422, "Tool or arguments not enabled in Studio")
    if tool in WRITE_TOOLS and not allow_write:
        raise HTTPException(422, "Comparing personas is limited to read-only tools")
    prepared = dict(arguments)
    if tool == "documents_create" and not (prepared.get("parent") and prepared.get("title")):
        raise HTTPException(422, "A parent folder and a title are required")
    if tool == "documents_update" and not (prepared.get("document") and {"title", "description"} & set(prepared)):
        raise HTTPException(422, "A document and a new title or description are required")
    if tool == "documents_create":
        prepared.setdefault("type", "SysFile")
        if prepared["type"] not in {"SysFile", "SysFolder"}:
            raise HTTPException(422, "Only files and folders can be created")
    for key in ("title", "name", "description"):
        if key in prepared and (not isinstance(prepared[key], str) or len(prepared[key]) > 512):
            raise HTTPException(422, "Text values must be strings of at most 512 characters")
    if tool == "documents_get" and "id_or_path" not in prepared:
        raise HTTPException(422, "A document path or UUID is required")
    if tool in {"query", "documents_list"}:
        prepared.setdefault("limit", 5)
        prepared.setdefault("offset", 0)
        for key, minimum, maximum in [("limit", 1, 50), ("offset", 0, 10000)]:
            value = prepared[key]
            if type(value) is not int or not minimum <= value <= maximum:
                raise HTTPException(422, "Pagination is outside Studio limits")
    if tool == "query":
        query = prepared.get("query")
        if not isinstance(query, str) or len(query) > 4096 or not re.match(r"^\s*SELECT\b", query, re.I) or ";" in query:
            raise HTTPException(422, "Enter one read-only SELECT query")
    for key in ("folder", "id_or_path", "parent", "document"):
        if key in prepared:
            value = prepared[key]
            if not isinstance(value, str) or len(value) > 256 or not (
                value.startswith("/") or re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value)
            ):
                raise HTTPException(422, "Use an absolute document path or UUID")
    return prepared


def refusal_text(cli_output: str) -> str:
    """The reason OpenArch gave, from the CLI's JSON error; a generic line if it isn't there."""
    try:
        error = json.loads(cli_output[cli_output.index("{"):])["error"]
        message = error["message"]
        return f"{message} — {error['hint']}" if error.get("hint") else message
    except (ValueError, KeyError, TypeError):
        return "OpenArch rejected the tool request; check access and connection."


def document_ids(data: Any) -> list[str]:
    found: set[str] = set()

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            identifier = value.get("sys_id")
            if isinstance(identifier, str) and re.fullmatch(r"[0-9a-fA-F-]{36}", identifier):
                found.add(identifier)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(data)
    return sorted(found)


def redact(value: Any, credentials: Credentials) -> Any:
    username, password = credentials.basic_auth()
    secrets = [password, base64.b64encode(f"{username}:{password}".encode()).decode()]

    def visit(item: Any) -> Any:
        if isinstance(item, str):
            for secret in secrets:
                if secret:
                    item = item.replace(secret, "[redacted]")
            return item
        if isinstance(item, dict):
            return {visit(key): visit(child) for key, child in item.items()}
        if isinstance(item, list):
            return [visit(child) for child in item]
        return item

    return visit(value)


class MCPService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.slots = asyncio.Semaphore(4)

    async def inspect(self, credentials: Credentials) -> dict[str, Any]:
        return await self._exchange(credentials, None, {})

    async def execute(self, credentials: Credentials, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return await self._exchange(credentials, tool, prepare_arguments(tool, arguments))

    async def _exchange(self, credentials: Credentials, tool_name: str | None, arguments: dict[str, Any]) -> dict[str, Any]:
        started = time.monotonic()
        username, password = credentials.basic_auth()
        try:
            async with asyncio.timeout(30), self.slots:
                with tempfile.TemporaryDirectory(prefix="studio-mcp-") as directory, open(os.devnull, "w") as stderr:
                    params = StdioServerParameters(
                        command=self.settings.mcp_command,
                        args=["mcp", "--non-interactive", "--max-result-bytes", "16384"],
                        cwd=directory,
                        env={
                            "HOME": directory,
                            "OPENARCH_CONFIG_DIR": directory,
                            "OPENARCH_URL": self.settings.openarch_url,
                            "OPENARCH_USER": username,
                            "OPENARCH_PASSWORD": password,
                        },
                    )
                    async with stdio_client(params, errlog=stderr) as (read, write):
                        async with ClientSession(read, write) as session:
                            server = (await session.initialize()).serverInfo
                            if server.version != CLI_VERSION:
                                raise HTTPException(503, f"OpenArch CLI {CLI_VERSION} is required")
                            advertised = (await session.list_tools()).tools
                            catalog = {entry.name: entry for entry in advertised}
                            if tool_name is None:
                                ping = await session.call_tool("api_ping", {})
                                if ping.isError:
                                    raise HTTPException(503, "OpenArch connection check failed")
                                tools = []
                                for entry in advertised:
                                    enabled = entry.name in ALLOWED
                                    schema = copy.deepcopy(entry.inputSchema)
                                    if enabled:
                                        schema["properties"] = {
                                            key: value for key, value in schema.get("properties", {}).items()
                                            if key in ALLOWED[entry.name]
                                        }
                                        for key in ("limit", "offset"):
                                            if key in schema["properties"]:
                                                schema["properties"][key].update(
                                                    minimum=1 if key == "limit" else 0,
                                                    maximum=50 if key == "limit" else 10000,
                                                    default=5 if key == "limit" else 0,
                                                )
                                    tools.append({"name": entry.name, "description": entry.description, "schema": schema if enabled else None, "enabled": enabled})
                                return {"status": "connected", "caller": credentials.username, "server": server.name, "version": server.version, "transport": "stdio", "tools": tools}
                            if tool_name not in catalog:
                                raise HTTPException(503, "Requested tool is unavailable")
                            try:
                                validate(arguments, catalog[tool_name].inputSchema)
                            except ValidationError:
                                raise HTTPException(422, "Arguments do not match the tool schema") from None
                            result = await session.call_tool(tool_name, arguments)
                            text = "\n".join(item.text for item in result.content if item.type == "text")
                            if result.isError:
                                return {"caller": credentials.username, "tool": tool_name, "arguments": redact(arguments, credentials), "outcome": "error", "data": None, "text": redact(refusal_text(text), credentials), "documentIds": [], "truncated": False, "durationMs": round((time.monotonic() - started) * 1000)}
                            data = result.structuredContent
                            if data is None:
                                try:
                                    data = json.loads(text)
                                except ValueError:
                                    data = None
                            sanitized = redact({"data": data, "text": text}, credentials)
                            truncated = "result cut" in text.lower() and data is None
                            return {"caller": credentials.username, "tool": tool_name, "arguments": redact(arguments, credentials), "outcome": "partial" if truncated else "success", **sanitized, "documentIds": document_ids(sanitized["data"]), "truncated": truncated, "durationMs": round((time.monotonic() - started) * 1000)}
        except HTTPException:
            raise
        except TimeoutError:
            raise HTTPException(504, "MCP execution timed out") from None
        except Exception:
            raise HTTPException(503, "MCP unavailable; check the CLI and OpenArch connection") from None


async def while_connected(request: Request, operation: Any) -> Any:
    task = asyncio.create_task(operation)
    store = request.app.state.sessions
    session_id = request.cookies.get(COOKIE_NAME)
    try:
        if not store.register_task(session_id, task):
            raise HTTPException(401, "Session ended")
        while not task.done():
            if store.get_session(session_id) is None:
                raise HTTPException(401, "Session ended")
            if await request.is_disconnected():
                raise HTTPException(499, "Request cancelled")
            await asyncio.wait({task}, timeout=0.1)
        if store.get_session(session_id) is None:
            raise HTTPException(401, "Session ended")
        return await task
    finally:
        store.unregister_task(session_id, task)
        if not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


@router.post("/connection")
async def connection(request: Request, credentials: Credentials = Depends(current_credentials)) -> dict[str, Any]:
    return await while_connected(request, request.app.state.mcp.inspect(credentials))


@router.post("/run")
async def run_tool(body: ToolRequest, request: Request, credentials: Credentials = Depends(current_credentials)) -> dict[str, Any]:
    prepare_arguments(body.tool, body.arguments)
    return await while_connected(request, request.app.state.mcp.execute(credentials, body.tool, body.arguments))


@router.post("/compare")
async def compare_tools(body: CompareRequest, request: Request, demo: DemoUsers = Depends(require_demo_admin), session=Depends(current_session)) -> dict[str, Any]:
    prepare_arguments(body.tool, body.arguments, allow_write=False)
    credentials = [persona_credentials(demo, username, session.origin) for username in body.personas]

    async def compare() -> dict[str, Any]:
        async def one(caller: Credentials) -> dict[str, Any]:
            try:
                return await request.app.state.mcp.execute(caller, body.tool, body.arguments)
            except HTTPException as error:
                return {"caller": caller.username, "tool": body.tool, "arguments": redact(body.arguments, caller), "outcome": "error", "text": error.detail, "data": None, "documentIds": [], "durationMs": 0, "truncated": False}

        results = await asyncio.gather(*(one(caller) for caller in credentials))
        left, right = (set(result["documentIds"]) for result in results)
        complete = all(result["outcome"] == "success" and not result["truncated"] for result in results)
        return {"results": results, "complete": complete, "onlyLeft": sorted(left - right), "onlyRight": sorted(right - left), "both": sorted(left & right)}

    return await while_connected(request, compare())