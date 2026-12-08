# AI Code Evaluator

[![CI Tests](https://img.shields.io/badge/tests-34%20passed-emerald)](https://github.com/granjith1126-art/code-evaluator)
[![Python](https://img.shields.io/badge/python-3.12-blue)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.141-009688)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-19-61dafb)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-6.0-3178c6)](https://www.typescriptlang.org)
[![Docker](https://img.shields.io/badge/Docker-Sandboxed-2496ed)](https://www.docker.com)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

An AI evaluation engineering platform for evaluating code submissions, testing AI-generated programming solutions, comparing competing solutions, diagnosing software bugs, conducting human rubric reviews, and generating structured datasets with SHA-256 provenance for AI training and evaluation.

---

## 1. Verified Capabilities

- **Deterministic Evaluation Engine**: AST syntax validation, cyclomatic complexity/nesting/PEP 8 quality analysis, function-signature (`func(*args)`) and `stdio` (`stdin/stdout`) test runners, strict type-aware assertion matching (preventing `1 == True` false positives), and a 4-pillar scoring formula (Functional `60`, Edge Cases `20`, AST Code Quality `10`, Efficiency `10`).
- **Execution Sandbox & Fail-Closed Production Policy**:
  - **Docker Sandbox (Required for Production)**: Non-root `sandboxuser` (UID 10001), `--network none`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, `--pids-limit 64`, `--cpus 1.0`, memory/swap caps, and read-only payload mount.
  - **Subprocess Fallback (Development Only)**: When `APP_ENV=development` and Docker is unavailable, runs in an isolated working directory with host API keys and database URLs stripped from `env`, `PYTHONNOUSERSITE=1`, `psutil` RSS memory cap, process-tree timeout watchdog, 64 KB output truncation, and an isolated `--result-file` JSON channel. In `APP_ENV=production` with `SANDBOX_MODE=auto`, execution fails closed if Docker is unreachable.
- **Multi-Model AI Provider Abstraction**: Google GenAI (`gemini-3.8-flash`) and OpenAI (`gpt-4o`) adapters plus an offline deterministic `mock` test double. Includes bounded request timeouts, bounded retries, schema normalization, prompt injection hardening, and explicit fallback notices (never silently swapping providers without recording the actual provider used, and never allowing AI scores to override deterministic test results).
- **Quick Code Evaluation (Mode 2)**: Submit arbitrary standalone Python code snippets without selecting a predefined problem or providing expected output. Combines Layer 1 AST static analysis (`confirmed_error`, `warning`, `potential_issue`, `improvement_suggestion` with line numbers), Layer 2 sandbox execution (`stdin`, CLI `args`, optional `expected_output`), Layer 3 AI explanation + corrected code generation, separate sandbox verification of the suggested fix, side-by-side Monaco Diff Editor, independent 100-point rubric (`40` Correctness & Reliability / `25` Code Quality / `20` Efficiency / `15` Security & Best Practices), and persistent Quick Evaluation history.
- **Problem Library CRUD & Hidden Test Segregation**: Create, edit, search, filter, and delete coding problems while preserving and masking `is_hidden=True` test cases (`[HIDDEN TEST CASE]` / `[HIDDEN]`) across all public API responses.
- **Pairwise Comparison Studio**: Side-by-side Monaco editors, multi-criteria AI comparison, persistent saved comparison history, and human override tracking with mandatory technical justification.
- **Human Annotation & Review Studio**: Configurable rubrics, 5-axis scoring sliders (`0-100` validated), live weighted score and human-AI disagreement calculation, failure category labels, ambiguity flags, and immutable revision history audit trails.
- **Dataset Snapshots & Provenance Export**: Filtered dataset generation, schema previews, Unicode-safe JSON and JSONL exports, and SHA-256 provenance verification.
- **Glassmorphism UI**: Dark, Light, and System preference themes with pre-hydration flash prevention, Monaco theme sync (`vs-dark`/`vs`), accessible `prefers-reduced-motion` support and user motion toggle, toast notifications, and live database telemetry.

---

## 2. Technology Stack

- **Frontend**: React 19, TypeScript, Vite 8, Tailwind CSS v4, Monaco Editor (`@monaco-editor/react`), Recharts, Lucide React, React Router v7.
- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic v2, `google-genai`, `openai`, `psutil`, PyJWT, Pytest + HTTPX.
- **Containers**: Docker (`execution/Dockerfile`, `backend/Dockerfile`, `frontend/Dockerfile` + `frontend/nginx.conf`, `docker-compose.yml`).

---

## 3. Directory Structure

```text
code-evaluator/
├── backend/
│   ├── app/
│   │   ├── api/v1/         # health, ready, config, auth, problems, submissions, evaluations, quick_evaluation, reviews, datasets, analytics
│   │   ├── core/           # settings, database, PBKDF2/JWT security, sliding-window rate limiter
│   │   ├── evaluators/     # deterministic evaluator, AST quality & static analyzers, scoring engines (Mode 1 & Mode 2)
│   │   ├── exporters/      # JSON & JSONL dataset exporter with SHA-256 provenance
│   │   ├── models/         # SQLAlchemy 2.0 ORM models (including QuickEvaluation)
│   │   ├── providers/      # Gemini, OpenAI, Mock providers & fallback-recording factory
│   │   ├── sandbox/        # Docker container runner & Subprocess development fallback
│   │   ├── schemas/        # Pydantic v2 request/response validation schemas
│   │   └── main.py         # FastAPI app entrypoint
│   ├── tests/              # 34 pytest unit, integration, provider, quick-eval, dataset & sandbox security tests
│   ├── requirements.txt    # Python dependencies
│   ├── Dockerfile          # Backend production image
│   └── seed_data.py        # Seed script (5 coding problems, 22 test cases, rubric, default users)
├── execution/
│   ├── Dockerfile          # Minimal, non-root sandbox image
│   └── runner.py           # Isolated Python test execution harness
├── frontend/
│   ├── src/
│   │   ├── components/     # Navbar, GlassPanel/Card, MetricCard, StatusBadge, ThemeSwitcher, AnimationToggle, Toast
│   │   ├── context/        # ThemeContext (Dark/Light/System + Full/Reduced Motion + Monaco theme sync)
│   │   ├── lib/api.ts      # Typed REST API client
│   │   ├── pages/          # Dashboard, Problems, QuickEvaluation, Workspace, Submission Detail, Compare, Reviews, Datasets, Status
│   │   └── types/          # TypeScript interfaces
│   ├── nginx.conf          # Production Nginx config (SPA fallback + /api reverse proxy)
│   ├── Dockerfile          # Multi-stage Vite build + Nginx image
│   └── vite.config.ts      # Vite dev server (port 5174) proxying /api -> http://localhost:8001
├── docs/
│   ├── ARCHITECTURE.md
│   └── SECURITY.md
├── docker-compose.yml
├── .env.example
└── BUILD_STATUS.md
```

---

## 4. Local Development Quick Start (Windows PowerShell)

### Prerequisites
- Python 3.11+
- Node.js 20+ and npm
- *(Recommended for container isolation)* Docker Desktop

### Step 1: Clone & Configure Environment
```powershell
git clone https://github.com/granjith1126-art/code-evaluator.git
cd code-evaluator
Copy-Item .env.example .env
```
Edit `.env` to add your API keys (or leave empty to run with the deterministic `mock` provider):
```env
PORT=8001
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.8-flash
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-4o
DEFAULT_AI_PROVIDER=gemini
```

### Step 2: Install Dependencies & Seed Database
```powershell
python -m pip install -r backend/requirements.txt
python backend/seed_data.py
```

### Step 3: Run Automated Verification
```powershell
# Backend tests (34 unit, integration, quick-eval, provider, dataset & sandbox tests)
python -m pytest backend/tests -v

# Frontend lint & production build
cd frontend
npm.cmd install
npm.cmd run lint
npm.cmd run build
cd ..
```

### Step 4: Start Backend and Frontend Servers
Terminal 1 (FastAPI Backend on port `8001`):
```powershell
uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8001
```
Terminal 2 (Vite Frontend on port `5174`, proxying `/api` to `8001`):
```powershell
cd frontend
npm.cmd run dev
```
Open [http://localhost:5174](http://localhost:5174). FastAPI Swagger docs are at [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs).

---

## 5. Production Deployment & Docker Compose

1. Set strong production environment variables before deploying:
   - `APP_ENV=production`
   - `DEBUG=False`
   - `SECRET_KEY=<32+-byte random hex>`
   - `REQUIRE_AUTH_FOR_MUTATIONS=True` (recommended when exposed beyond localhost)
   - `CORS_ORIGINS=https://your-domain.example`
   - `DATABASE_URL=postgresql+psycopg://user:password@host:5432/code_evaluator`
   - `SANDBOX_MODE=docker` (build the sandbox image first: `docker build -t code-evaluator-sandbox:latest ./execution`)
2. Launch via Docker Compose (includes Postgres 16, Backend, Nginx Frontend with `/api` proxy, and sandbox image build):
```powershell
docker compose up --build -d
```
- **Frontend SPA + API Proxy**: `http://localhost:3000`
- **Backend Direct / Readiness**: `http://localhost:8000/api/v1/ready`

### Production Run Command (Without Compose)
```powershell
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8001 --workers 2
```
Serve `frontend/dist/` via Nginx using `frontend/nginx.conf` (adjusting `proxy_pass` to your backend address).

---

## 6. Known Limitations

- **Subprocess Fallback Scope**: On hosts without Docker (such as local Windows development without Docker Desktop running), submissions execute in `subprocess` mode. Subprocess mode strips environment secrets and enforces timeout, RSS memory, and output bounds, **but does not provide OS-level filesystem or network syscall isolation**. Never expose `SANDBOX_MODE=subprocess` to untrusted public traffic.
- **Language Support**: Both Coding Challenge Evaluation (Mode 1) and Quick Code Evaluation (Mode 2) currently support **Python** (`language: "python"` / `/api/v1/quick-evaluation/languages`); unsupported language identifiers are rejected cleanly by schema validation.
- **Rate Limiter Storage**: `RateLimiterMiddleware` uses per-process in-memory sliding windows; multi-worker production deployments should back rate limiting with Redis or an API gateway.
- **No Built-In Login Screen**: JWT authentication (`/api/v1/auth/*`) and `REQUIRE_AUTH_FOR_MUTATIONS` enforcement are implemented and tested on the backend; the React UI currently operates in single-workspace portfolio mode without a login modal.

---

## 7. License

Distributed under the MIT License.
