# ─── Stage 1: dependency resolver ──────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /build

# Install build tools only in this stage — not in final image
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install --upgrade pip && \
    pip install --no-cache-dir hatchling && \
    pip install --no-cache-dir ".[dev]" --target /build/deps

# ─── Stage 2: runtime image ────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

# Security: run as non-root user
RUN groupadd --gid 1001 bioclaw && \
    useradd --uid 1001 --gid 1001 --no-create-home --shell /sbin/nologin bioclaw

# Remove SUID/SGID binaries not needed at runtime
RUN find / -perm /6000 -type f -exec chmod a-s {} \; 2>/dev/null || true

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /build/deps /usr/local/lib/python3.11/site-packages

# Copy application source — this layer is mounted read-only at runtime
COPY src/ ./src/

# Certs directory — must be mounted from host at runtime
# (container image contains no secrets whatsoever)
RUN mkdir -p /app/certs && chown bioclaw:bioclaw /app/certs

# Logs volume mountpoint
RUN mkdir -p /app/logs && chown bioclaw:bioclaw /app/logs

# Drop all capabilities; this is enforced again in docker-compose but belt+braces
USER bioclaw

# Health check — hits the unauthenticated /health endpoint via localhost
# (nginx is the TLS terminator; internal port 8000 is plain HTTP)
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "src.api.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--no-access-log"]
