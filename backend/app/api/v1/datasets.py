from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.entities import Dataset, DatasetRecord, Submission
from app.schemas.dataset import DatasetCreate, DatasetRead, DatasetExportPreview
from app.schemas.common import PaginatedResponse
from app.exporters.dataset_exporter import dataset_exporter, EXPORT_SCHEMA_FIELDS
from app.api.v1.auth import require_mutation_user

router = APIRouter()


@router.get("/datasets", response_model=PaginatedResponse)
def list_datasets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(Dataset)
    total = query.count()
    items = query.order_by(Dataset.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    summaries = [DatasetRead.model_validate(d) for d in items]
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1

    return PaginatedResponse(
        items=summaries,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/datasets", response_model=DatasetRead, status_code=status.HTTP_201_CREATED)
def create_dataset(
    dataset_in: DatasetCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_mutation_user),
):
    query = db.query(Submission)
    filters = dataset_in.filters or {}

    if "min_score" in filters and filters["min_score"] not in (None, ""):
        try:
            min_score_val = float(filters["min_score"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid 'min_score' filter value.")
        query = query.filter(Submission.total_score >= min_score_val)

    if "status" in filters and filters["status"]:
        query = query.filter(Submission.status == str(filters["status"]))

    if "problem_id" in filters and filters["problem_id"]:
        try:
            prob_id = int(filters["problem_id"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid 'problem_id' filter value.")
        query = query.filter(Submission.problem_id == prob_id)

    submissions = query.order_by(Submission.id.asc()).all()

    dataset = Dataset(
        name=dataset_in.name,
        description=dataset_in.description,
        version=dataset_in.version,
        record_count=len(submissions),
        metadata_json=filters,
    )
    db.add(dataset)
    db.flush()

    for sub in submissions:
        rec_json, review_id, ai_eval_id = dataset_exporter.build_record_for_submission(sub, db)
        d_record = DatasetRecord(
            dataset_id=dataset.id,
            submission_id=sub.id,
            human_review_id=review_id,
            ai_evaluation_id=ai_eval_id,
            record_json=rec_json,
            provenance_hash=rec_json["provenance_hash"],
        )
        db.add(d_record)

    db.commit()
    db.refresh(dataset)
    return dataset


@router.get("/datasets/{dataset_id}/preview", response_model=DatasetExportPreview)
def preview_dataset_export(dataset_id: int, db: Session = Depends(get_db)):
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    records = (
        db.query(DatasetRecord)
        .filter(DatasetRecord.dataset_id == dataset.id)
        .order_by(DatasetRecord.id.asc())
        .limit(5)
        .all()
    )
    sample_records = [r.record_json for r in records]

    return DatasetExportPreview(
        dataset_id=dataset.id,
        total_records=dataset.record_count,
        sample_records=sample_records,
        schema_fields=EXPORT_SCHEMA_FIELDS,
        format="jsonl",
    )


@router.get("/datasets/{dataset_id}/export")
def export_dataset_file(
    dataset_id: int,
    format: str = Query("jsonl", pattern="^(json|jsonl)$"),
    db: Session = Depends(get_db),
):
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    records = (
        db.query(DatasetRecord)
        .filter(DatasetRecord.dataset_id == dataset.id)
        .order_by(DatasetRecord.id.asc())
        .all()
    )
    record_dicts = [r.record_json for r in records]

    if format == "json":
        content = dataset_exporter.export_as_json(record_dicts)
        media_type = "application/json; charset=utf-8"
        filename = f"dataset_{dataset.id}_v{dataset.version}.json"
    else:
        content = dataset_exporter.export_as_jsonl(record_dicts)
        media_type = "application/x-ndjson; charset=utf-8"
        filename = f"dataset_{dataset.id}_v{dataset.version}.jsonl"

    return Response(
        content=content.encode("utf-8"),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_mutation_user),
):
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    db.delete(dataset)
    db.commit()
    return None
