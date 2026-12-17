from app.integrations.base import DrugCheckResult, DrugInformationIntegration
from app.schemas.patient import Medication


class MockDrugIntegration(DrugInformationIntegration):
    """No drug database is configured: reports that NO screening was performed (never 'no interactions')."""

    name = "mock-drug"

    def check_interactions(self, medications: list[Medication]) -> DrugCheckResult:
        return DrugCheckResult(performed=False, note="No drug-information source configured; interaction screening NOT performed.")
