import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.core.security import hash_password, verify_password

client = TestClient(app)


def test_health_and_readiness_endpoints():
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert "uptime_seconds" in data
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"

    ready = client.get("/api/v1/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["database"] == "connected"


def test_config_status_endpoint():
    res = client.get("/api/v1/config/status")
    assert res.status_code == 200
    data = res.json()
    assert "providers" in data
    assert "isolation_level" in data
    assert any(p["provider"] == "gemini" for p in data["providers"])
    assert any(p["provider"] == "mock" for p in data["providers"])
    if not data["docker_available"]:
        assert data["sandbox_warning"] is not None
    res_text = res.text.lower()
    assert "sk-" not in res_text
    assert "secret_key" not in res_text


def test_auth_registration_prevents_role_escalation_and_enforces_jwt(monkeypatch):
    # PBKDF2 hashing produces salted distinct hashes
    h1 = hash_password("StrongPass123!")
    h2 = hash_password("StrongPass123!")
    assert h1.startswith("pbkdf2_sha256$")
    assert h1 != h2
    assert verify_password("StrongPass123!", h1) is True
    assert verify_password("WrongPass!", h1) is False

    uname = f"user_{uuid.uuid4().hex[:8]}"
    reg = client.post("/api/v1/auth/register", json={
        "username": uname,
        "email": f"{uname}@example.com",
        "password": "StrongPass123!",
        "role": "admin",  # Attempted privilege escalation should be ignored
    })
    assert reg.status_code == 201
    assert reg.json()["role"] == "user"

    login = client.post("/api/v1/auth/login", json={
        "username": uname,
        "password": "StrongPass123!",
    })
    assert login.status_code == 200
    token = login.json()["access_token"]

    me_unauth = client.get("/api/v1/auth/me")
    assert me_unauth.status_code == 401

    me_auth = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_auth.status_code == 200
    assert me_auth.json()["username"] == uname

    # When REQUIRE_AUTH_FOR_MUTATIONS=True, unauthenticated mutations are rejected
    monkeypatch.setattr(settings, "REQUIRE_AUTH_FOR_MUTATIONS", True)
    unauth_ds = client.post("/api/v1/datasets", json={"name": "Blocked Dataset"})
    assert unauth_ds.status_code == 401


def test_problem_crud_and_hidden_test_segregation():
    slug = f"sum-pair-{uuid.uuid4().hex[:8]}"
    create_res = client.post("/api/v1/problems", json={
        "title": f"Sum Pair {slug}",
        "slug": slug,
        "description": "Return a + b.",
        "difficulty": "easy",
        "function_name": "add_ab",
        "starter_code": "def add_ab(a, b):\n    return a + b\n",
        "test_cases": [
            {"input_data": "[2, 3]", "expected_output": "5", "is_hidden": False, "test_type": "function"},
            {"input_data": "[-10, 4]", "expected_output": "-6", "is_hidden": True, "test_type": "function"},
        ],
    })
    assert create_res.status_code == 201
    created = create_res.json()
    p_id = created["id"]

    # Hidden test case must be masked in response
    hidden_cases = [tc for tc in created["test_cases"] if tc["is_hidden"]]
    assert len(hidden_cases) == 1
    assert hidden_cases[0]["input_data"] == "[HIDDEN TEST CASE]"
    assert hidden_cases[0]["expected_output"] == "[HIDDEN TEST CASE]"

    # Update title without replacing test cases
    upd_res = client.put(f"/api/v1/problems/{p_id}", json={
        "title": f"Updated {slug}",
        "time_limit_seconds": 3.0,
    })
    assert upd_res.status_code == 200
    assert upd_res.json()["title"] == f"Updated {slug}"
    assert len(upd_res.json()["test_cases"]) == 2

    # Verify hidden test case is still preserved & executed accurately
    sub = client.post("/api/v1/submissions", json={
        "problem_id": p_id,
        "code": "def add_ab(a, b):\n    return a + b\n",
        "run_only_public": False,
    })
    assert sub.status_code == 201
    assert sub.json()["tests_passed"] == 2
    assert sub.json()["tests_total"] == 2
    hidden_res = [tr for tr in sub.json()["test_results"] if tr["is_hidden"]][0]
    assert hidden_res["actual_output"] == "[HIDDEN]"
    assert hidden_res["expected_output"] == "[HIDDEN]"

    # Delete problem
    del_res = client.delete(f"/api/v1/problems/{p_id}")
    assert del_res.status_code == 204
    assert client.get(f"/api/v1/problems/{p_id}").status_code == 404


def test_problems_listing_and_detail():
    res = client.get("/api/v1/problems")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] >= 1
    first_problem = data["items"][0]

    detail_res = client.get(f"/api/v1/problems/{first_problem['slug']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["title"] == first_problem["title"]
    for tc in detail["test_cases"]:
        if tc["is_hidden"]:
            assert tc["input_data"] == "[HIDDEN TEST CASE]"
            assert tc["expected_output"] == "[HIDDEN TEST CASE]"


def test_submission_lifecycle_and_ai_re_evaluation():
    problem_res = client.get("/api/v1/problems/two-sum")
    assert problem_res.status_code == 200
    p_id = problem_res.json()["id"]

    correct_code = """def two_sum(nums, target):
    seen = {}
    for i, num in enumerate(nums):
        complement = target - num
        if complement in seen:
            return [seen[complement], i]
        seen[num] = i
    return []
"""
    sub_res = client.post("/api/v1/submissions", json={
        "problem_id": p_id,
        "code": correct_code,
        "language": "python",
        "run_only_public": False,
    })
    assert sub_res.status_code == 201
    sub_data = sub_res.json()
    assert sub_data["status"] == "Accepted"
    assert sub_data["pass_rate"] == 100.0
    original_total = sub_data["total_score"]
    assert original_total >= 90.0

    sub_id = sub_data["id"]
    get_res = client.get(f"/api/v1/submissions/{sub_id}")
    assert get_res.status_code == 200

    # Run AI evaluation with mock
    ai_res = client.post("/api/v1/evaluations/ai", json={
        "submission_id": sub_id,
        "provider": "mock",
    })
    assert ai_res.status_code == 200
    assert ai_res.json()["provider"] == "mock"

    # Re-evaluate with force_refresh=True
    re_eval = client.post("/api/v1/evaluations/ai", json={
        "submission_id": sub_id,
        "provider": "mock",
        "force_refresh": True,
    })
    assert re_eval.status_code == 200

    # Deterministic submission score must NEVER be modified by AI evaluation
    after_sub = client.get(f"/api/v1/submissions/{sub_id}").json()
    assert after_sub["total_score"] == original_total


def test_pairwise_solution_comparison_and_listing():
    p_res = client.get("/api/v1/problems/two-sum")
    p_id = p_res.json()["id"]

    code_a = """def two_sum(nums, target):
    seen = {}
    for i, num in enumerate(nums):
        diff = target - num
        if diff in seen: return [seen[diff], i]
        seen[num] = i
    return []
"""
    code_b = """def two_sum(nums, target):
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] + nums[j] == target:
                return [i, j]
    return []
"""
    sub_a = client.post("/api/v1/submissions", json={"problem_id": p_id, "code": code_a}).json()
    sub_b = client.post("/api/v1/submissions", json={"problem_id": p_id, "code": code_b}).json()

    comp_res = client.post("/api/v1/evaluations/compare", json={
        "problem_id": p_id,
        "submission_a_id": sub_a["id"],
        "submission_b_id": sub_b["id"],
        "provider": "mock",
    })
    assert comp_res.status_code == 200
    comp_data = comp_res.json()
    assert comp_data["preferred_solution"] in ["A", "B", "tie"]

    comp_id = comp_data["id"]
    override_res = client.post(f"/api/v1/evaluations/compare/{comp_id}/override", json={
        "human_override_preferred": "A",
        "human_override_reason": "Solution A is linear time O(n) while Solution B is quadratic O(n^2).",
    })
    assert override_res.status_code == 200
    assert override_res.json()["human_override_preferred"] == "A"

    # Saved comparison history endpoint returns the override
    list_res = client.get(f"/api/v1/evaluations/compare?problem_id={p_id}")
    assert list_res.status_code == 200
    assert any(c["id"] == comp_id and c["human_override_preferred"] == "A" for c in list_res.json()["items"])


def test_human_review_workflow_and_validation():
    p_res = client.get("/api/v1/problems/two-sum")
    p_id = p_res.json()["id"]
    sub = client.post("/api/v1/submissions", json={"problem_id": p_id, "code": "def two_sum(n, t): return []"}).json()

    # Reject out-of-range scores
    bad_review = client.post("/api/v1/reviews", json={
        "submission_id": sub["id"],
        "correctness_score": 150.0,
        "efficiency_score": 50.0,
        "readability_score": 80.0,
        "maintainability_score": 75.0,
        "security_score": 90.0,
        "rationale": "Score validation check should fail.",
    })
    assert bad_review.status_code == 422

    review_res = client.post("/api/v1/reviews", json={
        "submission_id": sub["id"],
        "correctness_score": 10.0,
        "efficiency_score": 50.0,
        "readability_score": 80.0,
        "maintainability_score": 75.0,
        "security_score": 90.0,
        "failure_category": "Wrong Answer",
        "ambiguity_reported": True,
        "rationale": "Solution fails all basic test cases because it returns an empty list unconditionally.",
    })
    assert review_res.status_code == 201
    review_data = review_res.json()
    rev_id = review_data["id"]

    # Reject out-of-range score on update as well
    bad_upd = client.put(f"/api/v1/reviews/{rev_id}", json={
        "correctness_score": -5.0,
        "change_reason": "Invalid negative score",
    })
    assert bad_upd.status_code == 422

    update_res = client.put(f"/api/v1/reviews/{rev_id}", json={
        "correctness_score": 15.0,
        "change_reason": "Adjusted score after re-checking input validation.",
    })
    assert update_res.status_code == 200
    assert update_res.json()["correctness_score"] == 15.0
    assert len(update_res.json()["history"]) == 1


def test_dashboard_analytics():
    res = client.get("/api/v1/analytics/dashboard")
    assert res.status_code == 200
    data = res.json()
    assert "total_problems" in data
    assert "total_submissions" in data
    assert "recent_activity" in data
    assert isinstance(data["evaluation_trends"], list)
