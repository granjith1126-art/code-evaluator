import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.evaluators.static_analyzer import static_analyzer
from app.evaluators.quick_scoring import quick_scoring_engine
from app.providers.factory import ai_provider_factory
from app.providers.base import normalize_quick_analysis_report

client = TestClient(app)

ACCEPTANCE_BUGGY_PROGRAM = """def calculate_average(marks):
    total = 0

    for mark in marks:
        total += mark

    average = total / len(mark)
    return average


def get_grade(average):
    if average >= 90:
        return "A"
    elif average >= 75:
        return "B"
    elif average >= 50:
        return "C"
    else:
        return "Fail"


def find_topper(students):
    topper = ""
    highest_marks = 0

    for name, marks in students.items():
        average = calculate_average(marks)

        if average > highest_mark:
            highest_marks = average
            topper = name

    return topper


students = {
    "Rahul": [85, 90, 88],
    "Priya": [95, 92, 98],
    "Arun": [45, 55, 50],
    "Sneha": [78, 82, 80]
}

for name, marks in students.items():
    average = calculate_average(marks)
    grade = get_grade(average)

    print("Student:", name)
    print("Average:", average)
    print("Grade:", grade)

print("Class Topper:", find_topper(students))
"""


def test_supported_languages_endpoint():
    res = client.get("/api/v1/quick-evaluation/languages")
    assert res.status_code == 200
    langs = res.json()["languages"]
    assert any(l["id"] == "python" for l in langs)


def test_syntax_errors_detection():
    samples = [
        ("missing_colon", "def foo()\n    return 1\n", 1),
        ("missing_bracket", "x = [1, 2, 3\nprint(x)\n", 1),
        ("invalid_indent", "def foo():\nreturn 1\n", 2),
        ("invalid_syntax", "x = 5 +\n", 1),
    ]
    for label, code, _ in samples:
        res = client.post("/api/v1/quick-evaluation/evaluate", json={
            "code": code,
            "language": "python",
            "provider": "mock",
        })
        assert res.status_code == 201, label
        data = res.json()
        assert data["syntax_status"] == "Syntax Error"
        assert data["confirmed_errors_count"] >= 1
        assert data["score_breakdown_json"]["correctness_reliability"] == 0.0
        assert client.delete(f"/api/v1/quick-evaluation/{data['id']}").status_code == 204


def test_runtime_errors_detection():
    samples = [
        ("ZeroDivisionError", "def f():\n    return 10 / 0\nprint(f())\n", 2),
        ("NameError", "x = 5\nprint(undefined_var)\n", 2),
        ("IndexError", "arr = [1, 2]\nprint(arr[5])\n", 2),
        ("TypeError", "x = 'a' + 5\n", 1),
    ]
    for err_type, code, expected_line in samples:
        res = client.post("/api/v1/quick-evaluation/evaluate", json={
            "code": code,
            "language": "python",
            "provider": "mock",
        })
        assert res.status_code == 201
        data = res.json()
        assert data["runtime_status"] == "Runtime Error"
        assert data["execution_result_json"]["error_category"] == err_type
        assert data["execution_result_json"]["error_line"] == expected_line
        assert data["execution_result_json"]["exit_code"] != 0
        assert data["score_breakdown_json"]["correctness_reliability"] < 15.0
        client.delete(f"/api/v1/quick-evaluation/{data['id']}")


def test_valid_programs_and_optional_expected_output():
    # Without expected output -> correctness capped at <= 30/40
    valid_code = """import sys

def factorial(n: int) -> int:
    \"\"\"Return n factorial.\"\"\"
    if n <= 1:
        return 1
    return n * factorial(n - 1)

val = int(input().strip())
print(factorial(val))
"""
    res = client.post("/api/v1/quick-evaluation/evaluate", json={
        "code": valid_code,
        "language": "python",
        "stdin_data": "5\n",
        "provider": "mock",
    })
    assert res.status_code == 201
    data = res.json()
    assert data["syntax_status"] == "Valid"
    assert data["runtime_status"] == "Accepted"
    assert data["execution_result_json"]["stdout"].strip() == "120"
    assert data["score_breakdown_json"]["expected_output_checked"] is False
    assert data["score_breakdown_json"]["correctness_reliability"] <= 30.0
    assert "no expected output" in data["score_breakdown_json"]["score_breakdown_note"].lower()
    client.delete(f"/api/v1/quick-evaluation/{data['id']}")

    # With matching expected output -> full 40/40 correctness
    res2 = client.post("/api/v1/quick-evaluation/evaluate", json={
        "code": valid_code,
        "language": "python",
        "stdin_data": "5\n",
        "expected_output": "120",
        "provider": "mock",
    })
    assert res2.status_code == 201
    data2 = res2.json()
    assert data2["score_breakdown_json"]["expected_output_checked"] is True
    assert data2["score_breakdown_json"]["correctness_reliability"] == 40.0
    client.delete(f"/api/v1/quick-evaluation/{data2['id']}")

    # With mismatched expected output (logical/comparison error)
    wrong_logic = "nums = [3, 1, 2]\nprint(sorted(nums, reverse=True))\n"
    res3 = client.post("/api/v1/quick-evaluation/evaluate", json={
        "code": wrong_logic,
        "language": "python",
        "expected_output": "[1, 2, 3]",
        "provider": "mock",
    })
    assert res3.status_code == 201
    data3 = res3.json()
    assert data3["runtime_status"] == "Wrong Answer"
    assert data3["execution_result_json"]["expected_output_matched"] is False
    assert data3["score_breakdown_json"]["correctness_reliability"] < 20.0
    client.delete(f"/api/v1/quick-evaluation/{data3['id']}")


def test_quick_eval_security_infinite_loop_output_and_secrets():
    # Infinite loop timeout
    loop_res = client.post("/api/v1/quick-evaluation/evaluate", json={
        "code": "while True:\n    pass\n",
        "language": "python",
        "provider": "mock",
    })
    assert loop_res.status_code == 201
    assert loop_res.json()["runtime_status"] == "Time Limit Exceeded"
    client.delete(f"/api/v1/quick-evaluation/{loop_res.json()['id']}")

    # Excessive output truncation + sanitized env check
    env_out = client.post("/api/v1/quick-evaluation/evaluate", json={
        "code": "import os\nprint(os.environ.get('GEMINI_API_KEY', 'NONE'))\nprint('Z' * 100000)\n",
        "language": "python",
        "provider": "mock",
    })
    assert env_out.status_code == 201
    d = env_out.json()
    assert d["execution_result_json"]["stdout"].startswith("NONE")
    assert "[OUTPUT TRUNCATED - MAXIMUM SIZE EXCEEDED]" in d["execution_result_json"]["stdout"]
    client.delete(f"/api/v1/quick-evaluation/{d['id']}")


def test_quick_eval_ai_malformed_and_provider_unavailable(monkeypatch):
    norm = normalize_quick_analysis_report(
        {
            "intended_behavior": None,
            "findings": ["invalid", {"title": "X", "severity": "BAD", "line_number": "abc"}],
            "corrected_code": "   ",
            "confidence": 9.0,
        },
        provider="gemini",
        model="gemini-3.8-flash",
    )
    assert norm["findings"][0]["severity"] == "potential_issue"
    assert norm["findings"][0]["line_number"] is None
    assert norm["corrected_code"] is None
    assert norm["confidence"] == 1.0

    # Unavailable/failing provider falls back gracefully to mock without crashing request
    fake_gemini = ai_provider_factory._gemini
    monkeypatch.setattr(fake_gemini, "is_configured", lambda: True)
    monkeypatch.setattr(fake_gemini, "analyze_quick_code", lambda **kwargs: (_ for _ in ()).throw(RuntimeError("Timeout")))

    res = client.post("/api/v1/quick-evaluation/evaluate", json={
        "code": "print(2 + 2)\n",
        "language": "python",
        "provider": "gemini",
    })
    assert res.status_code == 201
    data = res.json()
    assert data["provider"] == "mock"
    assert "Fallback Notice" in data["ai_analysis_json"]["overall_assessment"]
    client.delete(f"/api/v1/quick-evaluation/{data['id']}")


def test_quick_eval_scoring_never_fabricates_on_infra_error():
    score = quick_scoring_engine.calculate(
        static_analysis=static_analyzer.analyze("print(1)"),
        runtime_result={"status": "Infrastructure Error", "error_category": "DockerUnavailable"},
    )
    assert score["total_score"] is None
    assert score["correctness_reliability"] is None


def test_end_to_end_acceptance_buggy_program_and_history_lifecycle():
    # 1. Submit deliberately buggy Python program without any predefined problem
    res = client.post("/api/v1/quick-evaluation/evaluate", json={
        "code": ACCEPTANCE_BUGGY_PROGRAM,
        "language": "python",
        "provider": "mock",
    })
    assert res.status_code == 201
    data = res.json()
    eval_id = data["id"]

    # 2. Verify static + runtime issues detected with accurate line numbers
    findings = data["ai_analysis_json"]["merged_findings"]
    assert data["runtime_status"] == "Runtime Error"
    assert data["execution_result_json"]["error_category"] == "TypeError"
    assert data["execution_result_json"]["error_line"] == 7

    # Static analyzer catches line 7 (len(mark)) AND line 29 (highest_mark undefined)
    assert any(f.get("line_number") == 7 for f in findings)
    assert any(f.get("line_number") == 29 and f.get("category") == "UndefinedVariable" for f in findings)

    # 3. Verify complete corrected code generated AND executed in sandbox
    assert data["corrected_code"] is not None
    assert "len(marks)" in data["corrected_code"]
    assert "highest_marks" in data["corrected_code"]
    assert data["correction_verified"] is True

    fix_ver = data["correction_verification_json"]
    assert fix_ver["status"] == "Accepted"
    assert fix_ver["exit_code"] == 0
    assert "Class Topper: Priya" in fix_ver["stdout"]
    # Original submitted code must remain untouched
    assert "len(mark)" in data["code"]

    # 4. Verify History listing, detail retrieval, re-evaluation of fix, and deletion
    hist = client.get("/api/v1/quick-evaluation/history")
    assert hist.status_code == 200
    assert any(item["id"] == eval_id for item in hist.json()["items"])

    detail = client.get(f"/api/v1/quick-evaluation/{eval_id}")
    assert detail.status_code == 200
    assert detail.json()["correction_verified"] is True

    re_eval = client.post(f"/api/v1/quick-evaluation/{eval_id}/re-evaluate-fix", json={
        "corrected_code": data["corrected_code"],
    })
    assert re_eval.status_code == 200
    assert re_eval.json()["correction_verified"] is True

    assert client.delete(f"/api/v1/quick-evaluation/{eval_id}").status_code == 204
    assert client.get(f"/api/v1/quick-evaluation/{eval_id}").status_code == 404
