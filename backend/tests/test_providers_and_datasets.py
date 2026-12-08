import json
import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.exporters.dataset_exporter import dataset_exporter
from app.providers.base import normalize_evaluation_report, normalize_comparison_report
from app.providers.factory import ai_provider_factory
from app.providers.openai_provider import OpenAIProvider

client = TestClient(app)


def test_provider_normalization_handles_malformed_llm_values():
    raw = {
        "overall_assessment": "Good work",
        "correctness_score": "140",
        "efficiency_score": -10,
        "readability_score": "invalid",
        "bugs_identified": ["not-a-dict", {"title": "Edge", "severity": "EXTREME", "description": "d", "suggestion": "s"}],
        "optimization_suggestions": [{"category": "time_complexity", "improved_state": "O(n)", "rationale": "fast"}],
        "confidence": 2.5,
    }
    norm = normalize_evaluation_report(raw, provider="gemini", model="gemini-3.8-flash")
    assert norm["correctness_score"] == 100.0
    assert norm["efficiency_score"] == 0.0
    assert norm["readability_score"] == 0.0
    assert norm["confidence"] == 1.0
    assert len(norm["bugs_identified"]) == 1
    assert norm["bugs_identified"][0]["severity"] == "medium"

    comp_norm = normalize_comparison_report({"preferred_solution": "invalid", "confidence": 1.8}, "openai", "gpt-4o")
    assert comp_norm["preferred_solution"] == "tie"
    assert comp_norm["confidence"] == 1.0


def test_openai_quota_exhaustion_triggers_clean_recorded_fallback(monkeypatch):
    # Force an active-looking OpenAI provider whose call throws insufficient_quota
    fake_openai = OpenAIProvider(api_key=None)
    monkeypatch.setattr(fake_openai, "is_configured", lambda: True)

    def _raise_quota(*args, **kwargs):
        fake_openai._quota_exhausted = True
        raise RuntimeError("OpenAI account quota exhausted.")

    monkeypatch.setattr(fake_openai, "evaluate_code", _raise_quota)
    monkeypatch.setattr(ai_provider_factory, "_openai", fake_openai)

    p_res = client.get("/api/v1/problems/two-sum")
    p_id = p_res.json()["id"]
    sub = client.post("/api/v1/submissions", json={
        "problem_id": p_id,
        "code": "def two_sum(n, t): return [0, 1]",
    }).json()

    eval_res = client.post("/api/v1/evaluations/ai", json={
        "submission_id": sub["id"],
        "provider": "openai",
    })
    assert eval_res.status_code == 200
    data = eval_res.json()
    assert data["provider"] == "mock"
    assert "Fallback Notice" in data["overall_assessment"]
    # Ensure no raw key or URL leaks
    assert "sk-" not in data["overall_assessment"]


def test_dataset_empty_unicode_and_provenance_integrity():
    # 1. Invalid filter yields 400
    bad_ds = client.post("/api/v1/datasets", json={
        "name": "Invalid Filter DS",
        "filters": {"min_score": "abc"},
    })
    assert bad_ds.status_code == 400

    # 2. Empty dataset snapshot & exports
    empty_ds = client.post("/api/v1/datasets", json={
        "name": f"Empty Snapshot {uuid.uuid4().hex[:6]}",
        "filters": {"min_score": 999},
    })
    assert empty_ds.status_code == 201
    empty_id = empty_ds.json()["id"]
    assert empty_ds.json()["record_count"] == 0

    prev_empty = client.get(f"/api/v1/datasets/{empty_id}/preview")
    assert prev_empty.status_code == 200
    assert prev_empty.json()["total_records"] == 0

    exp_json = client.get(f"/api/v1/datasets/{empty_id}/export?format=json")
    assert exp_json.status_code == 200
    assert json.loads(exp_json.text) == []

    exp_jsonl = client.get(f"/api/v1/datasets/{empty_id}/export?format=jsonl")
    assert exp_jsonl.status_code == 200
    assert exp_jsonl.text == ""

    # 3. Special characters & Unicode preservation + SHA-256 verification
    p_res = client.get("/api/v1/problems/two-sum")
    p_id = p_res.json()["id"]
    unicode_code = '# Comment with Unicode: café 🚀 quotes "double" & <tag>\ndef two_sum(n, t):\n    return [0, 1]\n'
    sub = client.post("/api/v1/submissions", json={"problem_id": p_id, "code": unicode_code}).json()

    ds = client.post("/api/v1/datasets", json={
        "name": f"Unicode Provenance {uuid.uuid4().hex[:6]}",
        "version": "1.2.0",
    })
    assert ds.status_code == 201
    ds_id = ds.json()["id"]

    jsonl_res = client.get(f"/api/v1/datasets/{ds_id}/export?format=jsonl")
    assert jsonl_res.status_code == 200
    lines = [json.loads(line) for line in jsonl_res.text.splitlines() if line.strip()]
    matching = [r for r in lines if r["submission_id"] == sub["id"]]
    assert len(matching) == 1
    rec = matching[0]
    assert "café 🚀" in rec["candidate_solution"]
    assert rec["provenance_hash"] == dataset_exporter.compute_provenance_hash(rec)

    # Clean up test datasets
    assert client.delete(f"/api/v1/datasets/{empty_id}").status_code == 204
    assert client.delete(f"/api/v1/datasets/{ds_id}").status_code == 204
