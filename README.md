# Agent Harness Replay

**AI that fixes software bugs—and proves the fix works before touching your code.**

[![CI](https://img.shields.io/badge/CI-Ruff_%2B_Pytest_%2B_Vite-10B981?style=flat-square)](#verified-proof--test-results)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![React + GSAP](https://img.shields.io/badge/Frontend-React_%2B_GSAP-61DAFB?style=flat-square&logo=react&logoColor=black)](frontend/)
[![MCP Ready](https://img.shields.io/badge/Protocol-MCP_v2-09090B?style=flat-square)](src/harness_replay/mcp_server.py)

---

## 1. What Problem Does This Solve?

Today, when teams ask an AI coding assistant to fix a bug, three things go wrong:
1. **Blind Guessing ("AI Slop")**: Standard AI tools edit code without actually compiling or running tests—often breaking something else.
2. **Wasted Money on Repeat Errors**: When the same bug happens 20 times, teams pay an AI to diagnose the exact same failure from scratch every time.
3. **No Audit Trail**: Non-technical managers and engineers have no proof of *why* a fix is safe or whether the AI's explanation matches reality.

---

## 2. How This Project Solves It (In Plain English)

Instead of trusting an AI blindly, **Agent Harness Replay** puts a 4-step safety net around every code change:

1. **Remember Past Bugs (Zero AI Cost)**  
   Before calling any AI model, the system strips file paths and line numbers from the error message to create a unique **error fingerprint**. If it has seen that exact bug before, it surfaces the previous fix immediately.
2. **Make a Minimal Surgical Edit**  
   An AI agent inspects only the relevant lines and makes the smallest possible change—never rewriting entire files.
3. **Prove It With Real Tests (or Safely Undo)**  
   The system automatically runs real software tests (`pytest` for Python or `g++` for C++). If the fix fails within 3 attempts, it **atomically rolls back** every file to its original state so no broken code is left behind.
4. **Independent Trust Score & Replay**  
   An AI Judge checks whether the repair summary matches the actual test output (`0–100%` Trust Score) and logs the full trace for auditing and one-click replay.

```text
[Bug Report / UI / IDE]
         |
         v
[1. Error Fingerprint Memory]  <-- 0 AI cost (SQLite)
         |
         v
[2. AI Surgical Edit]          <-- Bounded LangGraph loop (Groq / Gemini + Tavily)
         |
         v
[3. Real Test Harness]         <-- Runs pytest / g++
    |             |
  PASS           FAIL (after 3 tries)
    |             |
    v             v
[4. Trust Judge] [Atomic Rollback]  <-- Restores original files
    |
    v
[Langfuse Audit Trail + Replay Vault]
```

---

## 3. Tech Stack Used

| Layer | Technology | Why It Was Chosen |
| :--- | :--- | :--- |
| **Orchestration** | **LangGraph** (`StateGraph`) | Enforces a bounded, retry-safe repair loop instead of an uncontrolled `while` loop |
| **AI Models** | **Groq** (`openai/gpt-oss-120b`) + **Gemini** (`gemini-3-flash-preview`) | Fast tool-calling repair with automatic provider fallback |
| **Observability** | **Langfuse** | Tracks every step, latency, and Trust Score in a live audit trail |
| **Agent Integration** | **FastMCP (`mcp` v2 `MCPServer`)** | Lets IDE agents (Cursor, Claude Desktop, Antigravity) call the harness directly |
| **Backend API** | **FastAPI + Uvicorn + SQLite** | Exposes REST endpoints with CORS and optional `X-API-Key` protection |
| **Frontend UI** | **React 19 + Vite + GSAP + Prism** | Plain-English interactive demo, animated safety pipeline, syntax-highlighted diff, Light/Dark mode, and a **Developer Mode** toggle |
| **Deployment** | **Docker, Docker Compose, Nginx, Render, GitHub Actions** | One-command containerized stack and automated CI |

---

## 4. Verified Proof & Test Results

Every claim below was measured directly on this codebase:

### A. Automated Code Quality & Unit/API Tests
- **Linter**: `uv run ruff check .` → **All checks passed**
- **Test Suite**: `uv run pytest -v` → **9 passed** (covers error-fingerprint normalization, k-gram similarity, SQLite clustering/matching, atomic workspace rollback, MCP tools, and FastAPI endpoints + API key guard)
- **Production Frontend Build**: `npm run build` → **2,269 modules transformed, built in 4.33s**

### B. Live End-to-End Browser UX Test (Playwright + Chromium)
Tested live against the running FastAPI backend (`:8000`) and Vite frontend (`:5173`):
- **Responsive Layout**: `0` horizontal overflow on Desktop (`1440×900`) and Mobile (`390×844`)
- **Theme & Accessibility**: Light/Dark mode toggle (`data-theme="light"` / `"dark"`) and Developer Mode toggle verified
- **Live Scan → Auto-Fix → Replay Flow**:
  1. **Scan for Bugs (Free)**: Detected the failing test in [`sample_workspace/buggy_math.py`](sample_workspace/buggy_math.py) with `0%` Trust
  2. **Auto-Fix & Prove It Works**: Repaired the off-by-one bug, passed `pytest`, flipped the live code preview to `PASS`, and scored **`100%` Trust**
  3. **Replay Vault**: One-click **Re-verify** confirmed `passed=true`
- **Stability**: `0` browser console errors, `0` uncaught page errors, `0` HTTP `>= 400` errors

### C. Live Model Benchmark (Same Bug-Repair + Judge Task)
| Provider | Model | Passed `pytest` | Total Time | Judge Score | Outcome |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Groq** | **`openai/gpt-oss-120b`** | **Yes (3/3 runs)** | **7.09s – 17.59s** | **1.0** | **Selected Default** |
| **Gemini** | `gemini-3-flash-preview` | Yes (Run 1) / `429` (Run 3) | 21.69s | 1.0 | Fallback Option |
| **Groq** | `qwen/qwen3.8-27b` | Yes | 15.25s | 0.0 | Failed Judge |
| **Gemini** | `gemini-3.5-flash` | No | 63.69s | 0.0 | Exhausted Loop |

---

## 5. Quickstart

### Run Locally (Backend + Frontend)
```powershell
# 1. Configure environment keys
cp .env.example .env

# 2. Start the FastAPI backend (http://127.0.0.1:8000)
uv sync --dev
uv run harness-api

# 3. Start the React + GSAP dashboard (http://127.0.0.1:5173)
cd frontend
npm install
npm run dev
```

### Run With Docker Compose
```bash
docker compose up --build
```

### Run via CLI or MCP Server
```bash
uv run harness-cli verify sample_workspace --cmd "pytest -q"
uv run harness-cli fix sample_workspace "sum_inclusive has an off-by-one bug" --cmd "pytest -q"
uv run harness-mcp
```
