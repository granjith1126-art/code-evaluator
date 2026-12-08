from abc import ABC, abstractmethod
from typing import Dict, Any, List


def clamp_score(value: Any, default: float = 0.0, low: float = 0.0, high: float = 100.0) -> float:
    try:
        num = float(value)
        if num != num:  # NaN check
            return default
        return round(max(low, min(high, num)), 2)
    except (TypeError, ValueError):
        return default


def normalize_evaluation_report(
    raw: Dict[str, Any],
    provider: str,
    model: str,
    raw_response: str = ""
) -> Dict[str, Any]:
    """Validate and normalize untrusted LLM JSON output to match AIEvaluationRead schema."""
    bugs_raw = raw.get("bugs_identified")
    bugs: List[Dict[str, Any]] = []
    if isinstance(bugs_raw, list):
        for item in bugs_raw[:20]:
            if isinstance(item, dict):
                sev = str(item.get("severity", "medium")).lower()
                if sev not in ("low", "medium", "high", "critical"):
                    sev = "medium"
                line_num = item.get("line_number")
                try:
                    line_num = int(line_num) if line_num is not None else None
                except (TypeError, ValueError):
                    line_num = None
                bugs.append({
                    "title": str(item.get("title") or "Code Issue")[:200],
                    "line_number": line_num,
                    "severity": sev,
                    "description": str(item.get("description") or "")[:1000],
                    "suggestion": str(item.get("suggestion") or "Review logic and edge cases.")[:1000],
                })

    opts_raw = raw.get("optimization_suggestions")
    optimizations: List[Dict[str, Any]] = []
    if isinstance(opts_raw, list):
        for item in opts_raw[:20]:
            if isinstance(item, dict):
                optimizations.append({
                    "category": str(item.get("category") or "readability")[:100],
                    "current_state": str(item.get("current_state") or "")[:500],
                    "improved_state": str(item.get("improved_state") or "")[:500],
                    "rationale": str(item.get("rationale") or "")[:1000],
                })

    return {
        "provider": provider,
        "model": model,
        "overall_assessment": str(raw.get("overall_assessment") or "Evaluation completed.")[:4000],
        "correctness_score": clamp_score(raw.get("correctness_score"), 0.0),
        "efficiency_score": clamp_score(raw.get("efficiency_score"), 0.0),
        "readability_score": clamp_score(raw.get("readability_score"), 0.0),
        "maintainability_score": clamp_score(raw.get("maintainability_score"), 0.0),
        "security_score": clamp_score(raw.get("security_score"), 0.0),
        "robustness_score": clamp_score(raw.get("robustness_score"), 0.0),
        "edge_cases_score": clamp_score(raw.get("edge_cases_score"), 0.0),
        "instruction_following_score": clamp_score(raw.get("instruction_following_score"), 0.0),
        "bugs_identified": bugs,
        "optimization_suggestions": optimizations,
        "confidence": clamp_score(raw.get("confidence"), 0.85, low=0.0, high=1.0),
        "raw_response": raw_response[:2000],
    }


def normalize_comparison_report(
    raw: Dict[str, Any],
    provider: str,
    model: str
) -> Dict[str, Any]:
    pref_raw = str(raw.get("preferred_solution") or "tie").strip()
    if pref_raw.upper() == "A":
        preferred = "A"
    elif pref_raw.upper() == "B":
        preferred = "B"
    else:
        preferred = "tie"

    return {
        "provider": provider,
        "model": model,
        "preferred_solution": preferred,
        "functional_comparison": str(raw.get("functional_comparison") or "Evaluated against deterministic tests.")[:2000],
        "efficiency_comparison": str(raw.get("efficiency_comparison") or "Runtime and complexity analyzed.")[:2000],
        "readability_comparison": str(raw.get("readability_comparison") or "Code readability reviewed.")[:2000],
        "edge_case_comparison": str(raw.get("edge_case_comparison") or "Boundary handling reviewed.")[:2000],
        "written_justification": str(raw.get("written_justification") or "Comparison completed.")[:4000],
        "confidence": clamp_score(raw.get("confidence"), 0.85, low=0.0, high=1.0),
    }


class BaseAIProvider(ABC):
    @abstractmethod
    def evaluate_code(
        self,
        problem_title: str,
        problem_description: str,
        code: str,
        test_summary: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Produce structured evaluation report for a code submission."""
        pass

    @abstractmethod
    def compare_solutions(
        self,
        problem_title: str,
        problem_description: str,
        solution_a: str,
        solution_b: str,
        metrics_a: Dict[str, Any],
        metrics_b: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Compare two candidate solutions pairwise."""
        pass

    @abstractmethod
    def is_configured(self) -> bool:
        pass
