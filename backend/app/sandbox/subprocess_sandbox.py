import subprocess
import json
import tempfile
import os
import sys
import shutil
import time
import psutil
from typing import Dict, Any, List
from app.sandbox.base import BaseSandbox, SandboxExecutionResult


class SubprocessSandbox(BaseSandbox):
    """
    Subprocess sandbox runner (fallback when Docker daemon is unavailable in development):
    - Sanitized minimal environment (host secrets, API keys, database credentials excluded)
    - PYTHONNOUSERSITE=1 to block user site-package injection
    - Dedicated --result-file JSON channel immune to raw stdout fd writes
    - Temporary execution workspace with automatic cleanup
    - Real-time RSS memory tracking via psutil with process-tree kill on threshold breach
    - Wall-clock timeout watchdog killing process tree
    - Output truncation at max_output_bytes

    LIMITATION: Subprocess execution runs on the host OS kernel without container
    namespaces, network isolation, or cgroups. Use Docker isolation for untrusted code.
    """

    def __init__(self, runner_path: str = None, max_output_bytes: int = 65536):
        if runner_path is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
            self.runner_path = os.path.join(base_dir, "execution", "runner.py")
        else:
            self.runner_path = runner_path
        self.max_output_bytes = max_output_bytes

    def is_available(self) -> bool:
        return os.path.exists(self.runner_path)

    def execute(
        self,
        code: str,
        test_cases: List[Dict[str, Any]],
        function_name: str = None,
        timeout_seconds: float = 5.0,
        memory_limit_mb: int = 128,
        quick_mode: bool = False,
        stdin_data: str = "",
        execution_args: List[str] = None,
        expected_output: str = None,
    ) -> SandboxExecutionResult:
        if not self.is_available():
            return SandboxExecutionResult(
                status="Infrastructure Error",
                execution_time_ms=0.0,
                memory_usage_kb=0.0,
                results=[],
                error_category="RunnerNotFound",
                error_message=f"Execution runner not found at {self.runner_path}",
                sandbox_mode="subprocess",
                exit_code=-1,
            )

        payload = {
            "code": code,
            "function_name": function_name,
            "test_cases": test_cases,
            "max_output_bytes": self.max_output_bytes,
            "quick_mode": quick_mode,
            "stdin_data": stdin_data,
            "execution_args": execution_args or [],
            "expected_output": expected_output,
        }

        temp_dir = tempfile.mkdtemp(prefix="eval_subp_")
        payload_file = os.path.join(temp_dir, "payload.json")
        result_file = os.path.join(temp_dir, "result.json")

        # SECURITY: Sanitized minimal environment. NO host secrets, database URLs, or API keys!
        sanitized_env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONPATH": os.path.dirname(self.runner_path),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
            "PYTHONNOUSERSITE": "1",
            "TEMP": temp_dir,
            "TMP": temp_dir,
        }
        if os.name == "nt":
            sanitized_env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")
            sanitized_env["WINDIR"] = os.environ.get("WINDIR", r"C:\Windows")

        try:
            with open(payload_file, "w", encoding="utf-8") as f:
                json.dump(payload, f)

            start_time = time.perf_counter()

            proc = subprocess.Popen(
                [sys.executable, self.runner_path, payload_file, "--result-file", result_file],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=temp_dir,
                env=sanitized_env
            )

            peak_memory_kb = 0.0
            timed_out = False
            oom = False

            try:
                ps_proc = psutil.Process(proc.pid)
            except Exception:
                ps_proc = None

            timeout_deadline = time.time() + timeout_seconds

            while proc.poll() is None:
                if time.time() > timeout_deadline:
                    timed_out = True
                    self._kill_process_tree(proc.pid)
                    break

                if ps_proc:
                    try:
                        mem_kb = ps_proc.memory_info().rss / 1024.0
                        for child in ps_proc.children(recursive=True):
                            try:
                                mem_kb += child.memory_info().rss / 1024.0
                            except (psutil.NoSuchProcess, psutil.AccessDenied):
                                pass
                        if mem_kb > peak_memory_kb:
                            peak_memory_kb = mem_kb
                        if mem_kb > (memory_limit_mb * 1024.0):
                            oom = True
                            self._kill_process_tree(proc.pid)
                            break
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass

                time.sleep(0.01)

            try:
                stdout, stderr = proc.communicate(timeout=2.0)
            except subprocess.TimeoutExpired:
                self._kill_process_tree(proc.pid)
                stdout, stderr = proc.communicate()

            total_duration_ms = (time.perf_counter() - start_time) * 1000.0

            if timed_out:
                return SandboxExecutionResult(
                    status="Time Limit Exceeded",
                    execution_time_ms=round(timeout_seconds * 1000.0, 2),
                    memory_usage_kb=round(peak_memory_kb, 2),
                    results=[],
                    error_category="TimeLimitExceeded",
                    error_message=f"Execution timed out after {timeout_seconds} seconds (infinite loop or algorithmic limit).",
                    sandbox_mode="subprocess",
                    exit_code=124,
                )

            if oom:
                return SandboxExecutionResult(
                    status="Memory Limit Exceeded",
                    execution_time_ms=round(total_duration_ms, 2),
                    memory_usage_kb=round(peak_memory_kb, 2),
                    results=[],
                    error_category="MemoryLimitExceeded",
                    error_message=f"Process exceeded memory threshold of {memory_limit_mb} MB.",
                    sandbox_mode="subprocess",
                    exit_code=137,
                )

            if os.path.exists(result_file):
                raw_json = ""
                try:
                    with open(result_file, "r", encoding="utf-8") as rf:
                        raw_json = rf.read()
                    data = json.loads(raw_json)
                    res_stdout = data.get("stdout", "") or ""
                    if not res_stdout and stdout:
                        res_stdout = stdout[:self.max_output_bytes]
                    return SandboxExecutionResult(
                        status=data.get("status", "Accepted"),
                        execution_time_ms=data.get("execution_time_ms", round(total_duration_ms, 2)),
                        memory_usage_kb=round(peak_memory_kb, 2),
                        results=data.get("results", []),
                        stdout=res_stdout,
                        stderr=data.get("stderr", "") or "",
                        error_category=data.get("error_category"),
                        error_message=data.get("error_message"),
                        sandbox_mode="subprocess",
                        exit_code=int(data.get("exit_code", 0 if data.get("status") == "Accepted" else 1)),
                        error_line=data.get("error_line"),
                        expected_output_matched=data.get("expected_output_matched"),
                    )
                except Exception as e:
                    return SandboxExecutionResult(
                        status="Infrastructure Error",
                        execution_time_ms=round(total_duration_ms, 2),
                        memory_usage_kb=round(peak_memory_kb, 2),
                        results=[],
                        error_category="JSONDecodeError",
                        error_message=f"Failed to decode runner output: {e}",
                        stdout=(stdout or "")[:self.max_output_bytes],
                        stderr=(stderr or "")[:self.max_output_bytes],
                        sandbox_mode="subprocess"
                    )

            if proc.returncode != 0 and not stdout:
                return SandboxExecutionResult(
                    status="Runtime Error",
                    execution_time_ms=round(total_duration_ms, 2),
                    memory_usage_kb=round(peak_memory_kb, 2),
                    results=[],
                    error_category="ProcessAborted",
                    error_message=(stderr or "").strip() or f"Process failed with exit code {proc.returncode}",
                    stderr=(stderr or "")[:self.max_output_bytes],
                    sandbox_mode="subprocess",
                    exit_code=proc.returncode or 1,
                )

            # Fallback stdout JSON parse
            try:
                data = json.loads(stdout)
                return SandboxExecutionResult(
                    status=data.get("status", "Accepted"),
                    execution_time_ms=data.get("execution_time_ms", round(total_duration_ms, 2)),
                    memory_usage_kb=round(peak_memory_kb, 2),
                    results=data.get("results", []),
                    stdout=data.get("stdout", ""),
                    stderr=data.get("stderr", ""),
                    error_category=data.get("error_category"),
                    error_message=data.get("error_message"),
                    sandbox_mode="subprocess"
                )
            except Exception as e:
                return SandboxExecutionResult(
                    status="Infrastructure Error",
                    execution_time_ms=round(total_duration_ms, 2),
                    memory_usage_kb=round(peak_memory_kb, 2),
                    results=[],
                    error_category="JSONDecodeError",
                    error_message=f"Failed to decode runner output: {e}",
                    stdout=(stdout or "")[:self.max_output_bytes],
                    stderr=(stderr or "")[:self.max_output_bytes],
                    sandbox_mode="subprocess"
                )

        finally:
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

    def _kill_process_tree(self, pid: int):
        """Recursively kill a process and all its children to prevent orphan runaway processes."""
        try:
            parent = psutil.Process(pid)
            children = parent.children(recursive=True)
            for child in children:
                try:
                    child.kill()
                except Exception:
                    pass
            parent.kill()
        except Exception:
            pass
