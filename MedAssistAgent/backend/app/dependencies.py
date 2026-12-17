"""Composition root: builds long-lived resources once, and per-request services around one DB session."""
from dataclasses import dataclass
from typing import Iterator, Optional

from fastapi import Depends, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.agents.communication_agent import CommunicationAgent
from app.agents.data_agent import DataAgent
from app.agents.domain_agent import DomainAgent
from app.agents.reasoning_agent import ReasoningAgent
from app.agents.research_agent import ResearchAgent
from app.agents.risk_agent import RiskAgent
from app.agents.supervisor_agent import SupervisorAgent
from app.agents.validation_agent import ValidationAgent
from app.core.config import Settings
from app.costing.pricing import PricingTable
from app.core.evaluation import BasicEvaluator
from app.core.observability import LoggingTracer, Tracer
from app.core.exceptions import AuthorizationError, MedAssistError
from app.core.security import AIGateway, Principal, RateLimiter, authenticate, authorize, api_key_header, is_admin_like
from app.database.repositories.audit_repo import AuditRepository, ReviewRepository
from app.database.repositories.case_repo import CaseRepository
from app.database.repositories.evidence_repo import EvidenceRepository
from app.database.repositories.patient_repo import PatientRepository
from app.database.repositories.usage_repo import UsageRepository
from app.governance.access_audit import AccessAuditor
from app.governance.redaction import build_sanitizer
from app.database.session import session_scope
from app.guardrails.input_guardrail import InputGuardrail
from app.guardrails.output_guardrail import OutputGuardrail
from app.integrations.base import DrugInformationIntegration, ImagingIntegration, ResearchIntegration
from app.integrations.drug.mock_drug import MockDrugIntegration
from app.integrations.imaging.mock_imaging import MockImagingIntegration
from app.integrations.research.local_source import LocalEvidenceSource
from app.llm.base import LLMProvider
from app.llm.instrumented import InstrumentedLLMProvider
from app.retrieval.embeddings import Embedder
from app.retrieval.reranker import KeywordOverlapReranker
from app.retrieval.retriever import Retriever
from app.retrieval.vector_store import build_vector_store
from app.services.audit_service import AuditService
from app.services.case_service import CaseService
from app.services.evidence_service import EvidenceService
from app.services.patient_service import PatientService
from app.services.review_service import ReviewService
from app.services.usage_service import UsageService
from app.workflows.graph import make_runner
from app.workflows.nodes import WorkflowDeps


@dataclass
class AppResources:
    """Process-wide, stateless-ish resources. Swap any of them in tests or for real adapters."""

    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    llm: LLMProvider
    embedder: Embedder
    tracer: Tracer
    drug: DrugInformationIntegration
    imaging: ImagingIntegration
    rate_limiter: RateLimiter
    run_rate_limiter: Optional[RateLimiter] = None  # stricter per-principal limit for POST .../run

    @staticmethod
    def default_integrations() -> tuple[DrugInformationIntegration, ImagingIntegration]:
        return MockDrugIntegration(), MockImagingIntegration()


@dataclass
class Services:
    patients: PatientService
    cases: CaseService
    evidence: EvidenceService
    reviews: ReviewService
    audit: AuditService
    usage: UsageService


def build_services(session: Session, res: AppResources, research_source: Optional[ResearchIntegration] = None) -> Services:
    s = res.settings
    audit = AuditService(AuditRepository(session, chain=s.audit_hash_chain))
    usage = UsageService(UsageRepository(session), audit, s, PricingTable.from_settings(s))
    # Every LLM call goes through: prompt sanitiser (PHI/secret redaction) -> budget guard -> provider -> usage metering.
    llm = InstrumentedLLMProvider(res.llm, observer=usage, sanitizer=build_sanitizer(s))
    patients = PatientService(PatientRepository(session))
    ev_repo = EvidenceRepository(session)
    store = build_vector_store(session, s)
    retriever = Retriever(store, res.embedder, ev_repo, KeywordOverlapReranker())
    evidence = EvidenceService(ev_repo, res.embedder, store, retriever)
    reviews = ReviewService(CaseRepository(session), ReviewRepository(session), audit)
    source = research_source or LocalEvidenceSource(retriever, s.retrieval_min_score)
    deps = WorkflowDeps(
        settings=s, tracer=res.tracer, audit=audit, evaluator=BasicEvaluator(), gateway=AIGateway(s, llm_is_external=not res.llm.is_mock),
        input_guardrail=InputGuardrail(), output_guardrail=OutputGuardrail(s.confidence_threshold),
        supervisor=SupervisorAgent(s), data_agent=DataAgent(patients, res.imaging),
        research_agent=ResearchAgent(llm, source, s), domain_agent=DomainAgent(),
        reasoning_agent=ReasoningAgent(llm), risk_agent=RiskAgent(res.drug, s.confidence_threshold),
        validation_agent=ValidationAgent(s), communication_agent=CommunicationAgent(llm), mock_llm=res.llm.is_mock, patients=patients,
    )
    cases = CaseService(CaseRepository(session), patients, audit, reviews, make_runner(deps), s.workflow_timeout_seconds)
    return Services(patients=patients, cases=cases, evidence=evidence, reviews=reviews, audit=audit, usage=usage)


# ---- FastAPI dependencies ---------------------------------------------------------------------
def get_resources(request: Request) -> AppResources:
    return request.app.state.resources


def get_db(res: AppResources = Depends(get_resources)) -> Iterator[Session]:
    yield from session_scope(res.session_factory)


def get_principal(
    request: Request,
    res: AppResources = Depends(get_resources),
    db: Session = Depends(get_db),  # same per-request session that get_services uses (FastAPI caches the dependency)
    api_key: Optional[str] = Depends(api_key_header),
) -> Principal:
    auditor = AccessAuditor(AuditService(AuditRepository(db, chain=res.settings.audit_hash_chain)), res.settings,
                            getattr(request.app.state, "denial_throttle", None))
    principal: Optional[Principal] = None
    try:
        res.rate_limiter.check(request.client.host if request.client else "unknown")
        principal = authenticate(request, res.settings)
        authorize(principal, request.url.path, request.method)
        if res.run_rate_limiter is not None and request.method == "POST" and request.url.path.rstrip("/").endswith("/run"):
            res.run_rate_limiter.check(principal.name)  # per-principal cap on LLM-spending runs
    except MedAssistError as exc:
        auditor.denied(request, exc, actor=principal.name if principal else "unauthenticated")
        raise
    auditor.granted(request, principal)
    return principal


def require_admin(principal: Principal = Depends(get_principal)) -> Principal:
    if not is_admin_like(principal):
        raise AuthorizationError("Administrator role required")
    return principal


def get_services(db: Session = Depends(get_db), res: AppResources = Depends(get_resources)) -> Services:
    return build_services(db, res)
