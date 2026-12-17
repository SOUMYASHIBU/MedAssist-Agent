import logging

from app.core.config import Settings
from app.core.exceptions import LLMError, RetrievalError
from app.governance import scanners
from app.integrations.base import ResearchIntegration
from app.llm.base import LLMProvider
from app.prompts.research import build_query_prompt
from app.schemas.clinical_case import ClinicalCase
from app.schemas.evidence import ResearchOutput
from app.schemas.patient import PatientContext
from app.tools.evidence_tools import dedupe_and_filter
from app.tools.research_tools import build_base_query

logger = logging.getLogger(__name__)


class ResearchAgent:
    """Builds a query, retrieves evidence, filters/ranks. Never fabricates citations; failures degrade to
    an empty evidence list + warning (the Validation Agent then flags the missing evidence)."""

    def __init__(self, llm: LLMProvider, source: ResearchIntegration, settings: Settings) -> None:
        self.llm, self.source, self.settings = llm, source, settings

    def run(self, case: ClinicalCase, ctx: PatientContext) -> ResearchOutput:
        warnings: list[str] = []
        base = build_base_query(case.clinical_question, ctx)
        query = base
        try:
            system, prompt = build_query_prompt(base)
            rewritten = self.llm.generate(prompt, system=system).strip()
            query = rewritten or base
        except LLMError:
            warnings.append("Query rewrite failed; deterministic query used.")
        try:
            items = self.source.search(query, self.settings.retrieval_top_k)
        except RetrievalError as exc:
            logger.error("retrieval failed", extra={"agent": "research"})
            return ResearchOutput(query=query, evidence=[], warnings=warnings + [f"Evidence retrieval failed: {exc.message}"])
        evidence = dedupe_and_filter(items, self.settings.retrieval_min_score)
        # Indirect prompt-injection defence: retrieved text is DATA, never instructions. Withhold instruction-like excerpts.
        safe = [e for e in evidence if not scanners.find_injection(f"{e.title or ''}\n{e.excerpt}")]
        if len(safe) != len(evidence):
            warnings.append(f"{len(evidence) - len(safe)} evidence item(s) withheld: instruction-like content detected in the source (possible prompt injection).")
            logger.warning("evidence withheld by injection scan", extra={"agent": "research"})
        evidence = safe
        if not evidence:
            warnings.append("No evidence found above the relevance threshold.")
        return ResearchOutput(query=query, evidence=evidence, warnings=warnings)
