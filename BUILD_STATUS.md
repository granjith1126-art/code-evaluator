# AI Code Evaluator — Build & Execution Status

**Last Updated:** 2026-12-08
**Repository:** https://github.com/granjith1126-art/code-evaluator.git
**Branch:** `main`

---

## 1. Executive Summary & Verification Matrix

| Component | Status | Details |
| :--- | :--- | :--- |
| **Workspace & Git Sync** | **Verified** | Maintained on branch `main` synced with `https://github.com/granjith1126-art/code-evaluator.git`. |
| **Credential Security** | **Verified** | API keys loaded strictly from `.env` environment variables (never committed or exposed). `PBKDF2-HMAC-SHA256` per-user salted password hashing and `settings.SECRET_KEY` JWT signing. |
| **Gemini Integration** | **Configured + Fallback Tested** | Official `google-genai` (`2.31.0`) targeting `gemini-3.8-flash`; bounded timeouts, retries, and schema normalization. Live smoke check hit transient upstream `503`/`504` (`ServerError`), triggering sanitized error handling and deterministic fallback without secret leakage. |
| **OpenAI Integration** | **Configured** | `gpt-4o` adapter with fast 429 quota-exhaustion detection and transparent recorded fallback notice when billing quota is exhausted. |
| **Mock Provider** | **Verified** | Deterministic offline test double verified across Mode 1 and Mode 2 (AST/difflib repair + grounded diagnostics). |
| **Quick Code Evaluation (Mode 2)** | **Verified** | Arbitrary standalone Python evaluation without predefined problem/expected output: Layer 1 AST static analyzer (`confirmed_error`/`warning`/`potential_issue`/`improvement_suggestion`), Layer 2 sandbox runtime (`stdin`, `args`, `expected_output`), Layer 3 AI fix + separate sandbox verification, independent `40/25/20/15` scoring, diff viewer, re-evaluate fix, and history lifecycle. |
| **Problem Management** | **Verified** | Create, edit (`PUT`), retrieve, list, and delete problems; hidden test cases masked on public endpoints and preserved during partial updates. |
| **Execution Sandbox** | **Verified** | Docker container config (`execution/Dockerfile`) hardened + `SubprocessSandbox` fallback with env scrubbing, `PYTHONNOUSERSITE=1`, isolated `--result-file` channel, `psutil` RSS cap, and 64 KB output truncation. Production `APP_ENV=production` fails closed if Docker is unavailable. |
| **Deterministic Engine** | **Verified** | AST quality analysis, function & `stdio` test execution, strict bool/int comparison, and 4-pillar scoring (`60 / 20 / 10 / 10`). |
| **Comparison & Review Studios** | **Verified** | Pairwise comparison listing + human override audit; rubric scoring (`0-100` validated on create & update), human-AI delta tracking, and revision history timeline. |
| **Dataset Management** | **Verified** | Filtered snapshots, Unicode-safe JSON/JSONL exports, empty dataset handling, and verified SHA-256 provenance hashing. |
| **Glassmorphism Frontend** | **Verified** | React 19 + TypeScript + Vite 8 + Tailwind v4. Dark/Light/System themes with flash prevention, Monaco Editor & DiffEditor theme sync, Quick Evaluation workspace, accessible reduced-motion toggle, toast notifications. `oxlint`: 0 warnings, 0 errors; `npm.cmd run build`: 0 errors. |
| **Backend Automated Tests** | **Verified** | 34/34 pytest tests passing across Mode 1 APIs, Quick Code Evaluation (Mode 2), auth security, provider fallback, dataset provenance, scoring, and sandbox isolation. |

---

## 2. Automated Test & Build Results

- **Backend (`python -m pytest backend/tests -v`)**: **34 passed in 18.67s**
  - `test_api_endpoints.py` (9 tests): Health/readiness, config status & secret masking, auth registration role-lock & JWT enforcement, problem CRUD + hidden test segregation, submission lifecycle & AI re-evaluation non-override, pairwise comparison + override + listing, human review validation & revision history, dashboard analytics.
  - `test_providers_and_datasets.py` (3 tests): Malformed LLM output normalization, OpenAI quota-exhaustion fallback recording without secret leaks, empty/Unicode dataset export & SHA-256 provenance verification.
  - `test_quick_evaluation.py` (8 tests): Supported languages, syntax/indentation detection, runtime error + exact line mapping, valid programs & optional expected-output gating, infinite loop/output truncation/env secret isolation, malformed AI output + unavailable provider fallback, infra-error non-fabrication, and full end-to-end acceptance buggy program + verified fix + history lifecycle.
  - `test_sandbox_security.py` (9 tests): Infinite loop timeout, runtime ZeroDivisionError, 64 KB output truncation, raw fd-1 write immunity (`--result-file`), `stdio` test execution, strict bool-vs-int comparison, memory limit protection, host env secret scrubbing + temp cleanup, production fail-closed Docker enforcement.
  - `test_scoring_and_eval.py` (5 tests): 4-pillar all-passed scoring, partial-failure scoring, clean AST quality, high-complexity AST detection, syntax error handling.
- **Frontend Lint (`npm.cmd run lint`)**: **0 warnings, 0 errors** (`oxlint` across 26 files).
- **Frontend Production Build (`npm.cmd run build`)**: **`tsc -b && vite build` succeeded with 0 errors**.
