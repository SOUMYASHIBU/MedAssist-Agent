from typing import Any

from fastapi import APIRouter, Depends

from app.core.security import Principal
from app.dependencies import AppResources, get_db, get_resources, require_admin
from app.governance.audit_chain import verify_chain
from app.governance.posture import build_posture
from sqlalchemy.orm import Session

router = APIRouter(prefix="/governance", tags=["governance"])


@router.get("/status")
def governance_status(res: AppResources = Depends(get_resources), _: Principal = Depends(require_admin)) -> dict[str, Any]:
    """Effective security/governance posture + configuration findings. Never returns secrets. Admin only."""
    return build_posture(res.settings, res.llm.name, res.llm.is_mock)


@router.get("/audit-chain/verify")
def audit_chain_verify(db: Session = Depends(get_db), _: Principal = Depends(require_admin)) -> dict[str, Any]:
    """Re-computes the audit hash chain. `head_hash` should be exported to write-once storage periodically. Admin only."""
    report = verify_chain(db)
    return {"valid": report.valid, "checked": report.checked, "unchained_legacy_rows": report.unchained_rows,
            "head_seq": report.head_seq, "head_hash": report.head_hash, "first_error": report.first_error}
