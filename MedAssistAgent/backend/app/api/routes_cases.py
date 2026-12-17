from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.exceptions import AIDisabledError
from app.core.security import Principal
from app.dependencies import AppResources, Services, get_principal, get_resources, get_services
from app.schemas.clinical_case import ClinicalCase, ClinicalCaseCreate
from app.schemas.response import CaseResultResponse

router = APIRouter(prefix="/clinical-cases", tags=["clinical cases"])


@router.post("", response_model=ClinicalCase, status_code=201)
def create_case(body: ClinicalCaseCreate, svc: Services = Depends(get_services), _: Principal = Depends(get_principal)):
    return svc.cases.create_case(body)


@router.get("/{case_id}", response_model=ClinicalCase)
def get_case(case_id: UUID, svc: Services = Depends(get_services), _: Principal = Depends(get_principal)):
    return svc.cases.get_case(case_id)


@router.post("/{case_id}/run", response_model=CaseResultResponse)
def run_case(case_id: UUID, svc: Services = Depends(get_services), res: AppResources = Depends(get_resources),
             principal: Principal = Depends(get_principal)):
    """Runs the full workflow synchronously and returns the outcome (response awaiting review, escalation, or rejection)."""
    if not res.settings.ai_runs_enabled:  # governance kill switch: refuse before any state changes
        svc.audit.record("ai_run_refused", case_id, actor=principal.name, details={"reason": "AI_RUNS_ENABLED=false"})
        raise AIDisabledError("AI processing is disabled by policy (AI_RUNS_ENABLED=false)")
    return svc.cases.run_case(case_id)


@router.get("/{case_id}/result", response_model=CaseResultResponse)
def get_result(case_id: UUID, svc: Services = Depends(get_services), _: Principal = Depends(get_principal)):
    return svc.cases.get_result(case_id)
