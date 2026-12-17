from fastapi import APIRouter, Depends

from app.core.security import Principal
from app.dependencies import Services, get_principal, get_services
from app.schemas.patient import PatientCreate, PatientRead

router = APIRouter(prefix="/patients", tags=["patients"])


@router.post("", response_model=PatientRead, status_code=201)
def create_patient(body: PatientCreate, svc: Services = Depends(get_services), _: Principal = Depends(get_principal)):
    return svc.patients.create_patient(body)


@router.get("/{patient_id}", response_model=PatientRead)
def get_patient(patient_id: str, svc: Services = Depends(get_services), _: Principal = Depends(get_principal)):
    return svc.patients.get_patient(patient_id)
