# Studio MCP and Comicverse showcase

## What is live

Studio's Agents page launches the released OpenArch CLI 0.15.0 over stdio through
the official Python MCP SDK. It is a real MCP client, not a simulated trace.
Only `api_ping`, `version`, `config_whoami`, `query`, `documents_get`, `documents_list`, `documents_create` and
`documents_update` are
enabled. The server may advertise other tools; Studio refuses to execute them.
Caller credentials remain in memory and a short-lived child environment.

The browser stays on Studio's existing same-origin API. This work does not
publish an HTTP Studio MCP endpoint, add Docker socket access, or upgrade core
OpenArch. Existing Ask remains a separate local-model RAG workflow.

## Comicverse collection

The original `comicverse-neo4j` container remains stopped and its data volume
unchanged. A checksummed backup and source CSV exports are in the gitignored
workspace `.superpowers/sdd/2026-11-05-studio-mcp-showcase/comicverse/`.

The recovered database had 752 nodes and 1,303 relationships, including 60
character records and 302 issue nodes. Studio imports the 60 character records
as attributed Markdown profiles, preserving their outgoing graph relationships.
This is a character-centered projection, not a claim to replicate the entire
Neo4j database or provide Cypher through the upstream CLI.

The source export is staged in Studio's persistent volume at
`/data/comicverse/characters.csv` and `/data/comicverse/relationships.csv`. Removing the `studio-data`
volume removes them too; restage them with `docker cp` from the workspace copy above, or the menu entry
reads "(unavailable)". Without them, `Demo · Story Universe` (part of **Set up demo**) shows the same
graph features with synthetic characters.
Its manifest records exactly which new OpenArch documents belong to this import.
In demo mode, a demo admin can use **Demo > Set up Comicverse** to prepare or
reopen the collection. Normal demo reset does not delete Comicverse.

Collection ACLs use existing demo groups for an easy contrast:

| Collection | Read group | Example reader |
| --- | --- | --- |
| Comicverse - Marvel | finance | Fiona |
| Comicverse - DC | hr | Henry |

Erin has both groups. These are demonstration access boundaries, not real-world
ownership claims about publishers. Folder grants are additive: never introduce
a broadly shared parent over restricted examples.

Profile source URLs and extraction provenance stay in each document. Fictional
characters do not make source descriptions/artwork copyright-free. Keep this
collection local, and approve selected material before sending it to a hosted
model or publishing screenshots/content externally.

The seeded graph is available immediately. Text extraction, embeddings, and
classification run as normal enrichment jobs; their completion is visible in
Activity. A queued/failed job is not a claim that semantic Ask is ready.

## Studio demonstration

1. Open Library and the Comicverse Marvel collection. Scope it with the existing
   folder control, then open Graph to browse its character relationships.
2. Open Agents > Connections and choose Check connection. The ready state must
   come from an actual MCP handshake and authenticated OpenArch API check.
3. In Playground, select `query` and run a small read-only query. The default
   limit is five; use `offset` for subsequent pages.
4. Open a returned document, inspect its source/provenance, then inspect the
   actual tool trace with caller, arguments, outcome and timing.
5. As a demo admin, compare Fiona and Henry with the same collection-scoped
   query. Their credentials are independent; no administrator result is filtered
   in the browser to pretend it is a reader result.
6. Use the existing Permissions panel on a demo-owned document to grant or
   revoke a reader, and repeat a direct `documents_get` call. Direct retrieval
   avoids mistaking asynchronous search-index updates for current access.
7. Return to Ask once the selected document's enrichment is complete; keep
   Studio-generated citations distinct from raw upstream MCP results.

Use the folder ID copied from Studio in this template:

```sql
SELECT * FROM SysFile WHERE sys_ancestorIds = 'FOLDER-ID'
```

The upstream server cuts results beyond 16,384 bytes, removing structured JSON.
Studio labels these partial; an incomplete comparison does not show definitive
difference counts. Reduce the page size rather than treating missing links as
an empty permission result. Counts compare the returned pages, not exhaustive
access to the whole repository. Historical results are cleared on identity
changes, and logout cancels queued/active MCP work.

Repeat Comicverse setup resumes documents that lack embeddings without uploading
them again. Enrichment tasks are tracked independently of the setup response;
the manifest is written atomically and survives an API restart.

## Optional Claude companion

Claude Code is an external prerequisite and was not available during initial
setup. Do not claim the hosted-model flow has been tested until it actually runs.

With Claude Code installed and signed in, configure a limited local reader:

```sh
openarch config set --name comicverse-reader -s http://127.0.0.1:8080 -u fiona
claude mcp add openarch -- openarch mcp --context comicverse-reader
```

Enter the password in the CLI's private prompt. Do not put it in command-line
arguments, Git, browser storage, or documentation. On macOS, saved context
credentials normally use Keychain; heed any warning about file fallback.

Keep neither `--allow-destructive` nor `--allow-insecure` enabled. Unlike Studio,
the raw upstream server still advertises some write/operational tools by default.
Use a limited OpenArch account and explicit client approvals; do not grant access
to deployment operations for the content demonstration.

Install the upstream Agent Skill for the project:

```sh
openarch skill install
openarch skill show
```

The skill teaches CLI use; it is not another server or an in-app AI model. Reinstall
after a CLI upgrade, but do not use `--force` on a locally edited skill without
review. Demonstrate API diagnostics or querying approved Comicverse documents,
not stack initialization, upgrades, credential rotation, or destructive commands.

Claude's configured account is separate from Studio's Acting as control.
Changing the browser identity does not change Claude's caller. Show that account
explicitly before comparing results across clients.

## Verification and recovery

- API tests: run `.venv/bin/python -m pytest -q` from the `api` directory.
- Web tests/build: `npx vitest run` and `npm run build` from `web`.
- The Docker API image pins and checksum-verifies CLI 0.15.0 for its architecture.
- Missing CLI/backend, permission errors, timeout, cancellation and partial
  results must stay visible rather than becoming fabricated successful traces.
- Do not use Docker volume pruning or recreate the original Comicverse data.
- During setup, Docker build storage became read-only while the Mac data volume
  was 99% full. Docker Desktop restart recovered it without data pruning. Free
  disk space outside this task before large builds or model downloads.
## Write tools

`documents_create` (a file or folder under a parent) and `documents_update` (a new title or description) change
data, so they are deliberately narrow: no `--file`, no URL or credential overrides, and they run as exactly one
signed-in identity. Persona comparison is refused for them (it would write twice). OpenArch still decides: as an
administrator a create succeeds; as a read-only persona the refusal shows OpenArch's own reason, for example
`Privilege 'CreateChild' is not granted`.
