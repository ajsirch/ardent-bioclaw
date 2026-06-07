# Configuration & Setup Guide

## Overview

Ardent BioClaw is configured entirely through a single `.env` file at the project root. No configuration is baked into the Docker image — the container reads all secrets and options at startup from this file. This guide walks through first-time setup, every available option, TLS certificate management, and the path to a production deployment.

---

## Prerequisites

| Requirement | Minimum version | Notes |
|---|---|---|
| Docker Desktop | 4.x | Linux, Mac, or Windows with WSL2 |
| Python | 3.11+ | Only needed for setup scripts |
| OpenSSL | Any recent | Ships with Git for Windows; pre-installed on Mac/Linux |
| Gemini API key | — | [Get one at Google AI Studio](https://aistudio.google.com/app/apikey) |

---

## First-Time Setup

### Step 1 — Create your `.env` file

```bash
cp .env.example .env
```

On Windows PowerShell:
```powershell
Copy-Item .env.example .env
```

The `.env` file is listed in `.gitignore` and will never be committed.

---

### Step 2 — Generate a UUID API key

```bash
python scripts/gen_api_key.py
```

This writes a cryptographically random UUID v4 into `.env` as `SERVICE_API_KEY`. Keep this value secret — it is the only credential that protects the service endpoint.

To regenerate (invalidates the old key immediately on next restart):
```bash
python scripts/gen_api_key.py --force
```

---

### Step 3 — Generate TLS certificates

**Linux / Mac:**
```bash
bash scripts/gen_certs.sh
# Optional: custom hostname and validity period
bash scripts/gen_certs.sh myserver.local 365
```

**Windows PowerShell:**
```powershell
.\scripts\gen_certs.ps1
# Optional: custom hostname and validity period
.\scripts\gen_certs.ps1 -Hostname myserver.local -Days 365
```

This generates `certs/server.key` (private key) and `certs/server.crt` (certificate) using RSA-4096 with a Subject Alternative Name (SAN) for `localhost` and `127.0.0.1`.

> **Self-signed certificate behaviour:** Browsers and `curl` will show a certificate warning. Use `curl -k` (or `--insecure`) during development. See [Moving to a Production Certificate](#moving-to-a-production-certificate) below.

---

### Step 4 — Add your Gemini API key

Open `.env` and set:

```env
GEMINI_API_KEY=AIza...your_key_here
```

This is the only mandatory key. All other keys are optional (with graceful fallback behaviour if absent).

---

### Step 5 — Build and start

```bash
# Build the Docker image
docker compose -f docker/docker-compose.yml build

# Start in the background
docker compose -f docker/docker-compose.yml up -d
```

Or with Make:
```bash
make build && make up
```

---

### Step 6 — Verify

```bash
# Health check — no auth required
curl -k https://localhost:8443/health

# Expected response:
# {"status":"ok","model":"gemini-2.0-flash","skills_loaded":14,"version":"0.1.0"}

# Test the agent (replace <KEY> with your SERVICE_API_KEY)
curl -k -X POST https://localhost:8443/execute \
  -H "Authorization: Bearer <KEY>" \
  -H "Content-Type: application/json" \
  -d '{"query": "What is Gaucher disease and how is it treated?"}'
```

---

## Environment Variable Reference

All variables are read from `.env` at container startup. Defaults apply when a variable is omitted or blank (except where marked **required**).

### Gemini LLM

| Variable | Required | Default | Description |
|---|---|---|---|
| `GEMINI_API_KEY` | **Yes** | — | Google AI Studio API key. Never commit this. |
| `GEMINI_MODEL` | No | `gemini-2.0-flash` | Model to use. See supported models below. |
| `GEMINI_MAX_OUTPUT_TOKENS` | No | `8192` | Maximum tokens in the agent's response. |
| `GEMINI_TEMPERATURE` | No | `0.2` | Sampling temperature (0.0–2.0). Lower = more factual, less creative. `0.2` is recommended for medical queries. |

**Supported Gemini models** (set `GEMINI_MODEL` to any of these):

| Model ID | Speed | Context | Best for |
|---|---|---|---|
| `gemini-2.0-flash` | Fast | 1M tokens | Default — best balance of speed and quality |
| `gemini-2.0-flash-lite` | Fastest | 1M tokens | High-throughput, lower cost, simpler queries |
| `gemini-1.5-pro` | Moderate | 2M tokens | Complex multi-document reasoning |
| `gemini-2.5-flash` | Fast | 1M tokens | Latest flash variant with thinking mode |

---

### Service Authentication

| Variable | Required | Default | Description |
|---|---|---|---|
| `SERVICE_API_KEY` | **Yes** | — | UUID v4 bearer token. Generate with `python scripts/gen_api_key.py`. |

All requests to `/execute` and `/skills` must include:
```
Authorization: Bearer <SERVICE_API_KEY>
```
The comparison uses `hmac.compare_digest` to prevent timing attacks.

---

### Network / TLS

| Variable | Required | Default | Description |
|---|---|---|---|
| `SERVICE_PORT` | No | `8443` | HTTPS port exposed on the host. |
| `SSL_CERT_PATH` | No | `/app/certs/server.crt` | Path **inside the container** to the TLS certificate. |
| `SSL_KEY_PATH` | No | `/app/certs/server.key` | Path **inside the container** to the TLS private key. |

> The `certs/` host directory is bind-mounted into the container as read-only at `/app/certs`. nginx reads the same certs from `/etc/nginx/ssl/`. Do not change these paths unless you also update `docker-compose.yml`.

---

### Logging

| Variable | Required | Default | Description |
|---|---|---|---|
| `LOG_LEVEL` | No | `INFO` | One of `DEBUG`, `INFO`, `WARNING`, `ERROR`. |
| `LOG_FORMAT` | No | `console` | `console` for human-readable output; `json` for structured log ingestion (Datadog, Loki, etc.). |

Logs are written to stdout and to the `bioclaw_logs` Docker named volume (mounted at `/app/logs` in the container).

To tail logs:
```bash
docker compose -f docker/docker-compose.yml logs -f
# or:
make logs
```

---

### Rate Limiting

Rate limiting is enforced by nginx — not by the application itself — so it cannot be bypassed by direct container access.

| Variable | Required | Default | Description |
|---|---|---|---|
| `RATE_LIMIT_RPS` | No | `10` | Requests per second per client IP. |
| `RATE_LIMIT_BURST` | No | `20` | Queue depth before returning HTTP 429. |

These values are written into `docker/nginx/nginx.conf`. If you change them in `.env`, you must also update `nginx.conf` manually (the nginx config is static; it does not read `.env` at runtime).

---

### External Data Sources

These are optional. Skills degrade gracefully when keys are absent — they return an explanatory message rather than failing silently.

| Variable | Required | Default | Notes |
|---|---|---|---|
| `NCBI_API_KEY` | No | _(blank)_ | Raises NCBI rate limit from 3 req/s to 10 req/s. Register free at [ncbi.nlm.nih.gov/account](https://www.ncbi.nlm.nih.gov/account/). |
| `NCBI_EMAIL` | No | `ardent-bioclaw@example.com` | NCBI requires an email for Entrez calls. Set to your email. |
| `OMIM_API_KEY` | No | _(blank)_ | Required for the `omim_lookup` skill. Request free academic access at [omim.org/api](https://www.omim.org/api). Without it, OMIM queries return a configuration message. |
| `HTTP_PROXY` | No | _(blank)_ | HTTP proxy for outbound skill API calls (e.g., `http://proxy.corp:8080`). |
| `HTTPS_PROXY` | No | _(blank)_ | HTTPS proxy for outbound skill API calls. |

**Getting an NCBI API key (5 minutes):**
1. Go to [ncbi.nlm.nih.gov/account](https://www.ncbi.nlm.nih.gov/account/)
2. Sign in with NCBI, Google, or your institution
3. Go to Settings → API Key Management → Create an API Key
4. Paste the key into `.env` as `NCBI_API_KEY`

**Getting an OMIM API key:**
1. Go to [omim.org/api](https://www.omim.org/api)
2. Submit the request form (academic/research use is approved within a few days)
3. Paste the key into `.env` as `OMIM_API_KEY`

---

### Skill Registry

| Variable | Required | Default | Description |
|---|---|---|---|
| `DISABLED_SKILLS` | No | _(blank)_ | Comma-separated list of skill slugs to exclude at startup. Example: `omim_lookup,preprint_search` |
| `MAX_CONCURRENT_SKILLS` | No | `4` | Maximum skills the agent may call simultaneously within a single turn. |
| `SKILL_TIMEOUT_SECONDS` | No | `30` | Per-skill HTTP timeout in seconds. Increase for slow external APIs. |

**Available skill slugs** (use in `DISABLED_SKILLS`):

| Slug | Disabling impact |
|---|---|
| `orphanet_lookup` | Loses Orphanet disease classification and prevalence data |
| `omim_lookup` | Loses OMIM gene-disease relationships (already gated by `OMIM_API_KEY`) |
| `gene_summary` | Loses NCBI gene function summaries |
| `clinvar_variants` | Loses ClinVar pathogenic variant data |
| `clinical_trials` | Loses ClinicalTrials.gov recruiting study search |
| `pubmed_search` | Loses PubMed literature search |
| `preprint_search` | Loses bioRxiv/medRxiv preprint search |
| `drug_research` | Loses OpenFDA approved drug information |
| `compassionate_use` | Loses FDA expanded access program search |
| `drug_pipeline` | Loses drug development pipeline summary |
| `gene_therapy_tracker` | Loses gene/cell therapy trial tracking |
| `nih_reporter` | Loses NIH-funded research project search |
| `patient_orgs` | Loses patient advocacy organisation directory |
| `patient_registries` | Loses patient registry search |
| `financial_assistance` | Loses financial assistance program directory |
| `specialist_finder` | Loses specialist and expert centre search |

---

## Moving to a Production Certificate

The self-signed certificate is suitable for internal or development use only. Two upgrade paths are available.

### Option A — Let's Encrypt (free, auto-renewing)

This is the recommended path for any internet-facing deployment.

**Requirements:** A real domain name pointed at your server via DNS.

```bash
# 1. Install certbot
#    Ubuntu/Debian:
sudo apt install certbot
#    Mac (Homebrew):
brew install certbot

# 2. Stop the nginx container temporarily (certbot needs port 80)
docker compose -f docker/docker-compose.yml stop bioclaw_nginx

# 3. Obtain certificate
sudo certbot certonly --standalone -d your.domain.com

# 4. Update .env
SSL_CERT_PATH=/etc/letsencrypt/live/your.domain.com/fullchain.pem
SSL_KEY_PATH=/etc/letsencrypt/live/your.domain.com/privkey.pem

# 5. Update docker-compose.yml volumes for bioclaw_app and bioclaw_nginx
#    Replace ../certs/server.crt with /etc/letsencrypt/live/your.domain.com/fullchain.pem
#    Replace ../certs/server.key with /etc/letsencrypt/live/your.domain.com/privkey.pem

# 6. Enable OCSP stapling in nginx.conf — change:
#    ssl_stapling off;
# to:
#    ssl_stapling on;
#    ssl_stapling_verify on;

# 7. Restart
docker compose -f docker/docker-compose.yml up -d

# 8. Set up auto-renewal (add to crontab)
0 3 * * * certbot renew --quiet && docker compose -f /path/to/docker/docker-compose.yml restart bioclaw_nginx
```

### Option B — Commercial CA (DigiCert, Sectigo, etc.)

```bash
# 1. Generate a CSR (certificate signing request)
openssl req -new -newkey rsa:4096 -nodes \
  -keyout certs/server.key \
  -out    certs/server.csr \
  -subj   "/CN=your.domain.com/O=Your Organisation/C=US"

# 2. Submit certs/server.csr to your CA
#    They will return a signed certificate (server.crt) and optionally a chain file.

# 3. If the CA provides an intermediate chain, concatenate:
cat server.crt ca-chain.crt > certs/server.crt

# 4. No .env changes needed if you kept the default cert paths.
#    Restart the service:
docker compose -f docker/docker-compose.yml restart
```

### Trusting the self-signed cert for local testing

To suppress `curl -k` warnings during development, import `certs/server.crt` into your OS trust store:

**Windows:**
```powershell
Import-Certificate -FilePath "certs\server.crt" -CertStoreLocation Cert:\LocalMachine\Root
```

**Mac:**
```bash
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain certs/server.crt
```

**Linux (Ubuntu/Debian):**
```bash
sudo cp certs/server.crt /usr/local/share/ca-certificates/ardent-bioclaw.crt
sudo update-ca-certificates
```

---

## Docker Lifecycle Commands

```bash
# First-time build
docker compose -f docker/docker-compose.yml build

# Start (background)
docker compose -f docker/docker-compose.yml up -d

# Stop
docker compose -f docker/docker-compose.yml down

# Restart (e.g. after .env change)
docker compose -f docker/docker-compose.yml restart

# Tail logs
docker compose -f docker/docker-compose.yml logs -f

# Shell into the app container (for debugging)
docker compose -f docker/docker-compose.yml exec bioclaw_app /bin/sh
```

With Make (Linux/Mac):
```bash
make setup    # first-time: env + key + certs
make build    # build image
make up       # start
make down     # stop
make logs     # tail logs
make shell    # debug shell
```

---

## Local Development (without Docker)

```bash
# Install dependencies
pip install -e ".[dev]"

# Run with hot-reload (reads .env from project root)
uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload

# The service runs on plain HTTP at http://localhost:8000
# (TLS is a Docker/nginx concern; uvicorn handles it without SSL in dev mode)
```

---

## Troubleshooting

**Service starts but returns 401 on every request**
- Check that your `Authorization` header is `Bearer <key>` (with the word "Bearer" and a space).
- Verify the key in your request matches `SERVICE_API_KEY` in `.env` exactly (no trailing whitespace).

**`GEMINI_API_KEY must be set in .env` error on startup**
- The settings validator requires both `GEMINI_API_KEY` and `SERVICE_API_KEY` to be non-empty.
- Make sure `.env` exists and is being picked up: run `docker compose config` to inspect resolved values.

**Skills return `OMIM_API_KEY is not configured`**
- Expected — the `omim_lookup` skill is explicitly gated on `OMIM_API_KEY`. Set the key in `.env` and restart.

**curl: SSL certificate problem: self-signed certificate**
- Add `-k` or `--insecure` to your curl command, or import the cert into your trust store (see above).

**nginx returns 502 Bad Gateway**
- The FastAPI app container is not yet healthy. Wait 20–30 seconds after `docker compose up`; nginx only starts proxying after the health check passes.
- Check app logs: `docker compose -f docker/docker-compose.yml logs bioclaw_app`

**429 Too Many Requests**
- You have exceeded the rate limit (10 req/s by default). Adjust `RATE_LIMIT_RPS` / `RATE_LIMIT_BURST` in `.env` and update `docker/nginx/nginx.conf` to match, then restart.

**Agent returns no answer after a long wait**
- The Gemini API may be rate-limited or the query hit the 8-turn cap.
- Try a more specific query or set `LOG_LEVEL=DEBUG` and inspect logs for `agent.max_turns_reached` events.
