# Studio MCP Showcase Implementation Plan

> **For agentic workers:** Use executing-plans to implement task-by-task with focused red/green tests.

**Goal:** Add real, permission-aware upstream MCP execution to Studio and prepare Comicverse as a reusable demo collection.
**Architecture:** Authenticated Studio endpoints launch short-lived OpenArch CLI stdio sessions through the official Python MCP SDK. A compact Agents page provides connection discovery, tool execution, traces, and demo-admin comparison.
**Tech Stack:** Existing FastAPI/React/Vite, MCP Python SDK, jsonschema, OpenArch CLI v0.4.2.
**Spec:** ../specs/2026-11-05-studio-mcp-showcase-design.md
**Execution:** Native in the existing checkout, approved by user autopilot instruction. No commits, pushes, new branches, or publication.

## Global Constraints

- Preserve original Comicverse data and all existing Docker volumes.
- Never upgrade core OpenArch implicitly; no Docker socket in Studio API.
- Caller credentials stay in process memory and child environment only.
- CLI v0.4.2; neither destructive nor insecure MCP gates enabled.
- API allowlist: api_ping, version, query, documents_get, documents_list.
- Limit each request to 30 seconds, four concurrent sessions, and 16,384 result bytes.
- Validate discovered schemas and reject extra tool arguments and connection overrides.
- Persona comparison requires existing demo-admin authorization.
- Preserve existing Studio design, navigation, icons, sessions, and baseline mode.
- Claude is optional; do not fabricate successful connections or results.

## Review Focus

- Secret-bearing failure messages must never reach the client or logs.
- Cancelling a browser request must not leave subprocesses running.
- A persona switch during execution must not change the captured identity.
- An advertised upstream write tool must remain uncallable through Studio.
- Empty or truncated results must not appear as successful full document retrieval.

## Task 1: Runtime prerequisites and retained Comicverse data

**Files:** Existing container/volume metadata; no original data changes.
**Interfaces:** CLI environment OPENARCH_URL, OPENARCH_USER, OPENARCH_PASSWORD, verified in upstream internal/cli/api.go.
- [ ] Install pinned CLI and SDK dependency; verify version and real MCP handshake.
- [ ] Create a private backup of the stopped Comicverse data before starting any database copy.
- [ ] Inspect a separate Neo4j data copy using read-only queries, recording node/relationship types and counts without resetting the original.
- [ ] Verify the existing OpenArch stack can answer allowed CLI API calls with temporary credentials.

## Task 2: Authenticated MCP boundary

**Files:** Create api/app/mcp.py and api/tests/test_mcp.py; modify api/app/config.py, api/app/main.py, api/pyproject.toml, api/Dockerfile.
**Interfaces:** MCPService.inspect(credentials) and execute(credentials, tool, arguments); POST /api/mcp/connection, POST /api/mcp/run, POST /api/mcp/compare.
- [ ] Write tests that anonymous calls return 401, disallowed tools/extra arguments return 422, and non-demo comparison returns 403.
- [ ] Run api/.venv/bin/pytest -q tests/test_mcp.py and confirm the new endpoint assertions fail before implementation.
- [ ] Implement SDK stdio sessions with private temporary working/config directories, filtered environment, captured credentials, semaphore, timeout, cancellation cleanup, and generic sanitized errors.
- [ ] Discover tool schemas, validate with jsonschema, enforce stricter per-tool keys and query pagination bounds, and run real MCP call_tool.
- [ ] Return caller, advertised/enabled schemas, version, timing, result content, outcome and truncation; parse document IDs only from structured JSON.
- [ ] Compare as separately authorized personas; test identity isolation and timeout/missing-executable/error paths.
- [ ] Run focused tests, then the full API suite.

## Task 3: Studio Agents surface

**Files:** Create web/src/pages/AgentsPage.tsx and its neighboring test; modify app.tsx, nav.ts, api.ts and styles.css as needed.
**Interfaces:** Task 2 endpoints, existing apiFetch, SessionProvider and listPersonas.
- [ ] Add failing UI tests for disconnected/failed states, real connection action, and run result display.
- [ ] Add navigation and Connections/Playground tabs using current components; hide extension in baseline mode.
- [ ] Add searchable tool picker, typed argument fields, bounded query defaults, Run/Cancel, safe JSON results, document links and trace.
- [ ] Add optional demo-admin comparison with independent per-persona results and historical-result labeling after identity changes.
- [ ] Run focused Vitest tests, full web suite and npm run build.

## Task 4: Comicverse collection and Claude guide

**Files:** Create docs/agents/mcp-showcase.md; reuse existing upload, graph and demo permission flows.
- [ ] Export selected verified graph facts from the database copy as clearly attributed demo documents, not a fabricated original graph.
- [ ] Import an isolated Comicverse demo collection through Studio, preserving originals and recording exact created document IDs.
- [ ] Verify retrieval, graph display and two-persona grant/revoke with fresh MCP calls.
- [ ] Document separate limited-account Claude configuration, skill installation, approval cautions, and capability ownership.
- [ ] Mark Claude runtime step unavailable if the executable/account is absent; Studio remains usable.

## Task 5: Browser verification and final review

- [ ] Start the updated existing Studio services without deleting volumes or upgrading OpenArch.
- [ ] Verify actual desktop/mobile rendering and MCP connection/run/compare flows with browser screenshots and no overlap.
- [ ] Run full API/web tests, build, and a fresh whole-change review; fix relevant findings and rerun scoped checks.
- [ ] Report the running URL, verified capabilities, preserved originals, and any external prerequisites still unavailable.