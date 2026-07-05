.PHONY: help install install-backend install-frontend build-frontend run-backend run-frontend run-mcp run-all health eval-generate eval-grade eval-run

BACKEND_HOST ?= 127.0.0.1
BACKEND_PORT ?= 8000
FRONTEND_DIR ?= frontend
MCP_HOST ?= 127.0.0.1
MCP_PORT ?= 8080
MCP_URL ?= http://$(MCP_HOST):$(MCP_PORT)/mcp

help:
	@echo "Available targets:"
	@echo "  install           Install backend and frontend dependencies"
	@echo "  install-backend   Sync Python dependencies with uv"
	@echo "  install-frontend  Install frontend dependencies"
	@echo "  build-frontend    Build frontend for production (optional for local dev)"
	@echo "  run-backend       Start FastAPI backend on http://$(BACKEND_HOST):$(BACKEND_PORT)"
	@echo "  run-frontend      Start Vite dev server in ./$(FRONTEND_DIR)"
	@echo "  run-mcp           Start local MCP server on $(MCP_URL)"
	@echo "  health            Check backend health"
	@echo "  eval-generate     Generate evaluation traces"
	@echo "  eval-grade        Grade generated traces"
	@echo "  eval-run          Run generate + grade"

install-backend:
	@echo "Syncing project dependencies with uv..."
	uv sync

install-frontend:
	@echo "Installing frontend dependencies..."
	cd $(FRONTEND_DIR) && npm install

build-frontend: install-frontend
	@echo "Building frontend for production..."
	cd $(FRONTEND_DIR) && npm run build

install: install-backend install-frontend
	@echo "Project dependencies are installed"
	
run-backend: install-backend
	@echo "Starting FastAPI backend on http://$(BACKEND_HOST):$(BACKEND_PORT)"
	@if curl -fsS http://$(BACKEND_HOST):$(BACKEND_PORT)/health >/dev/null 2>&1; then \
		echo "Backend already running on http://$(BACKEND_HOST):$(BACKEND_PORT)"; \
	else \
		uv run uvicorn app.main:app --reload --host $(BACKEND_HOST) --port $(BACKEND_PORT); \
	fi

run-frontend: install-frontend
	@echo "Starting frontend (Vite)"
	cd $(FRONTEND_DIR) && npm run dev

run-mcp:
	@echo "Starting local MCP server on $(MCP_URL)"
	@if curl -fsS http://$(MCP_HOST):$(MCP_PORT)/health >/dev/null 2>&1; then \
		echo "MCP server already running on $(MCP_URL)"; \
	else \
		uv run uvicorn mcp_server.main:app --reload --host $(MCP_HOST) --port $(MCP_PORT); \
	fi

run-all:
	@echo "Starting backend, frontend, and MCP server"
	@make run-mcp &
	@sleep 1
	@make run-backend &
	@sleep 1
	@make run-frontend &
	@wait

health:
	@curl -sS http://$(BACKEND_HOST):$(BACKEND_PORT)/health | uv run python -m json.tool

# Evaluation targets

eval-generate:
	agents-cli eval generate --dataset tests/eval/datasets/basic-dataset.json --output artifacts/traces/generated_traces.json

eval-grade:
	agents-cli eval grade --traces artifacts/traces/generated_traces.json --output artifacts/grade_results

eval-run: eval-generate eval-grade
	@echo "Evaluation complete. Results in artifacts/grade_results"
