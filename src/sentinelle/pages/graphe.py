"""Page: Graphe de connaissances."""

import os
from pathlib import Path

import streamlit as st

from sentinelle.pages.shared import SIGNAL_ICONS


def render():
    """Render the 'Graphe' page."""
    st.title("\U0001f578\ufe0f Graphe de connaissances")
    r = st.session_state.run

    graph_path = r.graph_html_path if r else None
    if not graph_path or not os.path.exists(graph_path):
        graph_path = "outputs/graphs/knowledge_graph.html"

    if os.path.exists(graph_path):
        if r and r.stats:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("N\u0153uds", r.stats.get("total_nodes", 0))
            c2.metric("Arêtes", r.stats.get("total_edges", 0))
            c3.metric("Entités", r.stats.get("entities", 0))
            c4.metric("Archives", r.stats.get("archives", 0))

        st.subheader("Visualisation interactive")
        st.caption("\U0001f7e2 Personne \u00b7 \U0001f535 Lieu \u00b7 \U0001f7e0 Objet \u00b7 \U0001f7e3 Organisation \u00b7 \U0001f534 Lot")
        html_graph = Path(graph_path).read_text(encoding="utf-8")
        st.components.v1.html(html_graph, height=650, scrolling=False)

        if r and r.weak_signals:
            st.divider()
            st.subheader(f"Signaux faibles ({len(r.weak_signals)})")
            for s in r.weak_signals:
                icon = SIGNAL_ICONS.get(s.signal_type, "\U0001f4a1")
                st.markdown(f"**{icon} {s.description}**")
                if s.entities:
                    st.caption(", ".join(s.entities[:8]))
    else:
        st.info("Lancez un workflow pour générer le graphe.")
