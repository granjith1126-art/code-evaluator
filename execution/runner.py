import sys
import os
import json
import time
import ast
import traceback
import io
import contextlib

DEFAULT_MAX_OUTPUT_BYTES = 65536
MAX_TEST_ACTUAL_CHARS = 8192
TRUNCATION_NOTICE = "\n[OUTPUT TRUNCATED - MAXIMUM SIZE EXCEEDED]"


def truncate_text(text: str, max_bytes: int) -> str:
    if not text:
        return ""
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= max_bytes:
        return text
    truncated = encoded[:max_bytes].decode("utf-8", errors="ignore")
    return truncated + TRUNCATION_NOTICE


def normalize_value(val):
    if isinstance(val, (int, float, bool, str, list, dict, type(None))):
        return val
    try:
        return json.loads(json.dumps(val))
    except Exception:
        return str(val)


def _strict_values_equal(a, e, tolerance=1e-5) -> bool:
    # Prevent Python's `1 == True` and `0 == False` equivalence
    if isinstance(a, bool) != isinstance(e, bool):
        return False
    if isinstance(a, (int, float)) and isinstance(e, (int, float)):
        return abs(a - e) <= tolerance
    if isinstance(a, (list, tuple)) and isinstance(e, (list, tuple)):
        if len(a) != len(e):
            return False
        return all(_strict_values_equal(x, y, tolerance) for x, y in zip(a, e))
    if isinstance(a, dict) and isinstance(e, dict):
        if a.keys() != e.keys():
            return False
        return all(_strict_values_equal(a[k], e[k], tolerance) for k in a)
    return a == e


def compare_outputs(actual, expected_str, tolerance=1e-5):
    """
    Compare actual output against expected_str.
    Supports exact string match, JSON representation match, and float tolerance,
    while strictly distinguishing booleans from integers.
    """
    actual_str = str(actual).strip()
    expected_str = expected_str.strip()

    # Exact string match
    if actual_str == expected_str and not isinstance(actual, bool):
        return True, actual_str

    # Attempt JSON/Python literal parsing on expected
    try:
        expected_obj = json.loads(expected_str)
    except Exception:
        try:
            expected_obj = ast.literal_eval(expected_str)
        except Exception:
            expected_obj = expected_str

    if _strict_values_equal(actual, expected_obj, tolerance=tolerance):
        return True, actual_str

    # String comparison with normalized line endings (skip if one is bool and other is int string)
    if not isinstance(actual, bool) and actual_str.replace("\r\n", "\n") == expected_str.replace("\r\n", "\n"):
        return True, actual_str

    return False, actual_str


def execute_payload(payload):
    code = payload.get("code", "")
    function_name = payload.get("function_name")
    test_cases = payload.get("test_cases", [])
    max_output_bytes = int(payload.get("max_output_bytes", DEFAULT_MAX_OUTPUT_BYTES))

    results = []
    total_execution_ms = 0.0
    overall_status = "Accepted"
    first_error_msg = None
    first_error_cat = None

    # Validate syntax with AST before execution
    try:
        compiled_ast = ast.parse(code, filename="<solution>")
    except SyntaxError as se:
        return {
            "status": "Invalid Submission",
            "error_category": "SyntaxError",
            "error_message": f"SyntaxError at line {se.lineno}, col {se.offset}: {se.msg}",
            "execution_time_ms": 0.0,
            "results": [],
            "stdout": "",
            "stderr": f"SyntaxError: {se.msg}"
        }

    compiled_code = compile(compiled_ast, filename="<solution>", mode="exec")
    has_function_tests = bool(function_name) and any(
        tc.get("test_type", "function") == "function" for tc in test_cases
    )

    stdout_parts = []
    stderr_parts = []

    ns = {
        "__name__": "__main__",
        "__builtins__": __builtins__,
    }

    if has_function_tests:
        init_stdout = io.StringIO()
        init_stderr = io.StringIO()
        try:
            with contextlib.redirect_stdout(init_stdout), contextlib.redirect_stderr(init_stderr):
                exec(compiled_code, ns)
        except Exception as e:
            tb = traceback.format_exc()
            return {
                "status": "Runtime Error",
                "error_category": type(e).__name__,
                "error_message": str(e),
                "execution_time_ms": 0.0,
                "results": [],
                "stdout": truncate_text(init_stdout.getvalue(), max_output_bytes),
                "stderr": truncate_text(tb, max_output_bytes)
            }
        if init_stdout.getvalue():
            stdout_parts.append(init_stdout.getvalue())
        if init_stderr.getvalue():
            stderr_parts.append(init_stderr.getvalue())

    for idx, tc in enumerate(test_cases):
        tc_id = tc.get("id", idx)
        input_data = tc.get("input_data", "")
        expected_output = tc.get("expected_output", "")
        test_type = tc.get("test_type", "function")
        is_hidden = tc.get("is_hidden", False)

        tc_start = time.perf_counter()
        tc_stdout = io.StringIO()
        tc_stderr = io.StringIO()

        tc_passed = False
        tc_status = "Passed"
        tc_actual = None
        tc_error = None

        try:
            with contextlib.redirect_stdout(tc_stdout), contextlib.redirect_stderr(tc_stderr):
                if test_type == "function" and function_name:
                    if function_name not in ns:
                        raise NameError(f"Function '{function_name}' not defined in submitted code.")
                    func = ns[function_name]

                    try:
                        args = json.loads(input_data)
                    except Exception:
                        try:
                            args = ast.literal_eval(input_data)
                        except Exception:
                            args = [input_data]

                    if isinstance(args, list):
                        res = func(*args)
                    elif isinstance(args, dict):
                        res = func(**args)
                    else:
                        res = func(args)

                    tc_actual = normalize_value(res)
                    tc_passed, actual_str = compare_outputs(tc_actual, expected_output)
                    tc_actual = actual_str
                else:
                    # stdio execution per test case with isolated stdin and namespace
                    saved_stdin = sys.stdin
                    sys.stdin = io.StringIO(input_data)
                    stdio_ns = {
                        "__name__": "__main__",
                        "__builtins__": __builtins__,
                    }
                    try:
                        exec(compiled_code, stdio_ns)
                    finally:
                        sys.stdin = saved_stdin

                    out = tc_stdout.getvalue().rstrip()
                    tc_actual = out
                    tc_passed, actual_str = compare_outputs(tc_actual, expected_output)
                    tc_actual = actual_str

            if not tc_passed:
                tc_status = "Wrong Answer"
                if overall_status == "Accepted":
                    overall_status = "Wrong Answer"
                    first_error_cat = "Wrong Answer"
                    first_error_msg = f"Test case {idx + 1} output mismatch"
        except Exception as e:
            tc_passed = False
            tc_status = "Runtime Error"
            tc_error = f"{type(e).__name__}: {str(e)}"
            if overall_status == "Accepted":
                overall_status = "Runtime Error"
                first_error_cat = type(e).__name__
                first_error_msg = str(e)

        # Preserve bounded stdout/stderr for diagnostics without leaking hidden cases
        if not is_hidden:
            if tc_stdout.getvalue():
                stdout_parts.append(tc_stdout.getvalue())
            if tc_stderr.getvalue():
                stderr_parts.append(tc_stderr.getvalue())

        tc_duration = (time.perf_counter() - tc_start) * 1000.0
        total_execution_ms += tc_duration

        bounded_actual = (tc_actual if tc_actual is not None else "")[:MAX_TEST_ACTUAL_CHARS]

        results.append({
            "test_case_id": tc_id,
            "passed": tc_passed,
            "status": tc_status,
            "is_hidden": is_hidden,
            "actual_output": bounded_actual,
            "expected_output": expected_output,
            "execution_time_ms": round(tc_duration, 2),
            "memory_kb": 0.0,
            "error_message": tc_error
        })

    combined_stdout = truncate_text("".join(stdout_parts), max_output_bytes)
    combined_stderr = truncate_text("".join(stderr_parts), max_output_bytes)

    return {
        "status": overall_status,
        "error_category": first_error_cat,
        "error_message": first_error_msg,
        "execution_time_ms": round(total_execution_ms, 2),
        "results": results,
        "stdout": combined_stdout,
        "stderr": combined_stderr
    }


def main():
    result_file = None
    input_file = None

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--result-file" and i + 1 < len(args):
            result_file = args[i + 1]
            i += 2
        elif args[i] == "--stdin":
            i += 1
        elif os.path.exists(args[i]):
            input_file = args[i]
            i += 1
        else:
            i += 1

    if input_file:
        with open(input_file, "r", encoding="utf-8") as f:
            raw_input = f.read()
    else:
        raw_input = sys.stdin.read()

    try:
        payload = json.loads(raw_input)
        res = execute_payload(payload)
    except Exception as e:
        res = {
            "status": "Infrastructure Error",
            "error_category": "JSONDecodeError",
            "error_message": f"Runner input decode failed: {e}",
            "execution_time_ms": 0.0,
            "results": [],
            "stdout": "",
            "stderr": ""
        }

    serialized = json.dumps(res)
    if result_file:
        with open(result_file, "w", encoding="utf-8") as rf:
            rf.write(serialized)
    else:
        print(serialized)


if __name__ == "__main__":
    main()
