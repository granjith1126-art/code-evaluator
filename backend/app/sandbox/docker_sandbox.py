import subprocess
import json
import tempfile
import os
import shutil
from typing import Dict, Any, List
from app.sandbox.base import BaseSandbox, SandboxExecutionResult


class DockerSandbox(BaseSandbox):
    """
    Hardened Docker container sandbox runner:
    - Dedicated unprivileged user (UID 10001)
    - Network isolated (--network none)
    - Read-only root filesystem (--read-only)
    - Tmpfs working storage with noexec/nosuid flags
    - All Linux capabilities dropped (--cap-drop ALL)
    - No privilege escalation (--security-opt no-new-privileges)
    - Hard memory and swap ceiling (--memory, --memory-swap)
    - Single CPU cap (--cpus 1.0)
    - PID limit to prevent fork bombs (--pids-limit 64)
    - Read-only input payload mount
    """

    def __init__(self, image_name: str = "code-evaluator-sandbox:latest", max_output_bytes: int = 65536):
        self.image_name = image_name
        self.max_output_bytes = max_output_bytes

    def is_available(self) -> bool:
        try:
            res = subprocess.run(
                ["docker", "info"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=3.0,
                check=False
            )
            return res.returncode == 0
        except Exception:
            return False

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
                error_category="DockerUnavailable",
                error_message="Docker container isolation required but daemon is not reachable.",
                sandbox_mode="docker",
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

        temp_dir = tempfile.mkdtemp(prefix="eval_docker_")
        payload_file = os.path.join(temp_dir, "payload.json")
        try:
            with open(payload_file, "w", encoding="utf-8") as f:
                json.dump(payload, f)

            cmd = [
                "docker", "run",
                "--rm",
                "--user", "10001:10001",
                "--network", "none",
                "--read-only",
                "--tmpfs", "/workspace/tmp:rw,noexec,nosuid,size=32m",
                "--memory", f"{memory_limit_mb}m",
                "--memory-swap", f"{memory_limit_mb}m",
                "--cpus", "1.0",
                "--pids-limit", "64",
                "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges",
                "-v", f"{payload_file}:/workspace/payload.json:ro",
                self.image_name,
                "/workspace/payload.json",
                "--result-file", "/workspace/tmp/result.json",
            ]

            # Note: since --tmpfs is ephemeral, pass result back via stdout unless read externally
            # Remove --result-file so runner prints JSON cleanly to container stdout
            cmd = cmd[:-2]

            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout_seconds,
                text=True,
                check=False
            )

            if proc.returncode != 0:
                if proc.returncode == 137:
                    return SandboxExecutionResult(
                        status="Memory Limit Exceeded",
                        execution_time_ms=timeout_seconds * 1000.0,
                        memory_usage_kb=memory_limit_mb * 1024.0,
                        results=[],
                        error_category="MemoryLimitExceeded",
                        error_message=f"Process exceeded memory threshold of {memory_limit_mb} MB (SIGKILL 137).",
                        sandbox_mode="docker",
                        exit_code=137,
                    )
                return SandboxExecutionResult(
                    status="Infrastructure Error",
                    execution_time_ms=0.0,
                    memory_usage_kb=0.0,
                    results=[],
                    error_category="ContainerError",
                    error_message=f"Container execution failed with exit code {proc.returncode}: {(proc.stderr or '')[:500]}",
                    stderr=(proc.stderr or "")[:self.max_output_bytes],
                    sandbox_mode="docker",
                    exit_code=proc.returncode,
                )

            data = json.loads(proc.stdout)
            return SandboxExecutionResult(
                status=data.get("status", "Accepted"),
                execution_time_ms=data.get("execution_time_ms", 0.0),
                memory_usage_kb=data.get("memory_usage_kb", 0.0),
                results=data.get("results", []),
                stdout=data.get("stdout", ""),
                stderr=data.get("stderr", ""),
                error_category=data.get("error_category"),
                error_message=data.get("error_message"),
                sandbox_mode="docker",
                exit_code=int(data.get("exit_code", 0 if data.get("status") == "Accepted" else 1)),
                error_line=data.get("error_line"),
                expected_output_matched=data.get("expected_output_matched"),
            )
        except subprocess.TimeoutExpired:
            return SandboxExecutionResult(
                status="Time Limit Exceeded",
                execution_time_ms=timeout_seconds * 1000.0,
                memory_usage_kb=0.0,
                results=[],
                error_category="TimeLimitExceeded",
                error_message=f"Execution timed out after {timeout_seconds} seconds.",
                sandbox_mode="docker",
                exit_code=124,
            )
        except Exception as e:
            return SandboxExecutionResult(
                status="Infrastructure Error",
                execution_time_ms=0.0,
                memory_usage_kb=0.0,
                results=[],
                error_category=type(e).__name__,
                error_message=str(e),
                sandbox_mode="docker",
                exit_code=-1,
            )
        finally:
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
