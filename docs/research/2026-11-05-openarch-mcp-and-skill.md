# OpenArch updates, MCP server, and Agent Skill

Researched November 5, 2026 against public GitHub source and release metadata.

## Bottom line

Both the MCP server and Claude-compatible Agent Skill exist and are released in
[AlfrescoLabs/openarch-cli v0.4.2](https://github.com/AlfrescoLabs/openarch-cli/releases/tag/v0.4.2).
They are companion CLI features, not additions to the core OpenArch server.
The release was published November 5 at 11:00 UTC, at commit
`843f62e111db60b7d145547299efa7c82e187b8f`.

## What changed upstream

- MCP implementation landed November 4:
  [ae1d442](https://github.com/AlfrescoLabs/openarch-cli/commit/ae1d442b27e4d6365ab3f17be30571d21afb3e64).
- Agent Skill implementation landed November 5:
  [b9a2c58](https://github.com/AlfrescoLabs/openarch-cli/commit/b9a2c58e258eaa029b9d661120fa929332530ace).
- Core [Hyland/OpenArch](https://github.com/Hyland/OpenArch) main was at
  [d213eb3](https://github.com/Hyland/OpenArch/commit/d213eb300bb61869911f676dca4cc0255fd553c0)
  on November 5: applying requested filenames to uploaded blobs.
- Other recent core changes include
  [indexing timeout handling](https://github.com/Hyland/OpenArch/commit/312e7af0865271a7d82d655c6be36ed668eeed20)
  and [payload-size logging](https://github.com/Hyland/OpenArch/commit/7ef2f271a7a88c5a80d91d1a9a2e7c920d3e5fd7)
  on November 3, and
  [retiring legacy XSD bootstrap schemas/model registries](https://github.com/Hyland/OpenArch/commit/47fb57192b2ad82df4ae747a3b854b8f0a3996a2)
  on November 2.

The core GitHub releases and tags APIs returned empty lists at research time;
this does not establish which container image versions are available.
Sources: [releases](https://api.github.com/repos/Hyland/OpenArch/releases),
[tags](https://api.github.com/repos/Hyland/OpenArch/tags).

## CLI MCP server

The server uses stdio, not an HTTP/SSE endpoint. It runs CLI commands in-process
with JSON output. Any compatible stdio MCP client can launch it.
`--dir` or `--context` pins it to a workspace or saved connection.
Sources: [release README](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/README.md#mcp-server),
[tool registration](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/internal/cli/mcp.go),
[transport](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/internal/mcpserver/mcpserver.go).

The default tools are `doctor`, `status`, `logs`, `api_ping`, `query`,
`documents_get`, `documents_list`, `users_list`, `config_list`, `config_whoami`,
`version`, `init`, `render`, `up`, `smoke_test`, `documents_create`,
`documents_upload`, `upgrade`, `migrate`, and `backup`.
These are not read-only: document writes and deployment operations are enabled.
The process has the host user's privileges; the MCP wrapper is not a sandbox.
Source: [tool registration](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/internal/cli/mcp.go).

`down`, `clean`, `restore`, `secrets_rotate`, `users_delete`, and `config_delete`
require `--allow-destructive`. Security-changing `init` options require
`--allow-insecure`. Neither gate should be enabled for a first trial.
Tools do not accept passwords or expose secret-reading commands. Results are
limited to 16,384 bytes by default; `--max-result-bytes 0` removes that limit.
Source: [MCP documentation](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/README.md#mcp-server).

## Agent Skill

The skill is embedded instruction text teaching installation, operation,
troubleshooting, JSON output, and approval rules. It is not another MCP server.
The installer writes `.claude/skills/openarch/SKILL.md`; other agents can use
`openarch skill show` and their own supported skill location. Reinstall after
upgrading the CLI; replacing edited content requires `--force`.
Sources: [skill documentation](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/README.md#agent-skill),
[skill content](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/skills/openarch/SKILL.md).

## Documented setup, not executed

```sh
brew install AlfrescoLabs/tap/openarch

# MCP against a CLI-managed workspace:
claude mcp add openarch -- openarch mcp --dir /absolute/path/to/workspace

# Skill for the current project, or user-wide:
openarch skill install
openarch skill install --dir ~
```

The CLI also supports existing servers through saved contexts. Its documented
`config set --name NAME -s URL -u USER` flow prompts privately for a password
and verifies the connection. Use `openarch mcp --context NAME` rather than
initializing or overwriting this project's Compose files. Prefer a limited
OpenArch account and MCP client approvals for an initial API-only evaluation.
Source: [saved connections](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/README.md#saved-connections).

Requirements are Docker/Compose v2+, approximately 4 GB Docker memory, and Go
1.26+ only for source builds. macOS context credentials use Keychain, with a
warned private-file fallback if the OS store is unavailable. Generated deployments
default to loopback binding and backend authentication, but HTTPS is off by
default. Sources: [requirements](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/README.md#requirements),
[connections](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/README.md#saved-connections),
[workspace options](https://github.com/AlfrescoLabs/openarch-cli/blob/v0.4.2/README.md#create-a-workspace).

## Separate Content Lake retrieval MCP

The Content Lake RAG service has a distinct MCP implementation with
`secureSearch`, `getDocument`, and `listSources`, enabled by `RAG_MCP_ENABLED`.
This predates the CLI work and serves authenticated content retrieval rather
than deployment management. Its synchronous WebMVC transport is separate from
the CLI's stdio transport.
Sources: [server source](https://github.com/AlfrescoLabs/content-lake-app/blob/045e3abceaee0ebae113b1928e138c9c8080606d/common/rag-service/src/main/java/org/hyland/contentlake/rag/mcp/ContentLakeMcpServer.java),
[August 26 implementation commit](https://github.com/AlfrescoLabs/content-lake-app/commit/21b73070b7e128b002832c280cf1c1b46d0f88d9).

## Local comparison and verification limits

The local outer checkout uses `haaldinger/OpenArchStudio`, branch `master`,
commit `a2a3d6ffe8fb924e257141e5be70c98ab68c80a8`, dated October 27.
It already had a modified Studio submodule before this research. This is not
the current upstream main; no precise commits-behind count was established.

Research used public GitHub API/source; Firecrawl was unavailable to the
research agent. The release README's install, context, MCP, and skill sections
were independently checked. No installation, pull, upgrade, server launch,
credential change, or runtime compatibility test was performed. Existing
Studio/OpenArch image compatibility remains unverified.