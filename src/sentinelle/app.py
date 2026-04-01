"""Sentinelle Archivistique — Streamlit application."""

import asyncio
import logging

import nest_asyncio
import streamlit as st

nest_asyncio.apply()

from sentinelle.core.config import load_config  # noqa: E402
from sentinelle.pages import (  # noqa: E402
    alertes,
    config_page,
    graphe,
    historique,
    lancer,
    metriques,
    rapport,
    resultats,
)
from sentinelle.pages.shared import APP_CSS  # noqa: E402
from sentinelle.pipeline import Pipeline  # noqa: E402

logging.basicConfig(level=logging.INFO)

st.set_page_config(
    page_title="Sentinelle Archivistique", page_icon="\U0001f3db\ufe0f", layout="wide"
)
st.markdown(APP_CSS, unsafe_allow_html=True)

# ── Navigation ────────────────────────────────────────────────────────────────

_NAV_PAGES = [
    "\U0001f680 Lancer",
    "\U0001f4ca Résultats",
    "\U0001f4cb Rapport",
    "\U0001f578\ufe0f Graphe",
    "🚨 Alertes",
    "📈 Métriques",
    "📜 Historique",
    "\u2699\ufe0f Config",
]

_default_index = 0
if "nav_target" in st.session_state and st.session_state.nav_target in _NAV_PAGES:
    _default_index = _NAV_PAGES.index(st.session_state.nav_target)
    del st.session_state.nav_target

# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("\U0001f3db\ufe0f Sentinelle")
    st.caption("Veille patrimoniale multi-agents")
    st.divider()
    page = st.radio("Navigation", _NAV_PAGES, index=_default_index, label_visibility="collapsed")
    st.divider()

    st.subheader("\U0001f5fa\ufe0f Filtre géographique")
    geo_filter = st.text_input(
        "Département / Ville",
        value=st.session_state.get("geo_filter", ""),
        placeholder="ex: Bourgogne, Paris, Lyon\u2026",
        help="Filtre les lots par lieu. Laisser vide = tous les lots.",
    )
    st.session_state.geo_filter = geo_filter

    urgency_filter = st.multiselect(
        "Urgence préemption",
        options=["\U0001f534 < 7j (rouge)", "\U0001f7e0 7-14j (orange)", "\U0001f7e2 > 14j (vert)"],
        default=[],
        help="Filtrer par délai avant vente. Vide = tous.",
    )
    st.session_state.urgency_filter = urgency_filter

# ── State init ────────────────────────────────────────────────────────────────

if "config" not in st.session_state:
    try:
        st.session_state.config = load_config("config/agents.yaml")
    except Exception:
        st.session_state.config = {}
if "run" not in st.session_state:
    st.session_state.run = None
if "is_running" not in st.session_state:
    st.session_state.is_running = False


def _run_pipeline(demo: bool, use_llm: bool):
    pipeline = Pipeline(st.session_state.config, use_llm=use_llm)
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(pipeline.run(demo=demo))
    finally:
        loop.close()


# ── Page routing ──────────────────────────────────────────────────────────────

if page == "\U0001f680 Lancer":
    lancer.render(_run_pipeline)
elif page == "\U0001f4ca Résultats":
    resultats.render()
elif page == "\U0001f4cb Rapport":
    rapport.render()
elif page == "\U0001f578\ufe0f Graphe":
    graphe.render()
elif page == "🚨 Alertes":
    alertes.render()
elif page == "📈 Métriques":
    metriques.render()
elif page == "📜 Historique":
    historique.render()
elif page == "\u2699\ufe0f Config":
    config_page.render()

# ── Footer ────────────────────────────────────────────────────────────────────

st.divider()
st.markdown(
    "<div style='text-align:center;color:#999;font-size:0.8em'>"
    "\U0001f3db\ufe0f Sentinelle Archivistique — veille patrimoniale multi-agents</div>",
    unsafe_allow_html=True,
)
