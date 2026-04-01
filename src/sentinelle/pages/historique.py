"""Page: Historique des runs persistés."""

import streamlit as st

from sentinelle.core.database import Database


def render():
    """Render the 'Historique' page."""
    st.title("📜 Historique des runs")
    db = Database()
    db.initialize_sync()

    runs = db.list_runs_sync(limit=100)
    if not runs:
        st.info("Aucun historique disponible pour le moment.")
        return

    st.caption(f"{len(runs)} run(s) trouvés.")
    for item in runs:
        run_id = item["run_id"]
        started = item.get("started_at") or "?"
        status = item.get("status") or "?"
        lot_count = item.get("lot_count", 0)
        with st.expander(f"{run_id} — {status} — {lot_count} lots"):
            st.write(f"**Démarré :** {started}")
            completed = item.get("completed_at") or "—"
            st.write(f"**Terminé :** {completed}")
            if st.button("Charger ce run", key=f"load-{run_id}", use_container_width=True):
                loaded = db.load_run_sync(run_id)
                if loaded:
                    st.session_state.run = loaded
                    st.success(f"Run {run_id} chargé dans la session.")
