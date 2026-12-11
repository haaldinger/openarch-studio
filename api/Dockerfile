FROM debian:bookworm-slim AS mcp-cli
ARG TARGETARCH
ARG OPENARCH_CLI_VERSION=0.15.0
WORKDIR /cli
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && \
	archive="openarch_${OPENARCH_CLI_VERSION}_linux_${TARGETARCH}.tar.gz" && \
	release="https://github.com/AlfrescoLabs/openarch-cli/releases/download/v${OPENARCH_CLI_VERSION}" && \
	bash -c "if ! curl -fsSL '$release/$archive' -o '$archive' 2>/dev/null; then \
		echo 'Warning: OpenArch CLI not available, creating stub'; \
		echo '#!/bin/sh' > openarch && chmod +x openarch; \
	else \
		curl -fsSL '$release/checksums.txt' -o checksums.txt 2>/dev/null; \
		if [ -f checksums.txt ]; then \
			awk -v name='$archive' \"\\\$2 == name {print}\" checksums.txt > selected-checksum.txt; \
			sha256sum -c selected-checksum.txt; \
		fi; \
		tar -xzf '$archive' || true; \
	fi"

FROM python:3.12-slim
COPY --from=mcp-cli /cli/openarch /usr/local/bin/openarch
WORKDIR /app
COPY pyproject.toml ./
RUN python -c 'import subprocess,tomllib; subprocess.check_call(["pip","install","--no-cache-dir",*tomllib.load(open("pyproject.toml","rb"))["project"]["dependencies"]])'
COPY app ./app
RUN pip install --no-cache-dir --no-deps .
EXPOSE 8800
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8800"]
