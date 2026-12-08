import ast
import glob
import os
import tempfile
from app.core.config import settings
from app.sandbox.runner import sandbox_manager


def test_infinite_loop_timeout():
    sandbox = sandbox_manager.get_sandbox()
    code = """def solve():
    while True:
        pass
"""
    res = sandbox.execute(
        code=code,
        test_cases=[{"id": 1, "input_data": "[]", "expected_output": "0", "test_type": "function", "is_hidden": False}],
        function_name="solve",
        timeout_seconds=1.5,
    )
    assert res.status == "Time Limit Exceeded"
    assert res.error_category == "TimeLimitExceeded"


def test_runtime_error_division_by_zero():
    sandbox = sandbox_manager.get_sandbox()
    code = """def solve(x):
    return 10 // x
"""
    res = sandbox.execute(
        code=code,
        test_cases=[{"id": 1, "input_data": "[0]", "expected_output": "0", "test_type": "function", "is_hidden": False}],
        function_name="solve",
        timeout_seconds=2.0,
    )
    assert res.status == "Runtime Error"
    assert "ZeroDivisionError" in (res.error_category or "")


def test_output_size_truncation():
    sandbox = sandbox_manager.get_sandbox()
    code = """def solve():
    print("A" * 100000)
    return "ok"
"""
    res = sandbox.execute(
        code=code,
        test_cases=[{"id": 1, "input_data": "[]", "expected_output": '"ok"', "test_type": "function", "is_hidden": False}],
        function_name="solve",
        timeout_seconds=2.0,
    )
    assert res.status == "Accepted"
    assert "[OUTPUT TRUNCATED - MAXIMUM SIZE EXCEEDED]" in res.stdout
    assert len(res.stdout.encode("utf-8")) <= 66000


def test_raw_fd_stdout_write_cannot_corrupt_result_channel():
    sandbox = sandbox_manager.get_sandbox()
    code = """import os
def solve():
    os.write(1, b"RAW_FD_GARBAGE_{invalid json")
    return 42
"""
    res = sandbox.execute(
        code=code,
        test_cases=[{"id": 1, "input_data": "[]", "expected_output": "42", "test_type": "function", "is_hidden": False}],
        function_name="solve",
        timeout_seconds=2.0,
    )
    assert res.status == "Accepted"
    assert res.results[0]["passed"] is True


def test_stdio_mode_execution():
    sandbox = sandbox_manager.get_sandbox()
    code = """a, b = map(int, input().split())
print(a + b)
"""
    res = sandbox.execute(
        code=code,
        test_cases=[
            {"id": 1, "input_data": "4 7\n", "expected_output": "11", "test_type": "stdio", "is_hidden": False},
            {"id": 2, "input_data": "-3 9\n", "expected_output": "6", "test_type": "stdio", "is_hidden": True},
        ],
        function_name=None,
        timeout_seconds=2.0,
    )
    assert res.status == "Accepted"
    assert len(res.results) == 2
    assert all(r["passed"] for r in res.results)


def test_strict_boolean_vs_integer_comparison():
    sandbox = sandbox_manager.get_sandbox()
    code = """def check():
    return 1
"""
    res = sandbox.execute(
        code=code,
        test_cases=[{"id": 1, "input_data": "[]", "expected_output": "true", "test_type": "function", "is_hidden": False}],
        function_name="check",
        timeout_seconds=2.0,
    )
    assert res.status == "Wrong Answer"
    assert res.results[0]["passed"] is False


def test_memory_bomb_protection():
    sandbox = sandbox_manager.get_sandbox()
    code = """def solve():
    a = [0] * (100 * 1024 * 1024)
    return len(a)
"""
    res = sandbox.execute(
        code=code,
        test_cases=[{"id": 1, "input_data": "[]", "expected_output": "0", "test_type": "function", "is_hidden": False}],
        function_name="solve",
        timeout_seconds=2.0,
        memory_limit_mb=64,
    )
    assert res.status in ["Memory Limit Exceeded", "Runtime Error", "Infrastructure Error"]


def test_env_secrets_not_leaked_to_untrusted_code_and_temp_cleaned():
    before_dirs = set(glob.glob(os.path.join(tempfile.gettempdir(), "eval_subp_*")))
    sandbox = sandbox_manager.get_sandbox()
    code = """import os

def solve():
    openai_key = os.environ.get("OPENAI_API_KEY", "")
    gemini_key = os.environ.get("GEMINI_API_KEY", "")
    secret_key = os.environ.get("SECRET_KEY", "")
    db_url = os.environ.get("DATABASE_URL", "")
    return [openai_key, gemini_key, secret_key, db_url]
"""
    res = sandbox.execute(
        code=code,
        test_cases=[{"id": 1, "input_data": "[]", "expected_output": '["", "", "", ""]', "test_type": "function", "is_hidden": False}],
        function_name="solve",
        timeout_seconds=2.0,
    )
    assert res.status == "Accepted"
    assert ast.literal_eval(res.results[0]["actual_output"]) == ["", "", "", ""]

    after_dirs = set(glob.glob(os.path.join(tempfile.gettempdir(), "eval_subp_*")))
    assert after_dirs == before_dirs


def test_production_mode_fails_closed_when_docker_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "SANDBOX_MODE", "auto")
    monkeypatch.setattr(sandbox_manager.docker_sandbox, "is_available", lambda: False)

    sandbox = sandbox_manager.get_sandbox()
    res = sandbox.execute(
        code="def solve(): return 1",
        test_cases=[{"id": 1, "input_data": "[]", "expected_output": "1", "test_type": "function", "is_hidden": False}],
        function_name="solve",
    )
    assert res.status == "Infrastructure Error"
    assert res.error_category == "DockerUnavailable"
    status_info = sandbox_manager.get_effective_status()
    assert status_info["sandbox_mode"] == "docker_fail_closed"
