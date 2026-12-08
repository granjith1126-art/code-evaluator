# AI Code Evaluator — System Architecture

## 1. Architectural Overview

AI Code Evaluator is a full-stack benchmarking and evaluation platform with two complementary evaluation modes:
- **Mode 1 — Coding Challenge Evaluation**: Execute and score Python solutions against predefined problem test suites, run advisory multi-model AI evaluations and pairwise comparisons, collect structured human rubric annotations, and export provenance-hashed datasets.
- **Mode 2 — Quick Code Evaluation**: Evaluate arbitrary standalone Python code snippets without a predefined problem or required expected output through a 3-layer AST static analysis, sandbox runtime execution, and AI fix generation + verification pipeline.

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
|  |   Deterministic    |  | Quick Evaluation   |  | Dataset Exporter  |  |
|  |  Grading & Quality |  | AST+Sandbox+AIFix  |  | (JSON/JSONL+SHA)  |  |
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

### 2.5 Quick Code Evaluation Pipeline (Mode 2)
Implemented across `backend/app/evaluators/static_analyzer.py`, `execution/runner.py`, `backend/app/evaluators/quick_scoring.py`, and `backend/app/api/v1/quick_evaluation.py`:
1. **Layer 1 — Deterministic Static Analyzer (`PythonStaticAnalyzer`)**: Parses AST scopes and control flow to classify findings as `confirmed_error`, `warning`, `potential_issue`, or `improvement_suggestion` with exact line numbers (syntax/indentation errors, undefined names with `difflib` suggestions, unused imports/variables, unreachable statements, mutable defaults, bare `except:`, literal zero division, `== None`, loop-variable `len()` misuse, unsafe calls, plus `ASTQualityAnalyzer` metrics).
2. **Layer 2 — Sandboxed Runtime Execution**: Runs untrusted code in `SandboxManager` (`quick_mode=True`) with optional `stdin_data`, `execution_args`, and optional `expected_output`, capturing `stdout`, `stderr`, `exit_code`, `execution_time_ms`, `memory_usage_kb`, timeout/OOM status, and exact `<solution>` exception line.
3. **Layer 3 — AI Analysis & Separate Fix Verification**: `GeminiAIProvider`, `OpenAIProvider`, and `MockAIProvider` produce structured `QuickAnalysisReport` JSON (normalized with deterministic fallbacks). Whenever a `corrected_code` candidate is generated (or edited and re-evaluated via `/re-evaluate-fix`), the backend executes it separately inside the sandbox rather than blindly trusting LLM output.
4. **Independent Quick Scoring (`QuickScoringEngine`) & History (`QuickEvaluation`)**: Computes an independent 100-point rubric (`40` Correctness & Reliability, `25` Code Quality & Readability, `20` Efficiency, `15` Security & Best Practices), capping correctness below `40` when no `expected_output` is supplied and omitting scores on `Infrastructure Error`. Results are persisted in the `quick_evaluations` table.
