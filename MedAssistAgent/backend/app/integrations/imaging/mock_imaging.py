from app.integrations.base import ImagingIntegration


class MockImagingIntegration(ImagingIntegration):
    name = "mock-imaging"

    def list_studies(self, patient_id: str) -> list[str]:
        return []
