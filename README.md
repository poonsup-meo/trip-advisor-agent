# trip-advisor-agent

![TripAdvisorAgent cover image](artifacts/TripAdvisorAgentCoverImage.png)

Travel planning assistant with a FastAPI backend and React frontend. The backend provides a prototype flow for questionnaire intake, plan proposals, plan selection, and itinerary retrieval.

[Watch the project demo on YouTube](https://youtu.be/cRivUIaXzJQ)

## Workflow Summary

The backend uses an ADK CLI-first workflow. Deterministic mode stays available for debugging and fallback behavior.

```mermaid
flowchart TD
	A[User submits Trip Questionnaire] --> B[Intake Agent normalizes input]
    B --> S[Security checkpoint: redact PII + detect injection]
    S -. passed .-> C["MCP context enrichment [optional]"]
    S -. failed .-> R[Terminate with security warning]
    C --> D[ADK CLI planning path]
	D --> E[Destination Agent proposes travel styles]
	E --> F[Planner Agent builds 3 plan options]
	F --> G[User select plan]
    G --> I[Itinerary Agent builds trip-day itinerary]
    I --> J[API returns selected plan + itinerary]
	D -. debug only .-> K[Deterministic fallback path]
```

Workflow notes:
- Default mode: `adk_cli`
- Debug mode: `deterministic`
- MCP context is optional and enriches planning when enabled
- Security checkpoint blocks prompt-injection attempts before model execution

## Project Structure

```
trip-advisor-agent/
├── app/                      # FastAPI backend code
│   ├── main.py               # API routes and in-memory prototype logic
│   ├── schemas.py            # Pydantic request/response models
│   └── config.py             # Environment-driven settings template
├── mcp_server/               # Local MCP server (travel context tool)
│   └── main.py               # JSON-RPC tools/call endpoint for travel context
├── frontend/                 # React + Vite frontend
├── docs/                     # Design, requirements, implementation, progress
├── .agents/skills/           # Reusable agent skills (ADK + local skills)
├── Makefile                  # Dev and evaluation commands
└── pyproject.toml            # Python dependencies and tooling config
```

## Requirements

Before you begin, ensure you have:
- **uv**: Python package manager - [Install](https://docs.astral.sh/uv/getting-started/installation/)
- **Node.js + npm**: For frontend development
- **agents-cli** (optional for ADK/eval workflows): Install with `uv tool install google-agents-cli`

## Quick Start

1. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`.

    ```bash
    cp .env.example .env
    ```
    Set your Gemini API key in `.env`:
    ```bash
    GEMINI_API_KEY=your_key_here
    ```

2. [Optional] Run local MCP context server for this project:

    ```bash
    make run-mcp
    ```

4. Start the app stack. Run the backend and frontend in separate terminals:

    ```bash
    make run-all
    # or
    make run-backend
    make run-frontend
    ```
    You do not need to build the frontend before running locally. `make run-frontend` uses Vite dev mode.
    Use `make build-frontend` only when you want a production build artifact.
    By default, planning runs in `adk_cli` mode. Use `WORKFLOW_MODE=deterministic` only for simpler debugging.

5. Open the frontend in your browser and walk through the questionnaire.
6. Select a plan to generate the final itinerary.
7. [Optional] Run evaluation scenarios with:

    ```bash
    make eval-run
    ```

## Commands

| Command | Description |
| --- | --- |
| `make install` | Install backend and frontend dependencies |
| `uv sync` | Install Python dependencies from `pyproject.toml` |
| `make build-frontend` | Build frontend for production (not required for local dev run) |
| `uv run uvicorn app.main:app --reload` | Run backend API locally |
| `make run-backend` | Install backend deps and launch backend |
| `make run-frontend` | Install frontend deps and launch Vite dev server |
| `make run-mcp` | Run local MCP server on port 8080 |
| `make run-all` | Start backend, frontend, and MCP server together |
| `make eval-generate` | Generate evaluation traces via `agents-cli` |
| `make eval-grade` | Grade generated traces |
| `make eval-run` | Run evaluation generate + grade |
