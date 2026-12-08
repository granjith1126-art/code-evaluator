from pydantic import BaseModel, Field, ConfigDict
from typing import Any, Dict, List, Literal, Optional
from datetime import datetime


class QuickEvaluationRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=100000)
    language: Literal["python"] = "python"
    stdin_data: str = Field(default="", max_length=32768)
    execution_args: List[str] = Field(default_factory=list, max_length=20)
    expected_output: Optional[str] = Field(default=None, max_length=32768)
    provider: Optional[str] = None


class QuickFixReEvaluateRequest(BaseModel):
    corrected_code: Optional[str] = Field(default=None, min_length=1, max_length=100000)


class QuickFinding(BaseModel):
    title: str
    severity: Literal["confirmed_error", "warning", "potential_issue", "improvement_suggestion"]
    category: str
    line_number: Optional[int] = None
    code_snippet: str = ""
    explanation: str
    why_it_happens: str = ""
    recommended_correction: str = ""


class CorrectionExplanation(BaseModel):
    original_line: Optional[int] = None
    corrected_section: str
    reason: str


class QuickScoreBreakdown(BaseModel):
    correctness_reliability: Optional[float] = None
    code_quality_readability: Optional[float] = None
    efficiency: Optional[float] = None
    security_best_practices: Optional[float] = None
    total_score: Optional[float] = None
    expected_output_checked: bool = False
    score_breakdown_note: str


class QuickEvaluationSummary(BaseModel):
    id: int
    language: str
    status: str
    syntax_status: str
    runtime_status: str
    sandbox_mode: str
    total_score: Optional[float] = None
    confirmed_errors_count: int
    warnings_count: int
    potential_issues_count: int
    correction_verified: bool
    provider: str
    model: str
    code_preview: str = ""
    created_at: datetime


class QuickEvaluationRead(BaseModel):
    id: int
    language: str
    code: str
    stdin_data: str
    execution_args: List[str]
    expected_output: Optional[str] = None
    status: str
    syntax_status: str
    runtime_status: str
    sandbox_mode: str
    isolation_level: str
    static_analysis_json: Dict[str, Any]
    execution_result_json: Dict[str, Any]
    ai_analysis_json: Dict[str, Any]
    score_breakdown_json: Dict[str, Any]
    total_score: Optional[float] = None
    confirmed_errors_count: int
    warnings_count: int
    potential_issues_count: int
    corrected_code: Optional[str] = None
    correction_explanations_json: List[Dict[str, Any]]
    correction_verified: bool
    correction_verification_json: Dict[str, Any]
    provider: str
    model: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
