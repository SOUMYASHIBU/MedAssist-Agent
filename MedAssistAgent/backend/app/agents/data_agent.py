"""Data Agent: assemble structured patient context + report gaps. NO clinical interpretation."""
from app.integrations.base import ImagingIntegration
from app.schemas.clinical_case import ClinicalCase
from app.schemas.patient import PatientContext
from app.services.patient_service import PatientService
from app.tools import patient_tools


class DataAgent:
    def __init__(self, patients: PatientService, imaging: ImagingIntegration) -> None:
        self.patients, self.imaging = patients, imaging

    def run(self, case: ClinicalCase) -> PatientContext:
        patient = self.patients.get_patient(case.patient_id)  # raises NotFoundError
        history = list(dict.fromkeys(patient.medical_history + case.medical_history))
        allergies = list(dict.fromkeys(patient.allergies + case.allergies))
        meds = patient_tools.merge_medications(patient.medications, case.medications)
        labs = patient_tools.merge_labs(patient.lab_results, case.lab_results)
        return PatientContext(
            patient_id=patient.patient_id, age=case.age, gender=case.gender, symptoms=case.symptoms,
            medical_history=history, medications=meds, allergies=allergies, lab_results=labs,
            imaging_studies=self.imaging.list_studies(patient.patient_id),
            data_quality_issues=patient_tools.find_data_quality_issues(case, patient, meds, labs),
            missing_information=patient_tools.find_missing_information(history, meds, allergies, labs),
        )
