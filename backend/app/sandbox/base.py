from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional


class SandboxExecutionResult:
    def __init__(
        self,
        status: str,
        execution_time_ms: float,
        memory_usage_kb: float,
        results: List[Dict[str, Any]],
        stdout: str = "",
        stderr: str = "",
        error_category: Optional[str] = None,
        error_message: Optional[str] = None,
        sandbox_mode: str = "subprocess",
        exit_code: int = 0,
        error_line: Optional[int] = None,
        expected_output_matched: Optional[bool] = None,
    ):
        self.status = status
        self.execution_time_ms = execution_time_ms
        self.memory_usage_kb = memory_usage_kb
        self.results = results
        self.stdout = stdout
        self.stderr = stderr
        self.error_category = error_category
        self.error_message = error_message
        self.sandbox_mode = sandbox_mode
        self.exit_code = exit_code
        self.error_line = error_line
        self.expected_output_matched = expected_output_matched

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "execution_time_ms": self.execution_time_ms,
            "memory_usage_kb": self.memory_usage_kb,
            "results": self.results,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "error_category": self.error_category,
            "error_message": self.error_message,
            "sandbox_mode": self.sandbox_mode,
            "exit_code": self.exit_code,
            "error_line": self.error_line,
            "expected_output_matched": self.expected_output_matched,
        }


class BaseSandbox(ABC):
    @abstractmethod
    def execute(
        self,
        code: str,
        test_cases: List[Dict[str, Any]],
        function_name: str = None,
        timeout_seconds: float = 5.0,
        memory_limit_mb: int = 128,
        quick_mode: bool = False,
        stdin_data: str = "",
        execution_args: Optional[List[str]] = None,
        expected_output: Optional[str] = None,
    ) -> SandboxExecutionResult:
        pass

    @abstractmethod
    def is_available(self) -> bool:
        pass
