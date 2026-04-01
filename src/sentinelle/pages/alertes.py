"""Page: Alertes urgentes patrimoniales."""

import html as html_mod

import streamlit as st

from sentinelle.core.database import Database
from sentinelle.pages.shared import filter_lots
from sentinelle.report.alerts import detect_alerts

_LEVEL_ORDER = {"rouge": 0, "orange": 1, "jaune": 2}


def _sort_key(alert: dict) -> tuple[int, int]:
    level = _LEVEL_ORDER.get(alert.get("level", ""), 9)
    days = alert.get("days_until_sale")
    if days is None:
        days = 999
    return (level, days)


def render():
    """Render the 'Alertes' page."""
    st.title("🚨 Alertes patrimoniales")
    db = Database()
    db.initialize_sync()

    runs = db.list_runs_sync(limit=50)
    if not runs:
        st.info("Aucun run disponible. Lancez le pipeline d'abord.")
        return

    run_options = [r["run_id"] for r in runs]
    default_run = st.session_state.run.run_id if st.session_state.run else run_options[0]
    selected_run = st.selectbox(
        "Run à afficher",
        options=run_options,
        index=run_options.index(default_run) if default_run in run_options else 0,
    )

    run = db.load_run_sync(selected_run)
    if not run:
        st.warning("Impossible de charger ce run.")
        return

    geo = st.session_state.get("geo_filter", "")
    urgency_opts = st.session_state.get("urgency_filter", [])
    filtered_lots, filtered_analyses = filter_lots(run, geo, urgency_opts)
    allowed_lot_ids = {lot.lot_id for lot in filtered_lots}

    filtered_run = run.model_copy(deep=True)
    filtered_run.lots = filtered_lots
    filtered_run.analyses = filtered_analyses

    alerts = detect_alerts(filtered_run)
    if allowed_lot_ids:
        alerts = [a for a in alerts if a.get("lot_id") in allowed_lot_ids]
    alerts.sort(key=_sort_key)

    if not alerts:
        st.info("Aucune alerte pour ce run (ou avec les filtres actifs).")
        return

    st.caption(f"{len(alerts)} alerte(s) — triées par urgence décroissante")
    for alert in alerts:
        st.markdown(
            f"<div style='background:{alert.get('bg', '#fff')};"
            f"border-left:5px solid {alert.get('color', '#999')};"
            "border-radius:6px;padding:10px 14px;margin:8px 0'>"
            f"<strong>{html_mod.escape(alert.get('icon', '⚠️'))} "
            f"{html_mod.escape(alert.get('title', 'Alerte'))}</strong><br>"
            f"<small>{html_mod.escape(alert.get('detail', ''))}</small>"
            "</div>",
            unsafe_allow_html=True,
        )
        links = alert.get("archive_links") or []
        if links:
            st.caption("Correspondances archives :")
            for link in links[:5]:
                label = link.get("archive_name", "Archive")
                ark = link.get("ark_id")
                if ark:
                    label = f"{label} ({ark})"
                st.markdown(f"- [{html_mod.escape(label)}]({link.get('url', '')})")
