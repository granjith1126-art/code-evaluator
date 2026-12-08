import json
import hashlib
from typing import Dict, Any, List, Tuple, Optional
from sqlalchemy.orm import Session
from app.models.entities import Submission, HumanReview, AIEvaluation

EXPORT_SCHEMA_FIELDS = [
    "submission_id",
    "problem_id",
    "problem_slug",
    "problem_title",
    "problem_statement",
    "difficulty",
    "programming_language",
    "candidate_solution",
    "deterministic_execution",
    "ai_evaluation",
    "human_review",
    "provenance",
    "provenance_hash",
]


class DatasetExporter:
    """
    Generates structured AI training and evaluation datasets with SHA-256 provenance hashing.
    Outputs in standard JSON and newline-delimited JSONL formats.
    """

    @staticmethod
    def compute_provenance_hash(record_data: Dict[str, Any]) -> str:
        payload = {k: v for k, v in record_data.items() if k != "provenance_hash"}
        serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def build_record_for_submission(
        self,
        submission: Submission,
        db: Session
    ) -> Tuple[Dict[str, Any], Optional[int], Optional[int]]:
        problem = submission.problem
        human_review = (
            db.query(HumanReview)
            .filter(HumanReview.submission_id == submission.id)
            .order_by(HumanReview.id.desc())
            .first()
        )
        ai_eval = db.query(AIEvaluation).filter(AIEvaluation.submission_id == submission.id).first()

        record: Dict[str, Any] = {
            "submission_id": submission.id,
            "problem_id": problem.id,
            "problem_slug": problem.slug,
            "problem_title": problem.title,
            "problem_statement": problem.description,
            "difficulty": problem.difficulty,
            "programming_language": submission.language,
            "candidate_solution": submission.code,
            "deterministic_execution": {
                "status": submission.status,
                "pass_rate": submission.pass_rate,
                "tests_passed": submission.tests_passed,
                "tests_total": submission.tests_total,
                "execution_time_ms": submission.execution_time_ms,
                "memory_usage_kb": submission.memory_usage_kb,
                "scores": {
                    "deterministic_score": submission.deterministic_score,
                    "functional_score": submission.functional_score,
                    "edge_cases_score": submission.edge_cases_score,
                    "quality_score": submission.quality_score,
                    "efficiency_score": submission.efficiency_score,
                    "total_score": submission.total_score,
                },
                "error_category": submission.error_category,
                "error_message": submission.error_message,
            },
            "ai_evaluation": {
                "available": bool(ai_eval),
                "provider": ai_eval.provider if ai_eval else None,
                "model": ai_eval.model if ai_eval else None,
                "overall_assessment": ai_eval.overall_assessment if ai_eval else None,
                "scores": {
                    "correctness": ai_eval.correctness_score,
                    "efficiency": ai_eval.efficiency_score,
                    "readability": ai_eval.readability_score,
                    "maintainability": ai_eval.maintainability_score,
                    "security": ai_eval.security_score,
                } if ai_eval else None,
                "bugs_identified": ai_eval.bugs_identified if ai_eval else [],
                "confidence": ai_eval.confidence if ai_eval else None,
            },
            "human_review": {
                "reviewed": bool(human_review),
                "reviewer_id": human_review.reviewer_id if human_review else None,
                "failure_category": human_review.failure_category if human_review else None,
                "human_authored_rationale": human_review.rationale if human_review else None,
                "scores": {
                    "correctness": human_review.correctness_score,
                    "efficiency": human_review.efficiency_score,
                    "readability": human_review.readability_score,
                    "maintainability": human_review.maintainability_score,
                    "security": human_review.security_score,
                } if human_review else None,
                "ambiguity_reported": human_review.ambiguity_reported if human_review else False,
                "rubric_id": human_review.rubric_id if human_review else None,
            },
            "provenance": {
                "created_at": submission.created_at.isoformat(),
                "data_source": "AI Code Evaluator Benchmark Suite",
                "contains_human_annotations": bool(human_review),
            },
        }

        record["provenance_hash"] = self.compute_provenance_hash(record)
        return (
            record,
            human_review.id if human_review else None,
            ai_eval.id if ai_eval else None,
        )

    def export_as_json(self, records: List[Dict[str, Any]]) -> str:
        return json.dumps(records, indent=2, ensure_ascii=False)

    def export_as_jsonl(self, records: List[Dict[str, Any]]) -> str:
        lines = [json.dumps(rec, ensure_ascii=False) for rec in records]
        return "\n".join(lines)


dataset_exporter = DatasetExporter()
