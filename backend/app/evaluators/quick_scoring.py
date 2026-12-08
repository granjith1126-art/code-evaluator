from typing import Any, Dict, Optional


class QuickScoringEngine:
    """
    Independent scoring rubric for general Quick Code Evaluation (100 points total):
    - Correctness & Reliability: 40 points
    - Code Quality & Readability: 25 points
    - Efficiency: 20 points
    - Security & Best Practices: 15 points
    """

    def calculate(
        self,
        static_analysis: Dict[str, Any],
        runtime_result: Dict[str, Any],
        ai_analysis: Optional[Dict[str, Any]] = None,
        expected_output: Optional[str] = None,
        timeout_seconds: float = 5.0,
    ) -> Dict[str, Any]:
        runtime_status = runtime_result.get("status", "Infrastructure Error")

        # Never fabricate a score if sandbox infrastructure itself failed
        if runtime_status == "Infrastructure Error":
            return {
                "correctness_reliability": None,
                "code_quality_readability": None,
                "efficiency": None,
                "security_best_practices": None,
                "total_score": None,
                "expected_output_checked": False,
                "score_breakdown_note": (
                    "Score omitted because sandbox infrastructure could not execute the submission "
                    f"({runtime_result.get('error_category', 'InfrastructureError')})."
                ),
            }

        syntax_valid = bool(static_analysis.get("syntax_valid", False))
        counts = static_analysis.get("counts", {})
        confirmed_errors = int(counts.get("confirmed_error", 0))
        warnings = int(counts.get("warning", 0))
        potential_issues = int(counts.get("potential_issue", 0))
        quality_metrics = static_analysis.get("quality_metrics", {})
        ast_quality_10 = float(quality_metrics.get("score", 0.0))

        has_expected = expected_output is not None and expected_output != ""
        matched_expected = runtime_result.get("expected_output_matched")
        exit_code = int(runtime_result.get("exit_code", 1))
        exec_ms = float(runtime_result.get("execution_time_ms", 0.0))

        # 1. Correctness & Reliability (40 pts)
        if not syntax_valid or runtime_status == "Syntax Error":
            correctness = 0.0
            correctness_note = "0/40: Syntax or indentation error prevented execution."
        elif runtime_status in ("Time Limit Exceeded", "Memory Limit Exceeded"):
            correctness = 4.0
            correctness_note = f"4/40: Execution halted due to {runtime_status}."
        elif exit_code != 0 or runtime_status == "Runtime Error":
            base = 12.0 - min(8.0, confirmed_errors * 4.0) - min(4.0, potential_issues * 2.0)
            correctness = max(2.0, round(base, 1))
            correctness_note = f"{correctness}/40: Program parsed but crashed at runtime ({runtime_result.get('error_category', 'RuntimeError')})."
        elif has_expected:
            if matched_expected:
                correctness = max(10.0, round(40.0 - confirmed_errors * 8.0 - potential_issues * 2.0, 1))
                correctness_note = f"{correctness}/40: Executed cleanly (exit 0) and matched provided expected output."
            else:
                correctness = 16.0
                correctness_note = "16/40: Executed cleanly (exit 0), but output did not match provided expected output."
        else:
            # Never award full 40/40 correctness without expected output verification
            base = 30.0 - confirmed_errors * 8.0 - potential_issues * 3.0
            correctness = max(6.0, round(base, 1))
            correctness_note = (
                f"{correctness}/40: Executed cleanly (exit 0), capped at 30/40 because no expected output "
                "or test cases were provided to verify logical correctness."
            )

        # 2. Code Quality & Readability (25 pts)
        if not syntax_valid:
            quality = 2.0
        else:
            det_quality_25 = (ast_quality_10 / 10.0) * 25.0
            ai_est = None
            if ai_analysis and isinstance(ai_analysis.get("code_quality_summary"), dict):
                ai_est = ai_analysis["code_quality_summary"].get("ai_estimated_quality_score")
            if isinstance(ai_est, (int, float)):
                ai_quality_25 = (max(0.0, min(100.0, float(ai_est))) / 100.0) * 25.0
                # Deterministic AST carries 70% weight; AI estimate carries 30%
                quality = round(det_quality_25 * 0.7 + ai_quality_25 * 0.3, 1)
            else:
                quality = round(det_quality_25, 1)

        # 3. Efficiency (20 pts)
        timeout_ms = max(200.0, timeout_seconds * 1000.0)
        if not syntax_valid or runtime_status in ("Time Limit Exceeded", "Memory Limit Exceeded"):
            efficiency = 0.0
        elif exit_code != 0 or runtime_status == "Runtime Error":
            efficiency = 6.0
        else:
            ratio = exec_ms / timeout_ms
            if ratio <= 0.15:
                efficiency = 20.0
            elif ratio <= 0.40:
                efficiency = 17.0
            elif ratio <= 0.75:
                efficiency = 13.0
            else:
                efficiency = 9.0
            complexity = int(quality_metrics.get("cyclomatic_complexity", 1))
            if complexity > 12:
                efficiency = max(6.0, round(efficiency - min(6.0, (complexity - 12) * 0.5), 1))

        # 4. Security & Best Practices (15 pts)
        if not syntax_valid:
            security = 5.0
        else:
            sec_findings = sum(
                1 for f in static_analysis.get("findings", []) if f.get("category") == "SecurityRisk"
            )
            bp_warnings = max(0, warnings - sec_findings)
            security = max(
                2.0,
                round(15.0 - sec_findings * 5.0 - bp_warnings * 1.5, 1),
            )

        total = round(min(100.0, correctness + quality + efficiency + security), 1)
        explanation = (
            f"Total {total}/100 = Correctness & Reliability ({correctness}/40) + "
            f"Quality & Readability ({quality}/25) + Efficiency ({efficiency}/20) + "
            f"Security & Best Practices ({security}/15). {correctness_note}"
        )

        return {
            "correctness_reliability": correctness,
            "code_quality_readability": quality,
            "efficiency": efficiency,
            "security_best_practices": security,
            "total_score": total,
            "expected_output_checked": has_expected,
            "score_breakdown_note": explanation,
        }


quick_scoring_engine = QuickScoringEngine()
