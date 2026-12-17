"""Evaluation hooks: cheap, deterministic quality metrics computed per workflow run.

Hook point for richer evaluation (groundedness/faithfulness scorers, Langfuse scores).
"""
from typing import Protocol

from app.schemas.evidence import Evidence
from app.schemas.reasoning import ReasoningResult
from app.schemas.response import QualityInfo


class EvaluationHook(Protocol):
    def evaluate(
        self, reasoning: ReasoningResult, evidence: list[Evidence], validation_passed: bool, mock_llm: bool
    ) -> QualityInfo: ...


class BasicEvaluator:
    def evaluate(
        self, reasoning: ReasoningResult, evidence: list[Evidence], validation_passed: bool, mock_llm: bool
    ) -> QualityInfo:
        # Only claims that rely on evidence need citations; patient-data findings are excluded.
        claims = [c for c in reasoning.key_findings + reasoning.observations + reasoning.considerations if c.basis != "patient_data"]
        cited = sum(1 for c in claims if c.evidence_ids)
        return QualityInfo(
            confidence=reasoning.confidence,
            evidence_count=len(evidence),
            citation_coverage=round(cited / len(claims), 3) if claims else 1.0,  # 1.0 = no claim required a citation
            top_retrieval_score=max((e.relevance_score for e in evidence), default=0.0),
            validation_passed=validation_passed,
            mock_llm=mock_llm,
        )
