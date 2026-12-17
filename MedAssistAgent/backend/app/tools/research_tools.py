from app.schemas.evidence import Evidence
from app.schemas.patient import PatientContext


def build_base_query(question: str, ctx: PatientContext, max_terms: int = 40) -> str:
    """Deterministic keyword query: question + symptoms + abnormal lab names + active medication names."""
    terms = [question]
    terms += ctx.symptoms
    terms += [lab.test_name for lab in ctx.lab_results if lab.flag in ("low", "high")]
    terms += [m.name for m in ctx.medications if m.active]
    words = " ".join(terms).split()
    return " ".join(words[:max_terms])
