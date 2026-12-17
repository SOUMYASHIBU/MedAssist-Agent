"""MedAssist Streamlit frontend (prototype). Talks to the backend over HTTP only.

Run:  streamlit run frontend/medassist_ui.py      (backend must be running; default http://localhost:8000)
"""
import json
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from api_client import ApiError, MedAssistClient  # noqa: E402
from payload import build_case_payload, build_review_payload, format_validation_errors  # noqa: E402
from render import disclaimer_banner, render_outcome, render_review  # noqa: E402

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "data" / "sample_cases"
GENDERS = ["male", "female", "other", "unknown"]
MED_COLUMNS = ["name", "dose", "frequency", "active"]
LAB_COLUMNS = ["test_name", "value", "unit", "reference_low", "reference_high", "collected_at"]

st.set_page_config(page_title="MedAssist", page_icon="🩺", layout="wide")


# ---- helpers -------------------------------------------------------------------------------
def get_client() -> MedAssistClient:
    if "client_override" in st.session_state:  # tests inject a stub/real client here
        return st.session_state["client_override"]
    return MedAssistClient(st.session_state.get("base_url", "http://127.0.0.1:8001"), st.session_state.get("api_key", ""))


def show_error(exc: ApiError) -> None:
    st.error(str(exc))
    for line in format_validation_errors(exc.details):
        st.markdown(f"- {line}")
    if exc.request_id:
        st.caption(f"request id: {exc.request_id}")


def load_samples() -> dict[str, dict]:
    if not SAMPLES_DIR.is_dir():
        return {}
    return {p.stem: json.loads(p.read_text()) for p in sorted(SAMPLES_DIR.glob("*.json"))}


def apply_sample(name: str) -> None:
    sample = load_samples()[name]
    st.session_state.update(nc_patient=sample["patient_id"], nc_age=sample["age"], nc_gender=sample["gender"],
                            nc_symptoms="\n".join(sample["symptoms"]), nc_question=sample["clinical_question"],
                            nc_context=sample.get("additional_context", ""))


# ---- sidebar -------------------------------------------------------------------------------
st.session_state.setdefault("base_url", os.environ.get("MEDASSIST_API_URL", "http://127.0.0.1:8001"))
st.sidebar.title("🩺 MedAssist")
page = st.sidebar.radio("Navigate", ["New case", "Case result & review", "Evidence search", "Patients"])
st.sidebar.divider()
st.sidebar.text_input("Backend URL", key="base_url")
st.sidebar.text_input("API key (if enabled)", key="api_key", type="password")
if st.sidebar.button("Check backend"):
    try:
        h = get_client().health()
        st.sidebar.success(f"{h['status']} | db: {h['database']} | LLM: {h['llm_provider']}" + (" (mock)" if h["llm_is_mock"] else ""))
    except ApiError as exc:
        st.sidebar.error(str(exc))

st.title("MedAssist - Clinical Decision Support")
st.caption("From fragmented data → to evidence → to intelligent recommendations → with human oversight.")
disclaimer_banner()


# ---- pages ---------------------------------------------------------------------------------

def page_new_case() -> None:
    client = get_client()

    samples = load_samples()
    if samples:
        c1, c2 = st.columns([3, 1])
        choice = c1.selectbox(
            "Start from a sample case (optional)",
            list(samples),
            key="sample_choice",
        )
        c2.button(
            "Load sample",
            on_click=apply_sample,
            args=(choice,),
            width="stretch",
        )

    st.text_input(
        "Patient ID (synthetic)",
        key="nc_patient",
        placeholder="Example: P001",
    )

    c1, c2 = st.columns(2)
    st.session_state.setdefault("nc_age", 50)
    st.session_state.setdefault("nc_gender", "unknown")

    c1.number_input("Age", min_value=0, max_value=120, key="nc_age")
    c2.selectbox("Gender", GENDERS, key="nc_gender")

    st.text_area(
        "Presenting symptoms (one per line) *",
        key="nc_symptoms",
        height=100,
    )
    st.text_area(
        "Clinical question * (min 10 characters)",
        key="nc_question",
        height=80,
    )
    st.text_area(
        "Additional context (optional)",
        key="nc_context",
        height=60,
    )

    history = ""
    allergies = ""
    meds = pd.DataFrame(columns=MED_COLUMNS)
    labs = pd.DataFrame(columns=LAB_COLUMNS)

    with st.expander(
        "Optional: extra history, allergies, medications and labs for this encounter"
    ):
        st.caption(
            "Patient-record data is merged by the backend. "
            "Add only information that is new for this encounter."
        )

        h1, h2 = st.columns(2)
        history = h1.text_area(
            "Medical history (one per line)",
            key="nc_history",
            height=80,
        )
        allergies = h2.text_area(
            "Allergies (one per line)",
            key="nc_allergies",
            height=80,
        )

        meds = st.data_editor(
            pd.DataFrame({
                "name": pd.Series(dtype=str),
                "dose": pd.Series(dtype=str),
                "frequency": pd.Series(dtype=str),
                "active": pd.Series(dtype=bool),
            }),
            num_rows="dynamic",
            key="nc_meds",
            width="stretch",
        )

        labs = st.data_editor(
            pd.DataFrame({
                "test_name": pd.Series(dtype=str),
                "value": pd.Series(dtype=float),
                "unit": pd.Series(dtype=str),
                "reference_low": pd.Series(dtype=float),
                "reference_high": pd.Series(dtype=float),
                "collected_at": pd.Series(dtype=str),
            }),
            num_rows="dynamic",
            key="nc_labs",
            width="stretch",
        )

    if st.button("Create case and run workflow", type="primary"):
        patient_id = st.session_state.get("nc_patient", "").strip()
        symptoms = st.session_state.get("nc_symptoms", "").strip()
        question = st.session_state.get("nc_question", "").strip()

        if not patient_id:
            st.error("Enter a patient ID.")
            return

        if not symptoms:
            st.error("Enter at least one presenting symptom.")
            return

        if len(question) < 10:
            st.error("The clinical question must contain at least 10 characters.")
            return

        try:
            # Validate the patient ID using the supported individual-patient endpoint.
            client.get_patient(patient_id)

            payload = build_case_payload(
                patient_id,
                st.session_state["nc_age"],
                st.session_state["nc_gender"],
                symptoms,
                question,
                st.session_state.get("nc_context", ""),
                history,
                allergies,
                meds.to_dict("records"),
                labs.to_dict("records"),
            )

            case = client.create_case(payload)
            st.session_state["last_case_id"] = case["case_id"]

            with st.spinner("Running multi-agent workflow..."):
                result = client.run_case(case["case_id"])
                st.session_state["last_result"] = result

        except ApiError as exc:
            show_error(exc)
            return

        st.success(
            "Workflow finished. Review the output below, then record your "
            "decision on the Case result & review page."
        )

    if st.session_state.get("last_result"):
        st.divider()
        render_outcome(st.session_state["last_result"])



def page_result_review() -> None:
    case_id = st.text_input("Case ID", value=st.session_state.get("last_case_id", ""), key="rv_case_id").strip()
    if st.button("Load result") and case_id:
        try:
            st.session_state["last_result"] = get_client().get_result(case_id)
            st.session_state["last_case_id"] = case_id
        except ApiError as exc:
            show_error(exc)
            return
    result = st.session_state.get("last_result")
    if not result:
        st.info("Enter a case ID and load its result, or create a case first.")
        return
    render_outcome(result)
    if result.get("latest_review"):
        st.divider()
        render_review(result["latest_review"])

    if result["case_status"] == "awaiting_review":
        st.divider()
        st.subheader("Clinician decision")
        reviewer = st.text_input("Reviewer name", key="rv_reviewer")
        action = st.radio("Action", ["approve", "modify", "reject"], horizontal=True, key="rv_action")
        comments = st.text_area("Comments" + (" (required for reject)" if action == "reject" else ""), key="rv_comments")
        new_summary = notes = ""
        if action == "modify":
            new_summary = st.text_area("Replacement case summary (optional)", key="rv_summary")
            notes = st.text_area("Clinician notes", key="rv_notes")
        if st.button("Submit decision", type="primary"):
            if not reviewer.strip():
                st.error("Reviewer name is required.")
                return
            try:
                client = get_client()
                client.submit_review(result["case_id"], build_review_payload(reviewer, action, comments, new_summary, notes))
                st.session_state["last_result"] = client.get_result(result["case_id"])
            except ApiError as exc:
                show_error(exc)
                return
            st.rerun()


def page_evidence() -> None:
    q = st.text_input("Search the evidence index", key="ev_query")
    k = st.slider("Results", 1, 10, 5, key="ev_k")
    if st.button("Search") and len(q.strip()) >= 2:
        try:
            res = get_client().search_evidence(q.strip(), k)
        except ApiError as exc:
            show_error(exc)
            return
        st.caption(f"{res['count']} result(s) | method: {res['retrieval_note']}")
        for e in res["results"]:
            with st.expander(f"{e.get('title')}  -  score {e['relevance_score']:.2f}"):
                if e.get("label"):
                    st.markdown(f"**:red[{e['label']}]**")
                st.caption(f"Source: {e['source']}")
                st.write(e["excerpt"])
    st.divider()
    if st.button("Ingest default demonstration corpus"):
        try:
            st.json(get_client().ingest_default_corpus())
        except ApiError as exc:
            show_error(exc)



def page_patients() -> None:
    client = get_client()

    st.subheader("Find a patient")
    patient_id = st.text_input(
        "Patient ID",
        value="P001",
        key="pt_lookup_id",
    ).strip()

    if st.button("Find patient"):
        if not patient_id:
            st.error("Enter a patient ID.")
        else:
            try:
                patient = client.get_patient(patient_id)
                st.session_state["pt_found_patient"] = patient
            except ApiError as exc:
                st.session_state.pop("pt_found_patient", None)
                show_error(exc)

    patient = st.session_state.get("pt_found_patient")

    if patient:
        st.subheader(f"Patient: {patient.get('patient_id', 'Unknown')}")

        st.json({
            "patient_id": patient.get("patient_id"),
            "age": patient.get("age"),
            "gender": patient.get("gender"),
            "medical_history": patient.get("medical_history", []),
            "allergies": patient.get("allergies", []),
            "is_synthetic": patient.get("is_synthetic"),
        })

        st.write("**Medications**")
        st.dataframe(
            pd.DataFrame(patient.get("medications", [])),
            width="stretch",
        )

        st.write("**Lab results**")
        st.dataframe(
            pd.DataFrame(patient.get("lab_results", [])),
            width="stretch",
        )

    with st.expander("Add a synthetic patient (JSON)"):
        raw = st.text_area(
            "PatientCreate JSON",
            value=(
                '{"patient_id": "P004", "age": 40, "gender": "female", '
                '"medical_history": [], "allergies": [], '
                '"medications": [], "lab_results": []}'
            ),
            height=160,
            key="pt_create_json",
        )

        if st.button("Create patient"):
            try:
                data = json.loads(raw)
                created = client.create_patient(data)
                st.success(
                    f"Created patient: {created.get('patient_id', data.get('patient_id'))}"
                )
            except json.JSONDecodeError:
                st.error("Invalid JSON.")
            except ApiError as exc:
                show_error(exc)



{"New case": page_new_case, "Case result & review": page_result_review, "Evidence search": page_evidence, "Patients": page_patients}[page]()
