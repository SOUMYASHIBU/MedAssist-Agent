from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.security import Principal
from app.dependencies import Services, get_principal, get_services
from app.schemas.response import HumanReview, HumanReviewCreate

router = APIRouter(prefix="/reviews", tags=["human review"])


@router.post("/{case_id}", response_model=HumanReview, status_code=201)
def submit_review(case_id: UUID, body: HumanReviewCreate, svc: Services = Depends(get_services), principal: Principal = Depends(get_principal)):
    # Never trust a reviewer identity supplied in the request body.
    authenticated_review = body.model_copy(update={"reviewer": principal.name})
    return svc.reviews.submit(case_id, authenticated_review)


@router.get("/{case_id}", response_model=list[HumanReview])
def list_reviews(case_id: UUID, svc: Services = Depends(get_services), _: Principal = Depends(get_principal)):
    return svc.reviews.list_reviews(case_id)
