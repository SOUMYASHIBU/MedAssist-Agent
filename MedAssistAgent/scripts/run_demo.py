"""Run every sample case through the full workflow IN-PROCESS (no HTTP server needed)
and print a compact summary. Requires migrated + seeded DB and ingested documents."""
import json

import _bootstrap  # noqa: F401
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.observability import NoopTracer
from app.core.security import RateLimiter
from app.database.session import build_engine, build_session_factory
from app.dependencies import AppResources, build_services
from app.llm.factory import build_llm_provider
from app.retrieval.embeddings import build_embedder
from app.schemas.clinical_case import ClinicalCaseCreate


def main() -> None:
    settings = get_settings()
    configure_logging("WARNING")
    engine = build_engine(settings.database_url)
    factory = build_session_factory(engine)
    drug, imaging = AppResources.default_integrations()
    res = AppResources(settings, engine, factory, build_llm_provider(settings), build_embedder(settings), NoopTracer(), drug, imaging, RateLimiter(0))
    svc = build_services(factory(), res)
    for path in sorted((settings.data_dir / "sample_cases").glob("*.json")):
        case = svc.cases.create_case(ClinicalCaseCreate(**json.loads(path.read_text())))
        out = svc.cases.run_case(case.case_id).outcome
        print(f"\n=== {path.stem}  case_id={case.case_id}  status={out.workflow_status}")
        if out.response:
            r = out.response
            print(f"risk={r.risk_level}  evidence={len(r.evidence)}  recommendations={len(r.recommendations)}  confidence={r.quality.confidence}")
            print("summary:", r.case_summary)
            for e in r.evidence[:3]:
                print(f"  evidence: [{e.label}] {e.title} (score {e.relevance_score})")
        if out.escalation:
            print("escalation:", out.escalation.reason, out.escalation.issues)
        print("warnings:", len(out.warnings))


if __name__ == "__main__":
    main()
