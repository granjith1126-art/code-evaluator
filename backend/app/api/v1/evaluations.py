import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.entities import Submission, Problem, AIEvaluation, SolutionComparison
from app.schemas.evaluation import (
    AIEvaluationRequest, AIEvaluationRead,
    SolutionComparisonRequest, SolutionComparisonRead,
    HumanOverrideRequest,
)
from app.schemas.common import PaginatedResponse
from app.providers.factory import ai_provider_factory
from app.api.v1.auth import require_mutation_user

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/evaluations/ai", response_model=AIEvaluationRead)
def evaluate_submission_with_ai(
    eval_req: AIEvaluationRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_mutation_user),
):
    submission = db.query(Submission).filter(Submission.id == eval_req.submission_id).first()
    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")

    problem = submission.problem

    existing = db.query(AIEvaluation).filter(AIEvaluation.submission_id == submission.id).first()
    if existing and not eval_req.force_refresh:
        return existing

    provider, resolved_name, is_fallback, fallback_reason = ai_provider_factory.resolve_provider(eval_req.provider)

    # Provide only non-hidden diagnostics to AI prompt
    safe_error_msg = submission.error_message
    if any(tr.is_hidden and not tr.passed for tr in submission.test_results):
        if submission.tests_passed == sum(1 for tr in submission.test_results if not tr.is_hidden and tr.passed):
            safe_error_msg = "Public tests passed; one or more hidden boundary/edge test cases failed."

    test_summary = {
        "status": submission.status,
        "tests_passed": submission.tests_passed,
        "tests_total": submission.tests_total,
        "pass_rate": submission.pass_rate,
        "execution_time_ms": submission.execution_time_ms,
        "deterministic_score": submission.deterministic_score,
        "error_category": submission.error_category,
        "error_message": safe_error_msg,
    }

    fallback_notes = []
    if is_fallback and fallback_reason:
        requested_label = (eval_req.provider or "default").lower()
        fallback_notes.append(f"Requested provider '{requested_label}' unavailable ({fallback_reason}); used '{resolved_name}'.")

    try:
        report = provider.evaluate_code(
            problem_title=problem.title,
            problem_description=problem.description,
            code=submission.code,
            test_summary=test_summary,
        )
    except Exception as exc:
        logger.warning("AI evaluation failed for provider '%s': %s", resolved_name, type(exc).__name__)
        fallback_provider = ai_provider_factory.get_provider("mock")
        report = fallback_provider.evaluate_code(
            problem_title=problem.title,
            problem_description=problem.description,
            code=submission.code,
            test_summary=test_summary,
        )
        fallback_notes.append(f"Provider '{resolved_name}' call failed ({type(exc).__name__}); used 'mock'.")

    assessment_text = report.get("overall_assessment", "")
    if fallback_notes:
        assessment_text = f"[Fallback Notice: {' '.join(fallback_notes)}] " + assessment_text

    if existing:
        existing.provider = report.get("provider", resolved_name)
        existing.model = report.get("model", "unknown")
        existing.overall_assessment = assessment_text
        existing.correctness_score = report.get("correctness_score", 0.0)
        existing.efficiency_score = report.get("efficiency_score", 0.0)
        existing.readability_score = report.get("readability_score", 0.0)
        existing.maintainability_score = report.get("maintainability_score", 0.0)
        existing.security_score = report.get("security_score", 0.0)
        existing.robustness_score = report.get("robustness_score", 0.0)
        existing.edge_cases_score = report.get("edge_cases_score", 0.0)
        existing.instruction_following_score = report.get("instruction_following_score", 0.0)
        existing.bugs_identified = report.get("bugs_identified", [])
        existing.optimization_suggestions = report.get("optimization_suggestions", [])
        existing.confidence = report.get("confidence", 1.0)
        existing.raw_response = report.get("raw_response", "")
        db.commit()
        db.refresh(existing)
        return existing

    ai_eval = AIEvaluation(
        submission_id=submission.id,
        provider=report.get("provider", resolved_name),
        model=report.get("model", "unknown"),
        overall_assessment=assessment_text,
        correctness_score=report.get("correctness_score", 0.0),
        efficiency_score=report.get("efficiency_score", 0.0),
        readability_score=report.get("readability_score", 0.0),
        maintainability_score=report.get("maintainability_score", 0.0),
        security_score=report.get("security_score", 0.0),
        robustness_score=report.get("robustness_score", 0.0),
        edge_cases_score=report.get("edge_cases_score", 0.0),
        instruction_following_score=report.get("instruction_following_score", 0.0),
        bugs_identified=report.get("bugs_identified", []),
        optimization_suggestions=report.get("optimization_suggestions", []),
        confidence=report.get("confidence", 1.0),
        raw_response=report.get("raw_response", ""),
    )
    db.add(ai_eval)
    db.commit()
    db.refresh(ai_eval)
    return ai_eval


@router.get("/evaluations/ai/{submission_id}", response_model=AIEvaluationRead)
def get_ai_evaluation(submission_id: int, db: Session = Depends(get_db)):
    ai_eval = db.query(AIEvaluation).filter(AIEvaluation.submission_id == submission_id).first()
    if not ai_eval:
        raise HTTPException(status_code=404, detail="AI evaluation not found for this submission.")
    return ai_eval


@router.get("/evaluations/compare", response_model=PaginatedResponse)
def list_solution_comparisons(
    problem_id: Optional[int] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(SolutionComparison)
    if problem_id is not None:
        query = query.filter(SolutionComparison.problem_id == problem_id)
    total = query.count()
    items = (
        query.order_by(SolutionComparison.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    summaries = [SolutionComparisonRead.model_validate(c) for c in items]
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    return PaginatedResponse(
        items=summaries,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/evaluations/compare", response_model=SolutionComparisonRead)
def compare_solutions(
    comp_req: SolutionComparisonRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_mutation_user),
):
    sub_a = db.query(Submission).filter(Submission.id == comp_req.submission_a_id).first()
    sub_b = db.query(Submission).filter(Submission.id == comp_req.submission_b_id).first()
    if not sub_a or not sub_b:
        raise HTTPException(status_code=404, detail="One or both submissions not found")

    problem = db.query(Problem).filter(Problem.id == comp_req.problem_id).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")

    provider, resolved_name, is_fallback, fallback_reason = ai_provider_factory.resolve_provider(comp_req.provider)

    metrics_a = {
        "pass_rate": sub_a.pass_rate,
        "total_score": sub_a.total_score,
        "execution_time_ms": sub_a.execution_time_ms,
        "status": sub_a.status,
    }
    metrics_b = {
        "pass_rate": sub_b.pass_rate,
        "total_score": sub_b.total_score,
        "execution_time_ms": sub_b.execution_time_ms,
        "status": sub_b.status,
    }

    fallback_notes = []
    if is_fallback and fallback_reason:
        requested_label = (comp_req.provider or "default").lower()
        fallback_notes.append(f"Requested provider '{requested_label}' unavailable ({fallback_reason}); used '{resolved_name}'.")

    try:
        res = provider.compare_solutions(
            problem_title=problem.title,
            problem_description=problem.description,
            solution_a=sub_a.code,
            solution_b=sub_b.code,
            metrics_a=metrics_a,
            metrics_b=metrics_b,
        )
    except Exception as exc:
        logger.warning("Pairwise comparison failed for provider '%s': %s", resolved_name, type(exc).__name__)
        fallback_provider = ai_provider_factory.get_provider("mock")
        res = fallback_provider.compare_solutions(
            problem_title=problem.title,
            problem_description=problem.description,
            solution_a=sub_a.code,
            solution_b=sub_b.code,
            metrics_a=metrics_a,
            metrics_b=metrics_b,
        )
        fallback_notes.append(f"Provider '{resolved_name}' call failed ({type(exc).__name__}); used 'mock'.")

    justification = res.get("written_justification", "")
    if fallback_notes:
        justification = f"[Fallback Notice: {' '.join(fallback_notes)}] " + justification

    comp = SolutionComparison(
        problem_id=problem.id,
        submission_a_id=sub_a.id,
        submission_b_id=sub_b.id,
        provider=res.get("provider", resolved_name),
        model=res.get("model", "unknown"),
        preferred_solution=res.get("preferred_solution", "tie"),
        functional_comparison=res.get("functional_comparison", ""),
        efficiency_comparison=res.get("efficiency_comparison", ""),
        readability_comparison=res.get("readability_comparison", ""),
        edge_case_comparison=res.get("edge_case_comparison", ""),
        written_justification=justification,
        confidence=res.get("confidence", 1.0),
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)
    return comp


@router.post("/evaluations/compare/{comparison_id}/override", response_model=SolutionComparisonRead)
def override_solution_comparison(
    comparison_id: int,
    override_req: HumanOverrideRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_mutation_user),
):
    comp = db.query(SolutionComparison).filter(SolutionComparison.id == comparison_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Comparison record not found")

    comp.human_override_preferred = override_req.human_override_preferred
    comp.human_override_reason = override_req.human_override_reason
    db.commit()
    db.refresh(comp)
    return comp
