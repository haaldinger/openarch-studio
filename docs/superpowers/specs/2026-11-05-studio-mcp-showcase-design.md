# Studio MCP showcase

Date: November 5, 2026
Status: Draft for user review; implementation is not authorized by this document.

## Intent and scope

Make Studio the main experience for demonstrating OpenArch agent interoperability.
Use the user's existing Comicverse comic-book graph and its supporting documents,
not newly generated Finance samples. Add a short Claude companion demonstration
using the released OpenArch CLI MCP server and Agent Skill.

The agreed first slice is Connections, a real MCP Playground, permission
comparison, and a repeatable Claude demonstration. Deployment management and a
new externally accessible Studio MCP server are outside this slice.

Comicverse's location has not been verified. No Comicverse-named file was found
in the targeted Studio source search. Existing Studio graph data is persisted in
the `studio-data` volume at `/data/graph.json`; its backing documents live in
OpenArch. Locate the user's original dataset before preparing the showcase.
Do not overwrite graph data, recreate volumes, or substitute fabricated samples.
The user must confirm the selected documents are appropriate for hosted Claude.

## Existing implementation anchors

- `api/app/auth.py`: `Session` separates origin and active credentials;
  `current_credentials` resolves the active caller from an HTTP-only cookie.
- The same module restricts persona access through `require_demo_admin` and
  `persona_credentials`. Non-demo users must never choose another identity.
- `api/app/graphapi.py`: existing graph routes use an authenticated OpenArch
  client. The full-graph route can extract missing graphs, so it is not suitable
  for a strictly non-mutating dataset discovery probe.
- `compose.yaml`: Studio already has persistent graph and binary volumes,
  a local model service, and same-origin API access through the web service.
- The existing README describes persona comparison, ACL editing, citations,
  and capability ownership; reuse those conventions rather than duplicate them.

## Architecture

Studio browser -> authenticated Studio API -> official MCP client SDK ->
OpenArch CLI v0.4.2 child process over stdio -> existing OpenArch REST API.

The browser never launches a process or receives backend passwords. The backend
uses a fixed executable and server-configured OpenArch URL; requests cannot
supply commands, arbitrary server URLs, environment variables, or filesystem paths.
Do not mount the Docker socket into Studio API.

Pin the CLI release and verify the official release checksum when packaging it
for the Studio API container. The executable must match the container OS and
architecture. Use the official Python MCP SDK rather than implementing JSON-RPC.

Provide credentials to the child process only through the upstream CLI's
supported environment mechanism. Never write a CLI context/credential file for
Studio users or pass passwords in command arguments. Confirm the exact v0.4.2
credential and URL environment contract in a focused integration check before
building the UI. If it cannot support ephemeral caller credentials, stop and
revise this design; do not fall back to shared admin credentials.

Each execution captures one identity, starts its own short-lived MCP session,
discovers tools, runs the allowed call, and closes the session/process. Do not
pool subprocesses across users or retain them after logout. Apply bounded
concurrency, cancellation, execution timeouts, and cleanup on failure.

## Connections

Add an Agents area within Studio's existing navigation, with Connections and
Playground views. Preserve the current design system and responsive layout.

Connections shows the fixed local OpenArch CLI connection, release version,
stdio transport, active identity, and last successful connection check. Available
tools come from a real MCP handshake, not a hard-coded success display.
Distinguish missing executable, authentication failure, backend unavailable,
protocol failure, and ready states. A failed handshake must not show Connected.

Show both advertised tools and the smaller set enabled in Studio. There is no
free-form server registration, secret editor, or arbitrary subprocess launcher.
Capability ownership identifies OpenArch core, upstream CLI, and Studio additions.

## Playground

Initial enabled tools: `api_ping`, `version`, `query`, `documents_get`, and
`documents_list`. Enforce the allowlist in the API, not only in UI controls.
Reject all other calls even if the upstream server advertises them. Never enable
`--allow-destructive` or `--allow-insecure`.

Use tool-first execution for the first slice: searchable tool picker, typed
argument editor, Run/Cancel, result view, and a collapsible actual tool trace.
Validate arguments against the discovered tool schema and stricter Studio limits.
Queries are read-only HXQL with bounded pagination/result sizes. Do not claim
these upstream tools perform semantic search, graph traversal, or Studio RAG.

Trace entries show tool name, sanitized arguments, caller, timing, outcome,
truncation, and returned document identifiers. Never render process environment,
raw credentials, authentication headers, or secret-bearing stderr. Tool content
is untrusted data, not HTML or executable instructions. Display structured
results safely and link permitted document IDs to the existing Studio inspector.
Handle empty, denied, failed, truncated, cancelled, and timed-out results.

Studio's existing Ask and graph views remain part of the showcase, powered by
the configured local model. Their citations must not be relabeled as CLI MCP
output. A new natural-language MCP agent loop and richer Studio MCP tools are
follow-up work, not prerequisites for this slice.

## Permission comparison

Reuse demo-mode authorization and the existing persona presentation. Only a
verified demo admin may run the same tool/arguments as two configured personas.
Each side uses a separate MCP process and credentials; no unrestricted result
is fetched first and then filtered in Studio.

Compare document IDs visible on each side, with independent errors and timings.
Do not reveal restricted titles or content in an unauthorized user's results.
After grant or revoke in the existing Permissions view, Re-run makes fresh
OpenArch calls. Old results are clearly historical, not evidence of current access.

Never change ACLs on the user's original Comicverse material automatically.
Prepare an explicitly approved, isolated demo copy of selected supporting
documents with different access for two existing personas. Because ACL grants
are additive, do not put restricted examples under a broadly shared parent.
Keep an exact manifest of demo-owned copies for cleanup; never delete originals.

## Claude companion

Provide a documented local Claude Code MCP setup using the same CLI release,
an explicitly selected limited account, and the existing OpenArch endpoint.
Credentials are entered privately using CLI configuration, not stored in Git.
Claude and Studio connections are independent; changing Studio's Acting as
control does not change Claude's account.

Demonstrate the embedded upstream skill using its inspection and installation
commands and a harmless API diagnostic. Do not demonstrate stack upgrades,
initialization, backup, credential rotation, or destructive operations.
If Claude is unavailable or not signed in, Studio still works and the companion
step is clearly marked unavailable, never replaced with simulated responses.

## Showcase sequence

1. Locate Comicverse and confirm the chosen documents are safe for the demo.
2. Show its existing graph and supporting content in Studio; enrich only if
   necessary and approved. Record the document IDs used for the demonstration.
3. Check the live MCP connection in Studio and run a query against those IDs.
4. Inspect the actual tool result and open its permitted document in Studio.
5. Compare two personas against isolated demo copies with different ACLs.
6. Grant/revoke access through existing Permissions controls and re-run.
7. Query the same approved content from Claude as its explicitly named account.
8. Briefly show the upstream skill and API diagnostic; return to Studio.

Use stable document IDs and verified metadata rather than invented Comicverse
character names or expected answers. Capture screenshots of Connections,
Playground trace, persona comparison, and the existing Comicverse graph, plus a
short recording covering the workflow. Publication remains a separate action.

## Verification and completion criteria

- A focused compatibility check proves v0.4.2 can handshake and execute the
  allowed API calls against the current OpenArch image with ephemeral credentials.
- Tests prove anonymous access is rejected, disallowed tools/arguments cannot
  execute, and persona selection requires a demo admin.
- Two-user tests prove no credential/process/result sharing and that grant and
  revoke change fresh retrieval results. Test cancellation and cleanup failures.
- Secrets do not appear in logs, API payloads, browser storage, or traces.
- No Docker socket, stack lifecycle call, dataset overwrite, or existing-volume
  deletion is required. No core OpenArch upgrade is implicit in this work.
- Existing API tests, focused web tests, and web typecheck/build pass.
- Browser checks cover desktop/mobile layout, live connection failure/success,
  real tool execution, result inspection, and comparison without overflow.
- Comicverse source documents and graph are verified rather than assumed.
- The optional Claude step is verified against approved content when available;
  any unavailable external prerequisite is reported explicitly.

## Sources

- [Research findings](../../research/2026-11-05-openarch-mcp-and-skill.md)
- [CLI v0.4.2 README](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/README.md)
- [CLI MCP registration](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/internal/cli/mcp.go)
- [Upstream Agent Skill](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/skills/openarch/SKILL.md)