
from fastapi import APIRouter

from app.api import (
    routes_audit,
    routes_cases,
    routes_evidence,
    routes_governance,
    routes_health,
    routes_patients,
    routes_reviews,
    routes_usage,
)

api_router = APIRouter()

for module in (
    routes_health,
    routes_patients,
    routes_cases,
    routes_reviews,
    routes_evidence,
    routes_audit,
    routes_usage,
    routes_governance,
):
    api_router.include_router(module.router)
