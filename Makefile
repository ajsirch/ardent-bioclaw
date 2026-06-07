# ─── ardent-bioclaw ────────────────────────────────────────────────────────────
# One-command setup and lifecycle targets.
#
# Quickstart:
#   make setup     — copy .env.example, generate API key, generate TLS certs
#   make build     — build Docker image
#   make up        — start service (HTTPS on port 8443)
#   make logs      — tail service logs
#   make down      — stop and remove containers

COMPOSE = docker compose -f docker/docker-compose.yml
PYTHON  = python

.PHONY: setup env key certs build up down restart logs shell test lint help

## ── First-time setup ──────────────────────────────────────────────────────────

setup: env key certs
	@echo ""
	@echo "Setup complete. Next steps:"
	@echo "  1. Edit .env — add your GEMINI_API_KEY and (optionally) NCBI_API_KEY and OMIM_API_KEY"
	@echo "  2. Run: make build && make up"
	@echo "  3. Test: curl -k https://localhost:8443/health"

env:
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "Created .env from .env.example"; \
	else \
		echo ".env already exists — skipping"; \
	fi

key:
	$(PYTHON) scripts/gen_api_key.py

certs:
	@if [ ! -f certs/server.crt ]; then \
		bash scripts/gen_certs.sh; \
	else \
		echo "certs/server.crt already exists — skipping (run 'make certs-force' to regenerate)"; \
	fi

certs-force:
	bash scripts/gen_certs.sh

## ── Docker lifecycle ──────────────────────────────────────────────────────────

build:
	$(COMPOSE) build

up:
	$(COMPOSE) up -d
	@echo "Service started. HTTPS endpoint: https://localhost:8443"
	@echo "Health check:  curl -k https://localhost:8443/health"

down:
	$(COMPOSE) down

restart:
	$(COMPOSE) restart

logs:
	$(COMPOSE) logs -f

shell:
	$(COMPOSE) exec bioclaw_app /bin/sh

## ── Development ───────────────────────────────────────────────────────────────

install:
	pip install -e ".[dev]"

run-local:
	uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload

test:
	pytest tests/ -v

lint:
	ruff check src/
	ruff format --check src/

format:
	ruff format src/

## ── Help ──────────────────────────────────────────────────────────────────────

help:
	@echo "ardent-bioclaw targets:"
	@echo "  setup        First-time setup (env + api key + certs)"
	@echo "  build        Build Docker image"
	@echo "  up           Start service"
	@echo "  down         Stop service"
	@echo "  restart      Restart containers"
	@echo "  logs         Tail logs"
	@echo "  shell        Shell into app container"
	@echo "  run-local    Run without Docker (dev mode)"
	@echo "  test         Run tests"
	@echo "  lint         Check code style"
