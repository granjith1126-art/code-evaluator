# Security Architecture & Policies — AI Code Evaluator

## 1. Threat Model & Boundaries

The AI Code Evaluator processes untrusted user-submitted Python code. Threats considered include:
1. Privilege escalation or host tampering.
2. CPU, RAM, PID, or output exhaustion (infinite loops, memory bombs, fork bombs, stdout flooding).
3. Leakage of host environment secrets (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `SECRET_KEY`, `DATABASE_URL`).
4. Unauthorized network access from executed submissions.
5. Exposure of hidden evaluation test cases.
6. Prompt injection against LLM evaluation/comparison prompts.
7. Authentication bypass, privilege escalation during signup, or brute-force endpoint abuse.

---

## 2. Implemented Controls

### 2.1 Execution Sandbox Controls
| Vector | Docker Sandbox (`DockerSandbox`) | Subprocess Fallback (`SubprocessSandbox`, Dev Only) |
| :--- | :--- | :--- |
| **Network** | `--network none` | Not isolated at kernel level |
| **Filesystem** | `--read-only` root, `:ro` payload mount, scoped `tmpfs` (`noexec,nosuid`) | Scoped temp directory (`eval_subp_*`) cleaned in `finally`; host FS not kernel-jailed |
| **Privileges** | `--user 10001:10001`, `--cap-drop ALL`, `--security-opt no-new-privileges` | Runs as host backend user |
| **Environment** | Minimal container env | Host env scrubbed (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `SECRET_KEY`, `DATABASE_URL` excluded; `PYTHONNOUSERSITE=1`) |
| **Resource Caps** | `--memory`, `--memory-swap`, `--cpus 1.0`, `--pids-limit 64`, timeout | `psutil` RSS tree monitor + timeout tree kill |
| **Output / IPC** | 64 KB output truncation | 64 KB output truncation + `--result-file` channel immune to `os.write(1, ...)` |

**Important Limitation**: `SubprocessSandbox` is strictly a local development convenience when Docker is unavailable. It is **not** security-equivalent to Docker isolation and is disabled when `APP_ENV=production` and `SANDBOX_MODE=auto` (failing closed with `DockerUnavailable`).

### 2.2 Hidden Test Case Segregation
- `TestCasePublicRead.from_orm_safe` and `TestResultPublicRead.from_orm_safe` replace hidden inputs, expected outputs, explanations, and actual outputs with `[HIDDEN TEST CASE]` / `[HIDDEN]` across problem and submission API responses.

### 2.3 Authentication, Cryptography & API Protections
- **Password Hashing**: Salted `PBKDF2-HMAC-SHA256` (120,000 iterations, 16-byte random salt per password) via `backend/app/core/security.py`.
- **JWT Signing**: Uses `settings.SECRET_KEY` from environment configuration rather than hardcoded constants.
- **Role Enforcement**: Public registration (`POST /api/v1/auth/register`) unconditionally assigns `role="user"` and ignores client-supplied role fields. Setting `REQUIRE_AUTH_FOR_MUTATIONS=True` enforces Bearer JWT authentication across mutating endpoints.
- **Rate Limiting & Security Headers**: `RateLimiterMiddleware` caps submission requests (`30/min` per IP), AI evaluation/quick-evaluation POST requests (`15/min` per IP), and attaches `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `X-XSS-Protection`, `Referrer-Policy`, and `Permissions-Policy`.
- **Quick Evaluation Execution & Fix Verification**: Arbitrary user snippets and AI-generated `corrected_code` fixes (including `/api/v1/quick-evaluation/{id}/re-evaluate-fix`) are executed strictly inside `SandboxManager` containers/subprocesses—never via host `exec()`/`eval()`—with `stdin_data`, `execution_args`, and stdout/stderr size limits enforced. AI-suggested fixes are marked verified only after passing actual sandbox execution.
- **SQL Queries**: All persistence queries use SQLAlchemy ORM parameterized bindings.
- **CORS**: Restricted to `settings.cors_origins_list` whenever `DEBUG=False`.

### 2.4 Credential Safety & Prompt Injection Defense
- API keys are loaded solely from `.env` / environment variables; `.env` is excluded by `.gitignore`.
- `/api/v1/config/status` returns boolean flags and model names only, never secret values.
- Raw provider SDK exceptions are sanitized before returning/persisting fallback messages so upstream error headers or tokens are never leaked.
- AI prompts isolate submitted code in fenced blocks and instruct the model to treat code strictly as untrusted data while respecting authoritative deterministic execution metrics.

---

## 3. Residual Risks & Production Recommendations

1. **Multi-Tenant Untrusted Execution**: Deploy execution workers inside microVMs (AWS Firecracker or gVisor `runsc`) on a network-segmented pool separate from the primary database and secret store.
2. **Distributed Rate Limiting**: Replace per-process in-memory rate limiting with Redis or an ingress API gateway when scaling horizontally.
3. **Authentication Mode**: Enable `REQUIRE_AUTH_FOR_MUTATIONS=True` and set a strong `SECRET_KEY` before exposing the API beyond localhost.
