"""Streamlit dashboard for IncidentIQ."""

from __future__ import annotations

import os
from datetime import datetime

import httpx
import streamlit as st

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------


@st.cache_data(ttl=30)
def fetch_incidents(status_filter: str | None = None) -> list[dict]:  # type: ignore[type-arg]
    params = {"page_size": 50}
    if status_filter and status_filter != "all":
        params["status"] = status_filter
    try:
        r = httpx.get(f"{API_BASE}/api/v1/incidents/", params=params, timeout=10)
        r.raise_for_status()
        return r.json().get("items", [])
    except Exception as e:
        st.error(f"Failed to fetch incidents: {e}")
        return []


def fetch_investigation_summary(incident_id: str) -> dict | None:  # type: ignore[type-arg]
    try:
        r = httpx.get(
            f"{API_BASE}/api/v1/incidents/{incident_id}/investigation/summary", timeout=10
        )
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


def fetch_hypotheses(incident_id: str) -> list[dict]:  # type: ignore[type-arg]
    try:
        r = httpx.get(
            f"{API_BASE}/api/v1/incidents/{incident_id}/hypotheses/", timeout=10
        )
        if r.status_code == 200:
            return r.json().get("hypotheses", [])
    except Exception:
        pass
    return []


# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="IncidentIQ",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.title("🔍 IncidentIQ")
    st.caption("Incident Investigation Agent")
    st.divider()

    page = st.radio(
        "Navigate",
        ["Dashboard", "New Incident", "Investigation Detail"],
        label_visibility="collapsed",
    )

    st.divider()
    status_filter = st.selectbox("Filter by status", ["all", "open", "investigating", "resolved"])

# ---------------------------------------------------------------------------
# Dashboard page
# ---------------------------------------------------------------------------

if page == "Dashboard":
    st.title("Incident Dashboard")

    incidents = fetch_incidents(status_filter)

    col1, col2, col3, col4 = st.columns(4)
    sev_counts = {s: sum(1 for i in incidents if i["severity"] == s) for s in ["sev1","sev2","sev3","sev4"]}
    col1.metric("SEV1", sev_counts.get("sev1", 0))
    col2.metric("SEV2", sev_counts.get("sev2", 0))
    col3.metric("SEV3", sev_counts.get("sev3", 0))
    col4.metric("Total", len(incidents))

    st.divider()
    st.subheader("Active Incidents")

    if not incidents:
        st.info("No incidents found.")
    else:
        for incident in incidents:
            with st.expander(
                f"[{incident['severity'].upper()}] {incident['title']} — {incident['status']}",
                expanded=incident["severity"] in ("sev1", "sev2"),
            ):
                col_a, col_b = st.columns([3, 1])
                col_a.write(incident["description"])
                col_b.write(f"**Created:** {incident['created_at'][:10]}")
                col_b.write(f"**Tags:** {', '.join(incident.get('tags', []))}")

                if st.button("Investigate", key=f"inv_{incident['id']}"):
                    r = httpx.post(
                        f"{API_BASE}/api/v1/incidents/{incident['id']}/investigation/start",
                        timeout=15,
                    )
                    if r.status_code == 202:
                        st.success("Investigation started!")
                    else:
                        st.error(f"Failed: {r.text}")

# ---------------------------------------------------------------------------
# New Incident page
# ---------------------------------------------------------------------------

elif page == "New Incident":
    st.title("Report New Incident")

    with st.form("new_incident"):
        title = st.text_input("Title", placeholder="Brief description of the incident")
        description = st.text_area("Description", height=150, placeholder="What happened? What systems are affected?")
        severity = st.selectbox("Severity", ["sev1", "sev2", "sev3", "sev4"])
        tags_raw = st.text_input("Tags (comma-separated)", placeholder="api, database, authentication")
        affected = st.text_input("Affected Systems (comma-separated)", placeholder="api-gateway, auth-service")

        submitted = st.form_submit_button("Create Incident", type="primary")

    if submitted:
        payload = {
            "title": title,
            "description": description,
            "severity": severity,
            "tags": [t.strip() for t in tags_raw.split(",") if t.strip()],
            "affected_systems": [s.strip() for s in affected.split(",") if s.strip()],
        }
        try:
            r = httpx.post(f"{API_BASE}/api/v1/incidents/", json=payload, timeout=15)
            if r.status_code == 201:
                st.success(f"Incident created: {r.json()['id']}")
                st.cache_data.clear()
            else:
                st.error(f"Error {r.status_code}: {r.text}")
        except Exception as e:
            st.error(f"Request failed: {e}")

# ---------------------------------------------------------------------------
# Investigation Detail page
# ---------------------------------------------------------------------------

elif page == "Investigation Detail":
    st.title("Investigation Detail")

    incidents = fetch_incidents()
    if not incidents:
        st.warning("No incidents available.")
    else:
        options = {f"[{i['severity'].upper()}] {i['title']}": i["id"] for i in incidents}
        selected_label = st.selectbox("Select Incident", list(options.keys()))
        incident_id = options[selected_label]

        tab1, tab2, tab3 = st.tabs(["Summary", "Hypotheses", "Steps"])

        with tab1:
            summary = fetch_investigation_summary(incident_id)
            if summary:
                col1, col2, col3 = st.columns(3)
                col1.metric("Steps Taken", summary["total_steps"])
                col2.metric("Evidence Items", summary["evidence_count"])
                col3.metric("Hypotheses", summary["hypothesis_count"])
                if summary["top_hypothesis_confidence"] is not None:
                    st.progress(
                        summary["top_hypothesis_confidence"],
                        text=f"Top hypothesis confidence: {summary['top_hypothesis_confidence']:.0%}",
                    )
            else:
                st.info("Investigation not started yet.")

        with tab2:
            hypotheses = fetch_hypotheses(incident_id)
            if hypotheses:
                for h in hypotheses:
                    st.markdown(f"**{h['description']}**")
                    st.caption(
                        f"Confidence: {h['confidence_score']:.0%} | Status: {h['status']}"
                    )
                    st.write(h["rationale"])
                    st.divider()
            else:
                st.info("No hypotheses generated yet.")

        with tab3:
            try:
                r = httpx.get(
                    f"{API_BASE}/api/v1/incidents/{incident_id}/investigation/steps", timeout=10
                )
                if r.status_code == 200:
                    steps = r.json()
                    for step in steps:
                        with st.expander(f"Step {step['step_number']} — {step['step_type']}"):
                            st.write(step["content"])
                            if step.get("tool_used"):
                                st.code(
                                    f"Tool: {step['tool_used']}\n"
                                    f"Output: {step.get('tool_output', '')}",
                                    language="text",
                                )
                else:
                    st.info("No steps recorded yet.")
            except Exception as e:
                st.error(f"Failed to load steps: {e}")
