from fastapi import APIRouter, Depends, Query

from app.core.exceptions import InputRejectedError
from app.core.security import Principal
from app.dependencies import AppResources, Services, get_principal, get_resources, get_services
from app.schemas.evidence import EvidenceIngestRequest, EvidenceIngestResponse, EvidenceSearchResponse

router = APIRouter(prefix="/evidence", tags=["evidence"])


@router.get("/search", response_model=EvidenceSearchResponse)
def search_evidence(q: str = Query(min_length=2, max_length=500), k: int = Query(5, ge=1, le=20),
                    svc: Services = Depends(get_services), _: Principal = Depends(get_principal)):
    return svc.evidence.search(q, k)


@router.post("/ingest", response_model=EvidenceIngestResponse)
def ingest_evidence(body: EvidenceIngestRequest, svc: Services = Depends(get_services),
                    res: AppResources = Depends(get_resources), _: Principal = Depends(get_principal)):
    if not body.documents and not body.use_default_corpus:
        raise InputRejectedError("Provide 'documents' and/or set use_default_corpus=true")
    total = EvidenceIngestResponse(documents_ingested=0, documents_skipped_duplicates=0, chunks_created=0, retrieval_note="")
    parts = []
    if body.documents:
        parts.append(svc.evidence.ingest_documents(body.documents))
    if body.use_default_corpus:
        parts.append(svc.evidence.ingest_directory(res.settings.data_dir / "medical_documents"))
    for p in parts:
        total.documents_ingested += p.documents_ingested
        total.documents_skipped_duplicates += p.documents_skipped_duplicates
        total.chunks_created += p.chunks_created
        total.documents_rejected_unsafe += p.documents_rejected_unsafe
        total.rejected_titles += p.rejected_titles
        total.retrieval_note = p.retrieval_note
    return total
