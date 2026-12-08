from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional


def clamp_score(value: Any, default: float = 0.0, low: float = 0.0, high: float = 100.0) -> float:
    try:
        num = float(value)
        if num != num:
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


def normalize_quick_analysis_report(
    raw: Dict[str, Any],
    provider: str,
    model: str,
) -> Dict[str, Any]:
    allowed_sev = {"confirmed_error", "warning", "potential_issue", "improvement_suggestion"}
    findings: List[Dict[str, Any]] = []
    if isinstance(raw.get("findings"), list):
        for item in raw["findings"][:30]:
            if not isinstance(item, dict):
                continue
            sev = str(item.get("severity") or "potential_issue").lower().strip()
            if sev not in allowed_sev:
                sev = "potential_issue"
            line_num = item.get("line_number")
            try:
                line_num = int(line_num) if line_num is not None else None
            except (TypeError, ValueError):
                line_num = None
            findings.append({
                "title": str(item.get("title") or "Analysis Finding")[:200],
                "severity": sev,
                "category": str(item.get("category") or "CodeAnalysis")[:100],
                "line_number": line_num,
                "code_snippet": str(item.get("code_snippet") or "")[:300],
                "explanation": str(item.get("explanation") or "")[:1500],
                "why_it_happens": str(item.get("why_it_happens") or "")[:1000],
                "recommended_correction": str(item.get("recommended_correction") or "")[:1000],
            })

    improvements: List[Dict[str, Any]] = []
    if isinstance(raw.get("improvement_suggestions"), list):
        for item in raw["improvement_suggestions"][:15]:
            if not isinstance(item, dict):
                continue
            improvements.append({
                "title": str(item.get("title") or "Improvement")[:200],
                "category": str(item.get("category") or "code_quality")[:80],
                "explanation": str(item.get("explanation") or "")[:1200],
                "example_code": str(item.get("example_code") or "")[:1500] or None,
            })

    cq_raw = raw.get("code_quality_summary")
    if not isinstance(cq_raw, dict):
        cq_raw = {}
    code_quality_summary = {
        "readability": str(cq_raw.get("readability") or "Reviewed.")[:600],
        "maintainability": str(cq_raw.get("maintainability") or "Reviewed.")[:600],
        "complexity_notes": str(cq_raw.get("complexity_notes") or "See deterministic AST metrics.")[:600],
        "naming_conventions": str(cq_raw.get("naming_conventions") or "Reviewed.")[:600],
        "structure": str(cq_raw.get("structure") or "Reviewed.")[:600],
        "performance": str(cq_raw.get("performance") or "Reviewed.")[:600],
        "security_notes": str(cq_raw.get("security_notes") or "No critical risks noted.")[:600],
        "ai_estimated_quality_score": clamp_score(cq_raw.get("ai_estimated_quality_score"), 75.0),
    }

    explanations: List[Dict[str, Any]] = []
    if isinstance(raw.get("correction_explanations"), list):
        for item in raw["correction_explanations"][:25]:
            if not isinstance(item, dict):
                continue
            orig_line = item.get("original_line")
            try:
                orig_line = int(orig_line) if orig_line is not None else None
            except (TypeError, ValueError):
                orig_line = None
            explanations.append({
                "original_line": orig_line,
                "corrected_section": str(item.get("corrected_section") or "")[:500],
                "reason": str(item.get("reason") or "")[:1000],
            })

    corrected_code = raw.get("corrected_code")
    if corrected_code is not None:
        corrected_code = str(corrected_code)
        if not corrected_code.strip():
            corrected_code = None

    return {
        "provider": provider,
        "model": model,
        "intended_behavior": str(raw.get("intended_behavior") or "Could not definitively infer intended behavior without a problem specification.")[:1500],
        "overall_assessment": str(raw.get("overall_assessment") or "Quick evaluation completed.")[:3000],
        "findings": findings,
        "code_quality_summary": code_quality_summary,
        "improvement_suggestions": improvements,
        "corrected_code": corrected_code,
        "correction_explanations": explanations,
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
    def analyze_quick_code(
        self,
        language: str,
        code: str,
        static_analysis: Dict[str, Any],
        runtime_result: Dict[str, Any],
        stdin_data: str = "",
        expected_output: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Perform structured AI code review and generate complete corrected code."""
        pass

    @abstractmethod
    def is_configured(self) -> bool:
        pass
