# OpenArch Studio — No Ollama Setup Guide

**Status:** ✅ Ready to run without Ollama

This folder contains everything you need to run OpenArch Studio while avoiding local LLM/ML workloads that might trigger IT scrutiny.

## 📦 What's New

Three files have been added to support running without Ollama:

| File | Purpose |
|------|---------|
| `compose.no-ollama.yaml` | Docker Compose config without Ollama service |
| `.env.no-ollama` | Environment variables configured for no-model operation |
| `start-no-ollama.sh` / `start-no-ollama.bat` | Convenient startup scripts (Unix/Windows) |
| `QUICKSTART_NO_OLLAMA.md` | Detailed operational guide |

## 🚀 Quick Start (< 5 minutes)

### macOS / Linux

```bash
cd pocs/openarch-studio
./start-no-ollama.sh up
```

### Windows

```cmd
cd pocs\openarch-studio
start-no-ollama.bat up
```

Then visit:
- **Studio UI:** http://localhost:8900
- **OpenArch API:** http://localhost:8080/swagger-ui
- **Credentials:** admin / password

## 🎯 What Works

### ✅ Core Features (No LLMs Required)

- **Document Management:** Upload, organize, download files
- **Full-Text Search:** Keyword search with BM25 ranking
- **OpenArch Query API:** SQL-like document queries
- **Folder Hierarchy:** Create, move, delete folders
- **Binary Storage:** Store and retrieve any file type
- **Access Control:** Permission-based filtering
- **OpenSearch Integration:** Direct vector/keyword search access

### ⚠️ Limited Without Models

- **No Chat/Q&A:** Requires `STUDIO_CHAT_MODEL`
- **No Field Extraction:** Requires `STUDIO_EXTRACT_MODEL`
- **No Semantic Search:** Requires `STUDIO_EMBEDDING_MODEL`
- **No Reranking:** Requires `STUDIO_RERANKER_URL` (optional)

**Note:** These features enhance functionality but are not required for the core document management system.

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Studio Web (8900)                        │
│                    React + TypeScript UI                    │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│                   Studio API (8800)                         │
│                 FastAPI Backend-for-Frontend                │
│        (Docling extraction, OpenArch integration)           │
└──┬──────────────────────────────┬──────────────────────────┐
   │                              │                          │
   ▼                              ▼                          ▼
OpenArch (8080)        Docling (5001)              Tika (9998)
│                      Text Layout Extraction    │ Document Parsing
├─OpenSearch (9200)    │ (Tables, OCR, etc)       │
│  Vector/BM25 Search  │                         │
│                      │                         │
└─MongoDB (27017)      └─────────────────────────┘
   Document Metadata

NOT INCLUDED:
  ✗ Ollama (local LLMs)
  ✗ Reranker (optional cross-encoder)
  ✓ All other services operational
```

## 🔧 Customization

### Add External Models Later

If you get approval or infrastructure support, you can add model features:

#### OpenAI Integration

```bash
# Set your API key in the shell
export OPENAI_API_KEY="sk-your-key"

# Edit .env.no-ollama to enable:
# STUDIO_MODEL_BASE_URL=https://api.openai.com/v1
# STUDIO_EMBEDDING_MODEL=text-embedding-3-small
# STUDIO_CHAT_MODEL=gpt-4-turbo
# STUDIO_EXTRACT_MODEL=gpt-4-turbo

# Restart
./start-no-ollama.sh down
./start-no-ollama.sh up
```

#### Remote Ollama (on another server)

```bash
# Edit .env.no-ollama
# STUDIO_MODEL_BASE_URL=http://10.0.1.100:11434/v1
# STUDIO_EMBEDDING_MODEL=nomic-embed-text
# STUDIO_CHAT_MODEL=llama3.2:3b
# STUDIO_EXTRACT_MODEL=llama3.2:3b

# Restart
./start-no-ollama.sh down
./start-no-ollama.sh up
```

#### Any OpenAI-Compatible Provider

Replace the base URL with any provider's endpoint (Azure, Anthropic via proxy, etc.).

## 📋 Service Management

### View Status

```bash
./start-no-ollama.sh ps          # List running services
./start-no-ollama.sh health      # Check service health
```

### View Logs

```bash
./start-no-ollama.sh logs        # Stream all service logs (Ctrl+C to exit)

# Or Docker directly for a specific service:
docker compose -f compose.no-ollama.yaml logs -f studio-api
```

### Stop Services

```bash
./start-no-ollama.sh down        # Stop (keep data)
./start-no-ollama.sh down-volumes  # Stop and delete all data (WARNING!)
```

## 🧪 Testing

### Upload a Document

```bash
curl -X POST \
  -u admin:password \
  -H "Content-Type: application/json" \
  -d '{
    "sys_primaryType": "SysFolder",
    "sys_title": "Test Folder"
  }' \
  http://localhost:8080/api/documents/00000000-0000-0000-0000-000000000000
```

### Search Documents

```bash
curl -X POST \
  -u admin:password \
  -H "Content-Type: application/json" \
  -d '{
    "repositoryId": "default",
    "query": "SELECT * FROM SysFolder LIMIT 10",
    "limit": 10,
    "offset": 0
  }' \
  http://localhost:8080/api/query | python -m json.tool
```

### Check Studio API Health

```bash
curl http://localhost:8800/api/health | python -m json.tool
```

## 🔄 Switching Between Configurations

### To Use Ollama Locally (requires IT approval)

```bash
# Stop current stack
./start-no-ollama.sh down

# Start with Ollama
docker compose up -d --build

# Pull models (first time only)
docker compose exec ollama ollama pull nomic-embed-text
docker compose exec ollama ollama pull llama3.2:3b
```

### Back to No-Ollama

```bash
docker compose down
./start-no-ollama.sh up
```

## 🐛 Troubleshooting

### Services won't start

```bash
# Check Docker
docker --version

# Check compose syntax
docker compose -f compose.no-ollama.yaml config

# View detailed logs
./start-no-ollama.sh logs
```

### High memory usage

The stack uses ~2-3 GB by default. To reduce resource use:

1. Reduce OpenSearch heap (edit compose.no-ollama.yaml):
   ```yaml
   OPENSEARCH_JAVA_OPTS: "-Xms256m -Xmx256m"
   ```

2. Reduce MongoDB cache: Native small footprint, no tuning needed

### API endpoints slow or unresponsive

1. Wait for startup: Services take ~30-60 seconds to become ready
2. Check health: `./start-no-ollama.sh health`
3. Check logs: `./start-no-ollama.sh logs`
4. Increase timeouts in `.env.no-ollama` if needed

### Models don't work (expected without config)

This is by design. To add models:

1. Set `STUDIO_MODEL_BASE_URL` in `.env.no-ollama`
2. Set corresponding model names
3. Provide authentication if needed (API keys, etc.)
4. Restart services

## 📚 Documentation

- **OpenArch Docs:** https://docs.hyland.com/r/Current/Hyland-Content-REST-API
- **Studio Features:** See `docs/` folder in this repo
- **API Examples:** See `ftests/bruno-tests/` for cURL examples

## ✉️ Getting Help

- **OpenArch Issues:** GitHub Issues in this repository
- **Local Setup:** See logs and service health checks above
- **IT Questions:** Reference this setup—no local ML workloads, all external services

## 🎓 Next Steps

1. ✅ Start services: `./start-no-ollama.sh up`
2. 🌐 Open UI: http://localhost:8900
3. 📄 Upload test documents
4. 🔍 Test keyword search
5. 💬 When ready: Add external models from approved providers

---

**Last Updated:** November 2026
**Configuration:** No Ollama, externally-managed models only
