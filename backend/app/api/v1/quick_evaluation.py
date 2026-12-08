import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.models.entities import QuickEvaluation
from app.schemas.quick_evaluation import (
    QuickEvaluationRequest,
    QuickEvaluationRead,
    QuickEvaluationSummary,
    QuickFixReEvaluateRequest,
)
from app.schemas.common import PaginatedResponse
from app.evaluators.static_analyzer import static_analyzer
from app.evaluators.quick_scoring import quick_scoring_engine
from app.sandbox.runner import sandbox_manager
from app.providers.factory import ai_provider_factory
from app.api.v1.auth import require_mutation_user

logger = logging.getLogger(__name__)
router = APIRouter()


def _verify_corrected_code(
    corrected_code: Optional[str],
    original_code: str,
    stdin_data: str,
    execution_args: List[str],
    expected_output: Optional[str],
) -> tuple[bool, Dict[str, Any]]:
    if not corrected_code or not corrected_code.strip():
        return False, {"attempted": False, "reason": "No corrected code was generated."}

    if corrected_code.strip() == original_code.strip():
        return False, {"attempted": False, "reason": "Suggested code matches original source identically."}

    fix_static = static_analyzer.analyze(corrected_code)
    if not fix_static.get("syntax_valid"):
        return False, {
            "attempted": True,
            "verified": False,
            "syntax_valid": False,
            "status": "Syntax Error",
            "error_message": fix_static.get("syntax_error"),
            "stdout": "",
            "stderr": fix_static.get("syntax_error") or "",
            "exit_code": 1,
            "execution_time_ms": 0.0,
            "memory_usage_kb": 0.0,
            "sandbox_mode": sandbox_manager.get_effective_status()["sandbox_mode"],
        }

    sandbox = sandbox_manager.get_sandbox()
    fix_run = sandbox.execute(
        code=corrected_code,
        test_cases=[],
        timeout_seconds=float(settings.SANDBOX_TIMEOUT_SECONDS),
        memory_limit_mb=int(settings.SANDBOX_MAX_MEMORY_MB),
        quick_mode=True,
        stdin_data=stdin_data,
        execution_args=execution_args,
        expected_output=expected_output,
    )

    confirmed_static_remaining = int(fix_static.get("counts", {}).get("confirmed_error", 0))
    verified = (
        fix_run.status == "Accepted"
        and fix_run.exit_code == 0
        and confirmed_static_remaining == 0
    )

    return verified, {
        "attempted": True,
        "verified": verified,
        "syntax_valid": True,
        "status": fix_run.status,
        "exit_code": fix_run.exit_code,
        "stdout": fix_run.stdout,
        "stderr": fix_run.stderr,
        "execution_time_ms": fix_run.execution_time_ms,
        "memory_usage_kb": fix_run.memory_usage_kb,
        "error_category": fix_run.error_category,
        "error_message": fix_run.error_message,
        "error_line": fix_run.error_line,
        "expected_output_matched": fix_run.expected_output_matched,
        "confirmed_static_errors_remaining": confirmed_static_remaining,
        "sandbox_mode": fix_run.sandbox_mode,
    }


def _merge_findings(static_findings: List[Dict[str, Any]], ai_findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    merged: List[Dict[str, Any]] = []
    for item in static_findings + ai_findings:
        key = (
            item.get("line_number"),
            item.get("category"),
            (item.get("title") or "").lower()[:60],
        )
        if key not in seen:
            seen.add(key)
            merged.append(item)
    return merged


@router.get("/quick-evaluation/languages")
def list_supported_languages():
    return {
        "languages": [
            {
                "id": "python",
                "name": "Python 3.12",
                "monaco_language": "python",
                "file_extensions": [".py"],
                "static_analysis": True,
                "sandbox_execution": True,
                "ai_fix_verification": True,
            }
        ]
    }


@router.post("/quick-evaluation/evaluate", response_model=QuickEvaluationRead, status_code=status.HTTP_201_CREATED)
def run_quick_evaluation(
    req: QuickEvaluationRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_mutation_user),
):
    # Layer 1: Deterministic Static Analysis
    static_res = static_analyzer.analyze(req.code)

    # Layer 2: Isolated Sandbox Runtime Execution
    sandbox_info = sandbox_manager.get_effective_status()
    sandbox = sandbox_manager.get_sandbox()
    run_res = sandbox.execute(
        code=req.code,
        test_cases=[],
        timeout_seconds=float(settings.SANDBOX_TIMEOUT_SECONDS),
        memory_limit_mb=int(settings.SANDBOX_MAX_MEMORY_MB),
        quick_mode=True,
        stdin_data=req.stdin_data,
        execution_args=req.execution_args,
        expected_output=req.expected_output,
    )
    runtime_dict = run_res.to_dict()

    # Layer 3: AI Code Analysis (never invents runtime output or overrides deterministic findings)
    provider, resolved_name, is_fallback, fallback_reason = ai_provider_factory.resolve_provider(req.provider)
    fallback_notes: List[str] = []
    if is_fallback and fallback_reason:
        req_label = (req.provider or "default").lower()
        fallback_notes.append(f"Requested provider '{req_label}' unavailable ({fallback_reason}); used '{resolved_name}'.")

    try:
        ai_res = provider.analyze_quick_code(
            language=req.language,
            code=req.code,
            static_analysis=static_res,
            runtime_result=runtime_dict,
            stdin_data=req.stdin_data,
            expected_output=req.expected_output,
        )
    except Exception as exc:
        logger.warning("Quick AI analysis failed for provider '%s': %s", resolved_name, type(exc).__name__)
        fallback_provider = ai_provider_factory.get_provider("mock")
        ai_res = fallback_provider.analyze_quick_code(
            language=req.language,
            code=req.code,
            static_analysis=static_res,
            runtime_result=runtime_dict,
            stdin_data=req.stdin_data,
            expected_output=req.expected_output,
        )
        fallback_notes.append(f"Provider '{resolved_name}' call failed ({type(exc).__name__}); used 'mock'.")

    if fallback_notes:
        ai_res["fallback_notice"] = " ".join(fallback_notes)
        ai_res["overall_assessment"] = f"[Fallback Notice: {ai_res['fallback_notice']}] " + ai_res.get("overall_assessment", "")
    else:
        ai_res["fallback_notice"] = None

    # Merge deterministic static findings with AI findings without duplicates
    merged_findings = _merge_findings(static_res.get("findings", []), ai_res.get("findings", []))
    ai_res["merged_findings"] = merged_findings

    confirmed_cnt = sum(1 for f in merged_findings if f.get("severity") == "confirmed_error")
    warn_cnt = sum(1 for f in merged_findings if f.get("severity") == "warning")
    pot_cnt = sum(1 for f in merged_findings if f.get("severity") == "potential_issue")

    # Auto-Verify AI Suggested Fix in the exact same sandbox (never claim verified unless executed!)
    corrected_code = ai_res.get("corrected_code")
    fix_verified, fix_verification_res = _verify_corrected_code(
        corrected_code=corrected_code,
        original_code=req.code,
        stdin_data=req.stdin_data,
        execution_args=req.execution_args,
        expected_output=req.expected_output,
    )

    # Independent Quick Evaluation Scoring Model (40 / 25 / 20 / 15)
    score_breakdown = quick_scoring_engine.calculate(
        static_analysis=static_res,
        runtime_result=runtime_dict,
        ai_analysis=ai_res,
        expected_output=req.expected_output,
        timeout_seconds=float(settings.SANDBOX_TIMEOUT_SECONDS),
    )

    syntax_status = "Valid" if static_res.get("syntax_valid") else "Syntax Error"
    overall_status = (
        "Syntax Error" if not static_res.get("syntax_valid")
        else run_res.status if run_res.status != "Accepted"
        else "Completed"
    )

    record = QuickEvaluation(
        user_id=current_user.id if current_user else None,
        language=req.language,
        code=req.code,
        stdin_data=req.stdin_data,
        execution_args=req.execution_args,
        expected_output=req.expected_output,
        status=overall_status,
        syntax_status=syntax_status,
        runtime_status=run_res.status,
        sandbox_mode=run_res.sandbox_mode,
        isolation_level=sandbox_info["isolation_level"],
        static_analysis_json=static_res,
        execution_result_json=runtime_dict,
        ai_analysis_json=ai_res,
        score_breakdown_json=score_breakdown,
        total_score=score_breakdown.get("total_score"),
        confirmed_errors_count=confirmed_cnt,
        warnings_count=warn_cnt,
        potential_issues_count=pot_cnt,
        corrected_code=corrected_code,
        correction_explanations_json=ai_res.get("correction_explanations", []),
        correction_verified=fix_verified,
        correction_verification_json=fix_verification_res,
        provider=ai_res.get("provider", resolved_name),
        model=ai_res.get("model", "unknown"),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.post("/quick-evaluation/{evaluation_id}/re-evaluate-fix", response_model=QuickEvaluationRead)
def re_evaluate_corrected_code(
    evaluation_id: int,
    req: QuickFixReEvaluateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_mutation_user),
):
    record = db.query(QuickEvaluation).filter(QuickEvaluation.id == evaluation_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Quick evaluation not found")

    candidate_fix = req.corrected_code if req.corrected_code is not None else record.corrected_code
    if not candidate_fix:
        raise HTTPException(status_code=400, detail="No corrected code available to verify.")

    fix_verified, fix_verification_res = _verify_corrected_code(
        corrected_code=candidate_fix,
        original_code=record.code,
        stdin_data=record.stdin_data,
        execution_args=record.execution_args or [],
        expected_output=record.expected_output,
    )

    record.corrected_code = candidate_fix
    record.correction_verified = fix_verified
    record.correction_verification_json = fix_verification_res
    db.commit()
    db.refresh(record)
    return record


@router.get("/quick-evaluation/history", response_model=PaginatedResponse)
def list_quick_evaluation_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(QuickEvaluation)
    total = query.count()
    items = (
        query.order_by(QuickEvaluation.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    summaries = [
        QuickEvaluationSummary(
            id=item.id,
            language=item.language,
            status=item.status,
            syntax_status=item.syntax_status,
            runtime_status=item.runtime_status,
            sandbox_mode=item.sandbox_mode,
            total_score=item.total_score,
            confirmed_errors_count=item.confirmed_errors_count,
            warnings_count=item.warnings_count,
            potential_issues_count=item.potential_issues_count,
            correction_verified=item.correction_verified,
            provider=item.provider,
            model=item.model,
            code_preview=(item.code or "").splitlines()[0][:80] if item.code else "",
            created_at=item.created_at,
        )
        for item in items
    ]
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    return PaginatedResponse(
        items=summaries,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/quick-evaluation/{evaluation_id}", response_model=QuickEvaluationRead)
def get_quick_evaluation(evaluation_id: int, db: Session = Depends(get_db)):
    record = db.query(QuickEvaluation).filter(QuickEvaluation.id == evaluation_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Quick evaluation not found")
    return record


@router.delete("/quick-evaluation/{evaluation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quick_evaluation(
    evaluation_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_mutation_user),
):
    record = db.query(QuickEvaluation).filter(QuickEvaluation.id == evaluation_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Quick evaluation not found")
    db.delete(record)
    db.commit()
    return None
