"""Page: Métriques d'orchestration multi-agent."""

import pandas as pd
import streamlit as st

from sentinelle.core.database import Database


def render():
    """Render the 'Métriques' page."""
    st.title("📈 Métriques d'orchestration")
    db = Database()
    db.initialize_sync()

    runs = db.list_runs_sync(limit=30)
    if not runs:
        st.info("Aucun run disponible.")
        return

    run_ids = [r["run_id"] for r in runs]
    default_run = st.session_state.run.run_id if st.session_state.run else run_ids[0]
    selected_run = st.selectbox(
        "Run à analyser",
        options=run_ids,
        index=run_ids.index(default_run) if default_run in run_ids else 0,
    )
    run = db.load_run_sync(selected_run)
    if not run:
        st.warning("Run introuvable.")
        return

    if not run.agent_metrics:
        st.info("Aucune métrique agent disponible pour ce run.")
        return

    rows = [
        {
            "Agent": m.agent_name if hasattr(m, "agent_name") else m.get("agent_name", ""),
            "Durée (ms)": m.duration_ms if hasattr(m, "duration_ms") else m.get("duration_ms", 0),
            "Entrée": m.input_count if hasattr(m, "input_count") else m.get("input_count", 0),
            "Sortie": m.output_count if hasattr(m, "output_count") else m.get("output_count", 0),
            "Erreurs": m.error_count if hasattr(m, "error_count") else m.get("error_count", 0),
        }
        for m in run.agent_metrics
    ]
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.subheader("Durée par agent")
    st.bar_chart(df.set_index("Agent")["Durée (ms)"])
