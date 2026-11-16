# OpenArch Studio — Running Without Ollama

This guide walks you through starting OpenArch Studio without Ollama to avoid IT scrutiny while still getting the core functionality up and running.

## Quick Start (No Models)

Run from the `pocs/openarch-studio` directory:

```bash
# Use the no-ollama compose file and env
docker compose -f compose.no-ollama.yaml --env-file .env.no-ollama up -d --build
```

This starts:
- **OpenArch** (port 8080): Document storage, indexing, and search
- **OpenSearch** (port 9200): Vector and full-text search engine
- **MongoDB** (port 27017): Document metadata store
- **Studio API** (port 8800): Backend-for-frontend service
- **Studio UI** (port 8900): Web interface
- **Tika** (port 9998): Document text extraction fallback
- **Docling** (port 5001): Advanced layout-aware document extraction

**NOT included:**
- Ollama (local LLM runtime)
- Reranker (optional, can be added separately)

## What Works Without Models

✅ **Document Management:**
- Upload documents
- Browse folder structure
- Download binaries

✅ **Search:**
- Keyword/full-text search (BM25)
- OpenArch query API
- Hybrid search (keyword + vector, if embeddings are provided)

❌ **Limited Without Models:**
- Chat/Q&A (requires `STUDIO_CHAT_MODEL`)
- Document field extraction (requires `STUDIO_EXTRACT_MODEL`)
- Semantic search/embeddings (requires `STUDIO_EMBEDDING_MODEL`)
- Reranking (requires `STUDIO_RERANKER_URL`)

## Adding Models Later (Without Ollama)

If you get approval to use external model APIs, you can enable them without Ollama:

### Option A: OpenAI

1. Set environment variables:
   ```bash
   export OPENAI_API_KEY="sk-your-key-here"
   ```

2. Update `.env.no-ollama`:
   ```
   STUDIO_MODEL_BASE_URL=https://api.openai.com/v1
   STUDIO_EMBEDDING_MODEL=text-embedding-3-small
   STUDIO_CHAT_MODEL=gpt-4-turbo
   STUDIO_EXTRACT_MODEL=gpt-4-turbo
   ```

3. Restart:
   ```bash
   docker compose -f compose.no-ollama.yaml --env-file .env.no-ollama down
   docker compose -f compose.no-ollama.yaml --env-file .env.no-ollama up -d
   ```

### Option B: Remote Ollama (elsewhere in your infrastructure)

1. Update `.env.no-ollama`:
   ```
   STUDIO_MODEL_BASE_URL=http://<remote-host>:11434/v1
   STUDIO_EMBEDDING_MODEL=nomic-embed-text
   STUDIO_CHAT_MODEL=llama3.2:3b
   STUDIO_EXTRACT_MODEL=llama3.2:3b
   ```

2. Restart:
   ```bash
   docker compose -f compose.no-ollama.yaml --env-file .env.no-ollama down
   docker compose -f compose.no-ollama.yaml --env-file .env.no-ollama up -d
   ```

### Option C: Any OpenAI-Compatible Provider

Replace `https://api.openai.com/v1` with your provider's endpoint (e.g., Anthropic, Azure, etc.).

## Accessing Studio

Once running:

- **Studio UI:** http://localhost:8900
- **OpenArch API:** http://localhost:8080/swagger-ui/index.html
- **OpenSearch Dashboards:** http://localhost:5601 (optional, useful for debugging)

Default credentials: `admin:password`

## Checking Health

```bash
# API health
curl http://localhost:8800/api/health

# OpenArch health
curl -u admin:password http://localhost:8080/api/health

# Docker logs
docker compose -f compose.no-ollama.yaml logs -f studio-api
```

## Stopping

```bash
docker compose -f compose.no-ollama.yaml down
```

To also clean up volumes (warning: deletes all data):

```bash
docker compose -f compose.no-ollama.yaml down -v
```

## Switching Back to Ollama Later

When you have approval or want to try locally again:

```bash
# Original compose (includes Ollama)
docker compose up -d --build

# Then pull models:
docker compose exec ollama ollama pull nomic-embed-text
docker compose exec ollama ollama pull llama3.2:3b
```

---

**Note:** This setup prioritizes IT compliance by eliminating local LLM/ML workloads. The core document management and search features work great without models. Add external model services only as needed with proper approvals.
