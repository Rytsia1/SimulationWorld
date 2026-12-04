# AGENTS.md

Instructions and guardrails for AI coding agents working in `SimulationWorld`.

## Git & GitHub Policy (STRICT)

1. **DO NOT commit or push code to GitHub.**
   - Never run `git commit`, `git push`, `git tag`, `gh pr`, or any command that creates commits or pushes to a remote repository.
   - Leave all changes unstaged in the working tree so the repository owner can review, stage, and commit manually.

2. **NEVER include `.env`, dependencies, skills, or sensitive information in commits or git operations.**
   - **Environment & Secrets:** `.env`, `.env.*`, API keys, tokens, passwords, private keys (`*.pem`, `*.key`), and credential files (`credentials.json`, `service-account*.json`, `.npmrc`, `.pypirc`).
   - **Dependencies & Build Outputs:** `node_modules/`, `.venv/`, `venv/`, `__pycache__/`, `*.pyc`, `*.egg-info/`, `dist/`, `web/dist/`, `*.tsbuildinfo`.
   - **Agent Skills & Local AI Configs:** `.agents/`, `.agent/`, `.gemini/`, `.claude/`, `.cursor/`, `.codex/`, `.windsurf/`, `skills/`, `.mcp.json`.
   - Always verify `.gitignore` rules are respected and never use `git add -f` (force-add) on ignored paths.
   - Never hardcode secrets, tokens, or personal credentials in source files, tests, scripts, or documentation.

## Project Overview

**SimWorld** is a headless, deterministic, tick-based autonomous fantasy history simulator written in pure Python (`>=3.11`) with an interactive React + TypeScript web visualizer in `web/`.

- `src/simworld/` — Core Python simulation package (zero required third-party runtime dependencies).
- `scripts/` — Helper scripts (e.g., `visualize.py` for static HTML+SVG reports).
- `tests/` — Unit and simulation tests (`unittest`).
- `web/` — React + TypeScript + Vite + HTML5 Canvas visualizer.
- `output/` — Generated simulation artifacts (`.db`, `_events.jsonl`, `_web.json`, `_report.html`).

## Development & Verification Commands

Run Python commands from the repository root with `PYTHONPATH=src`:

```powershell
$env:PYTHONPATH = "src"

# Run unit tests
python -m unittest discover -s tests -v

# Run a simulation
python -m simworld run --seed 42 --years 10000 --out output/sim_seed42_10000y.db --web-json
```

For the web visualizer:

```powershell
cd web
npm install
npm run dev
```

## Coding Guidelines

- Keep `src/simworld/` pure Python (`>=3.11`) without adding required third-party dependencies to `pyproject.toml`.
- Preserve deterministic behavior in simulation and world generation (seeded RNGs).
- Run `python -m unittest discover -s tests -v` after modifying Python code, and verify `web/` builds cleanly when modifying frontend code.
