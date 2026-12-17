from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.security import Principal
from app.dependencies import Services, get_services, require_admin
from app.schemas.response import AuditRecord

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/{case_id}", response_model=list[AuditRecord])
def get_audit_trail(
    case_id: UUID,
    svc: Services = Depends(get_services),
    _: Principal = Depends(require_admin),
):
    """Retrieve audit history for a case. Admin access only."""
    return svc.audit.trail(case_id)
