from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session
import time
from app.core.database import get_db

router = APIRouter()
start_time = time.time()


@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "AI Code Evaluator Backend",
        "uptime_seconds": round(time.time() - start_time, 2),
        "version": "1.0.0",
    }


@router.get("/ready")
def readiness_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection unavailable",
        )
    return {
        "status": "ready",
        "database": "connected",
        "uptime_seconds": round(time.time() - start_time, 2),
    }
