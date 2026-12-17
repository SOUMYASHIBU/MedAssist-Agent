"""Streamlit rendering helpers for backend responses."""
import streamlit as st

RISK_BADGE = {"low": ":green[LOW]", "moderate": ":orange[MODERATE]", "high": ":red[HIGH]"}
SEVERITY_ICON = {"low": "🟢", "moderate": "🟠", "high": "🔴"}
STATUS_LABEL = {"awaiting_review": "Awaiting clinician review", "escalated": "Escalated to human", "rejected_input": "Input rejected",
                "approved": "Approved", "modified": "Modified by clinician", "rejected": "Rejected by clinician"}


def disclaimer_banner(text: str | None = None) -> None:
    st.warning(text or "DECISION SUPPORT PROTOTYPE - not a medical device. Synthetic/demonstration data only. "
                       "The clinician remains the final decision-maker.", icon="⚠️")


def render_response(resp: dict) -> None:
    st.markdown(f"### Risk level (demonstration rules): {RISK_BADGE.get(resp['risk_level'], resp['risk_level'])}")
    st.info(resp["case_summary"])

    q = resp["quality"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Confidence", f"{q['confidence']:.2f}")
    c2.metric("Evidence items", q["evidence_count"])
    c3.metric("Citation coverage", f"{q['citation_coverage']:.0%}")
    c4.metric("Validation", "passed" if q["validation_passed"] else "failed")
    if q.get("mock_llm"):
        st.caption("Generated with the MOCK LLM: output restates recorded data and retrieved excerpts; no clinical reasoning was performed.")

    st.subheader("Key findings")
    for f in resp["key_findings"]:
        st.markdown(f"- {f}")

    st.subheader("Risk indicators")
    if resp["risk_indicators"]:
        for i in resp["risk_indicators"]:
            st.markdown(f"{SEVERITY_ICON.get(i['severity'], '')} **{i['code']}** ({i['severity']}, {i['rule_type']}): {i['description']}")
    else:
        st.write("No risk indicators raised by the demonstration rules.")

    st.subheader("Evidence")
    if not resp["evidence"]:
        st.write("No evidence was retrieved for this case.")
    for e in resp["evidence"]:
        label = f"{e.get('title') or 'Untitled'}  -  score {e['relevance_score']:.2f}"
        with st.expander(label):
            if e.get("label"):
                st.markdown(f"**:red[{e['label']}]**")
            st.caption(f"Source: {e['source']}" + (f" | {e['url']}" if e.get("url") else "") + f" | id: {e['evidence_id']}")
            st.write(e["excerpt"])
            st.caption(f"Retrieval: {e['retrieval_method']}")

    st.subheader("Items for clinician review")
    for r in resp["recommendations"]:
        refs = f" _(evidence: {len(r['evidence_ids'])})_" if r["evidence_ids"] else ""
        st.markdown(f"- `{r['basis']}` {r['text']}{refs}")

    st.subheader("Uncertainty")
    for u in resp["uncertainty"]:
        st.markdown(f"- {u}")
    if resp["warnings"]:
        with st.expander(f"Warnings ({len(resp['warnings'])})"):
            for w in resp["warnings"]:
                st.markdown(f"- {w}")


def render_outcome(result: dict) -> None:
    """Render a CaseResultResponse (works for all outcome kinds)."""
    outcome = result["outcome"]
    status = result["case_status"]
    st.markdown(f"**Case status:** {STATUS_LABEL.get(status, status)}  \n`{result['case_id']}`")
    if outcome["workflow_status"] == "awaiting_review" and outcome.get("response"):
        resp = outcome["response"]
        disclaimer_banner(resp.get("disclaimer"))
        render_response(resp)
    elif outcome["workflow_status"] == "rejected_input":
        st.warning("The input was rejected by the input guardrail. Please correct it and submit a new case.")
        for i in (outcome.get("escalation") or {}).get("issues", []):
            st.markdown(f"- {i}")
    else:
        esc = outcome.get("escalation") or {}
        st.error(f"Escalated for manual review: {esc.get('reason', 'unknown reason')}")
        for i in esc.get("issues", []) + outcome.get("errors", []):
            st.markdown(f"- {i}")
        st.caption(esc.get("recommended_action", ""))


def render_review(review: dict) -> None:
    st.success(f"Review recorded: **{review['action']}** by {review['reviewer']} at {review['created_at']}")
    if review.get("comments"):
        st.write(f"Comments: {review['comments']}")
    if review.get("modified_response"):
        st.json(review["modified_response"])
