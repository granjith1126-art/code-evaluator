# AI Code Evaluator — System Architecture

## 1. Architectural Overview

AI Code Evaluator is a full-stack benchmarking and evaluation platform designed to execute and score Python code submissions deterministically, run advisory multi-model AI code evaluations and pairwise comparisons, collect structured human rubric annotations, and export provenance-hashed datasets.

```text
+-------------------------------------------------------------------------+
|                              Frontend UI                                |
|     React 19 + TypeScript + Vite 8 + Tailwind CSS v4 + Monaco Editor    |
|  (Glassmorphism Design System, Dark/Light/System Theme, Reduced Motion) |
+-------------------------------------------------------------------------+
                                    |
                   REST API (/api/v1 via Vite Proxy / Nginx)
                                    v
+-------------------------------------------------------------------------+
|                            FastAPI Backend                              |
|        RateLimiterMiddleware + Security Headers + CORS Policy           |
|                                                                         |
|  +--------------------+  +--------------------+  +-------------------+  |
|  | Problems & Testing |  |  AI Provider Layer |  |   Review Studio   |  |
|  |  & Auth Endpoints  |  | (Gemini / OpenAI)  |  |    & Rubrics      |  |
|  +--------------------+  +--------------------+  +-------------------+  |
|            |                        |                      |            |
|            v                        v                      v            |
|  +--------------------+  +--------------------+  +-------------------+  |
|  |   Deterministic    |  |  Pairwise Solution |  | Dataset Exporter  |  |
|  |  Grading & Quality |  | Comparison Engine  |  | (JSON/JSONL+SHA)  |  |
|  +--------------------+  +--------------------+  +-------------------+  |
+-------------------------------------------------------------------------+
       |                                                    |
       v                                                    v
+-----------------------------+              +----------------------------+
|   Execution Sandbox Layer   |              |     Persistence Layer      |
|                             |              |                            |
| [Docker Hardened Container] |              |  PostgreSQL / SQLite       |
|   - Network: NONE           |              |  SQLAlchemy 2.0 ORM        |
|   - Read-Only Root FS       |              +----------------------------+
|   - UID 10001 / cap-drop    |
|   - Memory/CPU/PID Limits   |
|                             |
| [Subprocess Fallback - Dev] |
|   - Scrubbed Env + Temp Dir |
|   - psutil RSS & Timeout    |
|   - Isolated --result-file  |
+-----------------------------+
```

---

## 2. Core Modules

### 2.1 Deterministic Evaluation Engine
- **AST Quality Analyzer** (`backend/app/evaluators/quality.py`): Validates Python syntax via `ast.parse` and computes cyclomatic complexity, nesting depth, docstrings, and PEP 8 naming adherence.
- **Execution Harness** (`execution/runner.py`): Supports function-based evaluation (`func(*args)`) and `stdio` evaluation (`stdin/stdout`), strict boolean-vs-integer output comparisons, bounded `stdout`/`stderr` capture (64 KB cap), and an isolated `--result-file` channel immune to raw file-descriptor writes.
- **4-Pillar Scoring Formula** (`backend/app/evaluators/scoring.py`):
  - Functional Correctness: `60` points max
  - Edge Cases (Hidden Suite): `20` points max
  - Code Quality (AST): `10` points max
  - Efficiency (Time Limit Margin): `10` points max

### 2.2 Sandbox Selection & Fail-Closed Production Behavior
- Managed in `backend/app/sandbox/runner.py` (`SandboxManager`):
  - `APP_ENV=production` or `SANDBOX_MODE=docker` / `fail_closed`: Selects `DockerSandbox` strictly; if Docker is unreachable, returns `DockerUnavailable` (`Infrastructure Error`) instead of silently falling back.
  - `APP_ENV=development` with `SANDBOX_MODE=auto`: Uses `DockerSandbox` when Docker daemon is running, otherwise falls back to `SubprocessSandbox` and exposes `isolation_level: "limited_subprocess"` plus an explicit warning banner via `/api/v1/config/status`.

### 2.3 AI Provider Abstraction
- `backend/app/providers/factory.py` resolves `gemini`, `openai`, or `mock` transparently via `resolve_provider()`, returning fallback metadata whenever a requested provider is unconfigured or unavailable.
- `GeminiAIProvider` (`google-genai` SDK) and `OpenAIProvider` (`openai` SDK) enforce bounded HTTP timeouts (`AI_TIMEOUT_SECONDS`), bounded retries (`MAX_AI_RETRIES`), and output schema normalization (`normalize_evaluation_report`, `normalize_comparison_report`) so malformed LLM outputs never crash persistence or mutate deterministic scores.

### 2.4 Annotation, Pairwise Comparison & Dataset Provenance
- **Reviews**: `HumanReview` + `ReviewHistory` store 5-axis scores (`0-100`), failure labels, ambiguity flags, and immutable before/after audit diffs on edits.
- **Comparisons**: `SolutionComparison` stores pairwise AI criteria comparisons and human override selections + rationales.
- **Datasets**: `DatasetExporter` generates UTF-8 JSON and JSONL records with deterministic SHA-256 `provenance_hash` verification over each record payload.
