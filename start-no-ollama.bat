@echo off
REM OpenArch Studio Startup Script (No Ollama) - Windows
REM Usage: start-no-ollama.bat [up|down|logs|build]

setlocal enabledelayedexpansion

set "COMPOSE_FILE=compose.no-ollama.yaml"
set "ENV_FILE=.env.no-ollama"
set "ACTION=%1"

if "%ACTION%"=="" set "ACTION=up"

cd /d "%~dp0"

echo ════════════════════════════════════════════════════════════════════════════════
echo OpenArch Studio ^(No Ollama^)
echo ════════════════════════════════════════════════════════════════════════════════
echo.

if /i "%ACTION%"=="up" (
    echo 🚀 Starting OpenArch Studio ^(without Ollama^)...
    echo    Compose file: %COMPOSE_FILE%
    echo    Env file:     %ENV_FILE%
    echo.
    docker compose -f "%COMPOSE_FILE%" --env-file "%ENV_FILE%" up -d --build
    echo.
    echo ✅ Services starting. Waiting for health checks...
    timeout /t 10 /nobreak
    echo.
    echo 📊 Service Status:
    docker compose -f "%COMPOSE_FILE%" ps
    echo.
    echo 🌐 Access Points:
    echo    Studio UI:          http://localhost:8900
    echo    Studio API:         http://localhost:8800
    echo    OpenArch API:       http://localhost:8080/swagger-ui/index.html
    echo    OpenSearch UI:      http://localhost:5601
    echo.
    echo 📝 Default Credentials: admin:password
    echo.
) else if /i "%ACTION%"=="down" (
    echo ⏹️  Stopping OpenArch Studio...
    docker compose -f "%COMPOSE_FILE%" down
    echo ✅ Services stopped
    echo.
) else if /i "%ACTION%"=="down-volumes" (
    echo ⏹️  Stopping OpenArch Studio and removing all volumes ^(DATA LOSS!^)...
    docker compose -f "%COMPOSE_FILE%" down -v
    echo ✅ Services stopped and volumes removed
    echo.
) else if /i "%ACTION%"=="logs" (
    echo 📋 Streaming logs ^(Ctrl+C to exit^)...
    docker compose -f "%COMPOSE_FILE%" logs -f
) else if /i "%ACTION%"=="build" (
    echo 🔨 Building Docker images...
    docker compose -f "%COMPOSE_FILE%" build
    echo ✅ Build complete
    echo.
) else if /i "%ACTION%"=="health" (
    echo 🔍 Checking service health...
    echo.
    echo Studio API:
    curl -s http://localhost:8800/api/health 2>nul
    echo.
    echo OpenArch:
    curl -s -u admin:password http://localhost:8080/api/health 2>nul
    echo.
) else if /i "%ACTION%"=="ps" (
    echo 📊 Current Service Status:
    docker compose -f "%COMPOSE_FILE%" ps
    echo.
) else if /i "%ACTION%"=="status" (
    echo 📊 Current Service Status:
    docker compose -f "%COMPOSE_FILE%" ps
    echo.
) else (
    echo ❌ Unknown action: %ACTION%
    echo.
    echo Usage: %0 [action]
    echo.
    echo Actions:
    echo   up              - Start all services ^(default^)
    echo   down            - Stop services ^(keep volumes^)
    echo   down-volumes    - Stop services and delete all data
    echo   logs            - Stream service logs
    echo   build           - Build Docker images
    echo   health          - Check service health
    echo   ps, status      - Show current service status
    echo.
    exit /b 1
)

endlocal
