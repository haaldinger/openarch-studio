# 📊 OpenArch Studio - No Ollama: Visual Quick Reference

## 🗂️ Files Location

```
OpenArch-main/
└── pocs/
    └── openarch-studio/
        ├── 📋 SETUP_SUMMARY.md           ← START HERE
        ├── 📋 README_NO_OLLAMA.md        ← Full guide
        ├── 📋 QUICKSTART_NO_OLLAMA.md    ← Quick ref
        │
        ├── 🐳 compose.no-ollama.yaml     ← Docker config
        ├── ⚙️  .env.no-ollama             ← Environment vars
        ├── 🚀 start-no-ollama.sh         ← Startup (macOS/Linux)
        ├── 🚀 start-no-ollama.bat        ← Startup (Windows)
        │
        ├── [existing files...]
        └── [existing directories...]
```

## ⚡ Quick Command Reference

### macOS / Linux
```bash
cd pocs/openarch-studio

# Start
./start-no-ollama.sh up

# Monitor
./start-no-ollama.sh logs

# Stop
./start-no-ollama.sh down
```

### Windows (PowerShell / CMD)
```cmd
cd pocs\openarch-studio

REM Start
start-no-ollama.bat up

REM Monitor
start-no-ollama.bat logs

REM Stop
start-no-ollama.bat down
```

## 📱 Service URLs

| Service | URL | Use |
|---------|-----|-----|
| **Studio UI** | http://localhost:8900 | 👉 Start here - Main interface |
| **OpenArch API** | http://localhost:8080 | Document storage API |
| **Studio API** | http://localhost:8800 | Backend API |
| **OpenSearch** | http://localhost:5601 | Search analytics (optional) |

**Credentials:** `admin` / `password`

## 🎯 Service Status

```bash
./start-no-ollama.sh health    # Quick health check
./start-no-ollama.sh ps        # List services
./start-no-ollama.sh logs      # View logs
```

## 🔄 Data Persistence

```bash
./start-no-ollama.sh down          # Stop (data saved)
./start-no-ollama.sh down-volumes  # Stop (delete all data ⚠️)
./start-no-ollama.sh up            # Restart (data restored)
```

## 📊 Architecture Without Ollama

```
        Your Browser
              │
              ▼
      Studio UI (8900)
              │
              ▼
      Studio API (8800)
         ┌────────────────────┐
         │   • No LLMs        │
         │   • Docling (5001) │
         │   • Tika (9998)    │
         └─────────┬──────────┘
                   │
         ┌─────────┴─────────┐
         ▼                   ▼
    OpenArch (8080)   OpenSearch (9200)
         ▼                   ▼
    MongoDB (27017)   Search & Index
  Document Metadata

✅ All core features work
⚠️  No embedding, chat, extraction without models
✅ Add external models anytime
```

## 🎓 First Steps

1. **Terminal Window 1 - Start services:**
   ```bash
   cd pocs/openarch-studio
   ./start-no-ollama.sh up
   ```
   Wait for ✅ confirmation

2. **Browser - Open UI:**
   - http://localhost:8900
   - Login: `admin` / `password`

3. **Try it:**
   - Create a folder
   - Upload a document
   - Search for it

4. **Terminal Window 2 - Monitor (optional):**
   ```bash
   cd pocs/openarch-studio
   ./start-no-ollama.sh logs
   ```

## 🎛️ Customization Examples

### Add OpenAI Models

Edit `.env.no-ollama`:
```env
STUDIO_MODEL_BASE_URL=https://api.openai.com/v1
STUDIO_EMBEDDING_MODEL=text-embedding-3-small
STUDIO_CHAT_MODEL=gpt-4-turbo
STUDIO_EXTRACT_MODEL=gpt-4-turbo
```

Set API key and restart:
```bash
export OPENAI_API_KEY="sk-..."
./start-no-ollama.sh down
./start-no-ollama.sh up
```

### Use Remote Ollama

Edit `.env.no-ollama`:
```env
STUDIO_MODEL_BASE_URL=http://10.0.1.100:11434/v1
STUDIO_EMBEDDING_MODEL=nomic-embed-text
STUDIO_CHAT_MODEL=llama3.2:3b
STUDIO_EXTRACT_MODEL=llama3.2:3b
```

Restart:
```bash
./start-no-ollama.sh down
./start-no-ollama.sh up
```

## 🆘 Troubleshooting

| Problem | Solution |
|---------|----------|
| Docker not found | Install Docker Desktop |
| Port already in use | Change ports in `compose.no-ollama.yaml` |
| Services timeout | Wait longer, check `./start-no-ollama.sh logs` |
| Data lost | Use `down` not `down-volumes` |
| Need original Ollama setup | Run `docker compose up -d` instead |

## 📚 Documentation Map

- **SETUP_SUMMARY.md** ← Overview & quick start
- **README_NO_OLLAMA.md** ← Complete guide
- **QUICKSTART_NO_OLLAMA.md** ← Operations reference
- **compose.no-ollama.yaml** ← Docker config details
- **.env.no-ollama** ← Customization options

## ✅ Verification Checklist

After `./start-no-ollama.sh up`:

- [ ] All services show "healthy"
- [ ] Studio UI opens at http://localhost:8900
- [ ] Can login with admin/password
- [ ] Can create a folder
- [ ] Can search documents
- [ ] No Ollama service running (IT-friendly ✓)

---

**Everything's ready!** Run `./start-no-ollama.sh up` to get started.

Questions? See **README_NO_OLLAMA.md** for detailed docs.
