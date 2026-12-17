from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.dependencies import AppResources, get_db, get_resources

router = APIRouter(tags=["health"])


@router.get("/")
def root(res: AppResources = Depends(get_resources)) -> dict:
    return {"service": "MedAssist backend", "status": "ok", "docs": "/docs",
            "notice": "Clinical decision-support PROTOTYPE on synthetic data. Not a medical device.",
            "llm_provider": res.llm.name}


@router.get("/health")
def health(db: Session = Depends(get_db), res: AppResources = Depends(get_resources)) -> dict:
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        database = "unavailable"
    return {"status": "ok" if database == "ok" else "degraded", "database": database,
            "llm_provider": res.llm.name, "llm_is_mock": res.llm.is_mock, "vector_store": res.settings.vector_store}
