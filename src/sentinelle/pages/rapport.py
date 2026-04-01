"""Page: Rapport archivistique."""

import os
from pathlib import Path

import streamlit as st


def render():
    """Render the 'Rapport' page."""
    st.title("\U0001f4cb Rapport archivistique")
    r = st.session_state.run
    report_path = r.report_path if r else None

    if not report_path or not os.path.exists(report_path):
        reports = (
            sorted(Path("outputs/reports").glob("rapport_*.html"), reverse=True)
            if Path("outputs/reports").exists() else []
        )
        report_path = str(reports[0]) if reports else None

    if not report_path:
        st.info("Lancez un workflow pour générer un rapport.")
    else:
        with open(report_path, "r", encoding="utf-8") as f:
            html = f.read()
        st.download_button(
            "\U0001f4e5 Télécharger le rapport",
            data=html,
            file_name=os.path.basename(report_path),
            mime="text/html",
            use_container_width=True,
        )
        st.divider()
        st.components.v1.html(html, height=900, scrolling=True)
