"""Sentinelle Archivistique — Streamlit application."""

import asyncio
import logging
import os
import time
from pathlib import Path

import nest_asyncio
import pandas as pd
import streamlit as st

nest_asyncio.apply()

from sentinelle.core.config import load_config
from sentinelle.pipeline import Pipeline

logging.basicConfig(level=logging.INFO)

st.set_page_config(page_title="Sentinelle Archivistique", page_icon="\U0001f3db\ufe0f", layout="wide")

st.markdown("""<style>
.block-container { padding: 1.5rem 2rem; }
.stat-box { background: #f8f5f0; border: 1px solid #d4c5a9; border-radius: 6px; padding: 12px; text-align: center; }
.stat-box .n { font-size: 1.8em; font-weight: bold; color: #8b4513; }
.stat-box .l { font-size: 0.8em; color: #666; }
</style>""", unsafe_allow_html=True)

# Navigation pages
_NAV_PAGES = [
    "\U0001f680 Lancer",
    "\U0001f4ca R\u00e9sultats",
    "\U0001f4cb Rapport",
    "\U0001f578\ufe0f Graphe",
    "\u2699\ufe0f Config",
]

# Map short names to full page labels for navigation buttons
_PAGE_MAP = {
    "Résultats": "\U0001f4ca R\u00e9sultats",
    "Rapport": "\U0001f4cb Rapport",
    "Graphe": "\U0001f578\ufe0f Graphe",
}

# Handle navigation from buttons
_default_index = 0
if "nav_target" in st.session_state and st.session_state.nav_target in _NAV_PAGES:
    _default_index = _NAV_PAGES.index(st.session_state.nav_target)
    del st.session_state.nav_target

# Sidebar
with st.sidebar:
    st.title("\U0001f3db\ufe0f Sentinelle")
    st.caption("Veille patrimoniale multi-agents")
    st.divider()
    page = st.radio(
        "Navigation",
        _NAV_PAGES,
        index=_default_index,
        label_visibility="collapsed",
    )

# State
if "config" not in st.session_state:
    try:
        st.session_state.config = load_config("config/agents.yaml")
    except Exception:
        st.session_state.config = {}
if "run" not in st.session_state:
    st.session_state.run = None
if "is_running" not in st.session_state:
    st.session_state.is_running = False


def run_pipeline(demo: bool, use_llm: bool):
    """Execute pipeline synchronously from Streamlit."""
    pipeline = Pipeline(st.session_state.config, use_llm=use_llm)
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(pipeline.run(demo=demo))
    finally:
        loop.close()


# === LANCER ===
if page == "\U0001f680 Lancer":
    st.title("\U0001f680 Lancer un workflow")

    col1, col2 = st.columns([2, 1])
    with col1:
        demo = st.toggle(
            "Mode d\u00e9monstration",
            value=True,
            help="Donn\u00e9es de lots pr\u00e9-configur\u00e9es",
        )
        use_llm = st.toggle(
            "Utiliser le LLM local (Qwen 2.5 3B via MLX)",
            value=False,
            help="V\u00e9rification des entit\u00e9s par IA locale. N\u00e9cessite ~4 GB RAM.",
        )

    with col2:
        st.markdown("""
        **Pipeline :**
        1. \U0001f4e5 Collecteur (scraping)
        2. \U0001f3f7\ufe0f Analyste (NER + CIDOC)
        3. \U0001f517 Croiseur (Gallica)
        4. \U0001f578\ufe0f Grapheur (knowledge graph)
        5. \U0001f4cb Rapport (HTML)
        """)

    st.divider()

    if st.button(
        "Lancer le pipeline",
        type="primary",
        use_container_width=True,
        disabled=st.session_state.is_running,
    ):
        st.session_state.is_running = True
        with st.status("Execution du pipeline...", expanded=True) as status:
            t0 = time.time()
            try:
                result = run_pipeline(demo, use_llm)
                st.session_state.run = result
                elapsed = time.time() - t0

                st.write(f"{len(result.lots)} lots collectés")
                total_e = sum(len(a.entities) for a in result.analyses)
                total_t = sum(len(a.triples) for a in result.analyses)
                total_m = sum(len(a.archive_matches) for a in result.analyses)
                st.write(f"{total_e} entités, {total_t} relations CIDOC-CRM")
                st.write(f"{total_m} concordances archivistiques")
                st.write(f"{len(result.weak_signals)} signaux faibles")
                if result.report_path:
                    st.write("Rapport généré")
                for err in result.errors:
                    st.warning(err)

                status.update(label=f"Pipeline terminé en {elapsed:.1f}s", state="complete")
            except Exception as e:
                status.update(label=f"Erreur: {e}", state="error")
            finally:
                st.session_state.is_running = False

    # Summary
    if st.session_state.run:
        r = st.session_state.run
        st.divider()
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("\U0001f4c4 Lots", len(r.lots))
        c2.metric("\U0001f3f7\ufe0f Entit\u00e9s", sum(len(a.entities) for a in r.analyses))
        c3.metric("\U0001f517 Concordances", sum(len(a.archive_matches) for a in r.analyses))
        c4.metric("\U0001f50d Signaux", len(r.weak_signals))

        # Navigation buttons
        st.divider()
        nav1, nav2, nav3 = st.columns(3)
        with nav1:
            if st.button("\U0001f4ca Voir les résultats", use_container_width=True):
                st.session_state.nav_target = _PAGE_MAP["Résultats"]
                st.rerun()
        with nav2:
            if st.button("\U0001f4cb Voir le rapport", use_container_width=True):
                st.session_state.nav_target = _PAGE_MAP["Rapport"]
                st.rerun()
        with nav3:
            if st.button("\U0001f578\ufe0f Voir le graphe", use_container_width=True):
                st.session_state.nav_target = _PAGE_MAP["Graphe"]
                st.rerun()


# === RESULTATS ===
elif page == "\U0001f4ca R\u00e9sultats":
    st.title("\U0001f4ca R\u00e9sultats")
    r = st.session_state.run
    if not r:
        st.info("Lancez un workflow d'abord.")
    else:
        tab1, tab2, tab3 = st.tabs(["Lots", "Entit\u00e9s & CIDOC", "Concordances"])

        with tab1:
            for lot in r.lots:
                est = (
                    f"{lot.estimation_min:,.0f}\u2013{lot.estimation_max:,.0f} \u20ac"
                    if lot.estimation_min
                    else "\u2014"
                )
                with st.expander(f"**{lot.title}** \u2014 {est}"):
                    st.write(lot.description)
                    if lot.location:
                        st.caption(f"\U0001f4cd {lot.location} | \U0001f3e0 {lot.source_site}")

        with tab2:
            all_ents = []
            for a in r.analyses:
                for e in a.entities:
                    all_ents.append({
                        "Entit\u00e9": e.text,
                        "Type": e.type.value,
                        "CIDOC-CRM": e.cidoc_class.value,
                        "Confiance": f"{e.confidence:.0%}",
                        "LLM": "\u2713" if e.verified_by_llm else "",
                    })
            if all_ents:
                types: dict[str, int] = {}
                for e in all_ents:
                    types[e["Type"]] = types.get(e["Type"], 0) + 1
                st.subheader("Répartition des entités par type")
                st.bar_chart(types)
                st.dataframe(
                    pd.DataFrame(all_ents), use_container_width=True, hide_index=True
                )

                # Triples
                all_t = []
                for a in r.analyses:
                    for t in a.triples:
                        all_t.append({
                            "Sujet": t.subject,
                            "Pr\u00e9dicat": t.predicate,
                            "Objet": t.object,
                            "Confiance": f"{t.confidence:.0%}",
                        })
                if all_t:
                    st.subheader(f"Relations CIDOC-CRM ({len(all_t)})")
                    st.dataframe(
                        pd.DataFrame(all_t), use_container_width=True, hide_index=True
                    )

        with tab3:
            all_m = []
            for a in r.analyses:
                for m in a.archive_matches:
                    row = {
                        "Source": m.archive_name,
                        "Titre": m.archive_title,
                        "Auteur": m.archive_creator,
                        "Score": f"{m.match_score:.0%}",
                    }
                    # data.bnf.fr enrichment
                    if hasattr(m, "authority_uri") and m.authority_uri:
                        row["URI"] = m.authority_uri
                    if hasattr(m, "birth_year") and m.birth_year:
                        row["Dates"] = f"{m.birth_year}-{getattr(m, 'death_year', '?')}"
                    if m.ark_id:
                        row["ARK"] = m.ark_id
                    all_m.append(row)

            if all_m:
                # Separate by source
                sources = set(m["Source"] for m in all_m)
                for source in sorted(sources):
                    source_matches = [m for m in all_m if m["Source"] == source]
                    st.subheader(f"{source} ({len(source_matches)})")
                    st.dataframe(
                        pd.DataFrame(source_matches),
                        use_container_width=True, hide_index=True,
                    )
            else:
                st.info(
                    "Aucune concordance trouvée. Les requêtes vers Gallica/BnF"
                    " peuvent être bloquées par le réseau (TLS). Les résultats"
                    " data.bnf.fr SPARQL sont affichés séparément."
                )


# === RAPPORT ===
elif page == "\U0001f4cb Rapport":
    st.title("\U0001f4cb Rapport archivistique")
    r = st.session_state.run
    report_path = r.report_path if r else None

    if not report_path or not os.path.exists(report_path):
        reports = (
            sorted(Path("outputs/reports").glob("rapport_*.html"), reverse=True)
            if Path("outputs/reports").exists()
            else []
        )
        report_path = str(reports[0]) if reports else None

    if not report_path:
        st.info("Lancez un workflow pour g\u00e9n\u00e9rer un rapport.")
    else:
        with open(report_path, "r", encoding="utf-8") as f:
            html = f.read()
        st.download_button(
            "\U0001f4e5 T\u00e9l\u00e9charger",
            data=html,
            file_name=os.path.basename(report_path),
            mime="text/html",
            use_container_width=True,
        )
        st.divider()
        st.components.v1.html(html, height=800, scrolling=True)


# === GRAPHE ===
elif page == "\U0001f578\ufe0f Graphe":
    st.title("\U0001f578\ufe0f Graphe de connaissances")
    r = st.session_state.run

    graph_path = r.graph_html_path if r else None
    if not graph_path or not os.path.exists(graph_path):
        graph_path = "outputs/graphs/knowledge_graph.html"

    if os.path.exists(graph_path):
        # Stats
        if r and r.stats:
            c1, c2, c3 = st.columns(3)
            c1.metric("Nœuds", r.stats.get("total_nodes", 0))
            c2.metric("Arêtes", r.stats.get("total_edges", 0))
            c3.metric("Entités", r.stats.get("entities", 0))

        st.subheader("Visualisation interactive")
        html = Path(graph_path).read_text(encoding="utf-8")
        st.components.v1.html(html, height=600, scrolling=True)

        if r and r.weak_signals:
            st.subheader("Signaux faibles")
            for s in r.weak_signals:
                st.markdown(f"**{s.description}**")
                if s.entities:
                    st.caption(", ".join(s.entities[:8]))
    else:
        st.info("Lancez un workflow pour générer le graphe.")


# === CONFIG ===
elif page == "\u2699\ufe0f Config":
    st.title("\u2699\ufe0f Configuration")
    c = st.session_state.config
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Sources")
        drouot_ok = c.get("collecteur", {}).get("drouot", {}).get("enabled")
        st.write(f"Drouot : {'✅ Actif' if drouot_ok else '❌ Désactivé'}")
        st.write("Interenchères : ⚠️ Bloqué (Cloudflare WAF)")
        st.write("Gallica : ⚠️ TLS variable")
    with col2:
        st.subheader("Mod\u00e8les")
        st.write(f"spaCy: {c.get('ner', {}).get('spacy_model', 'fr_core_news_sm')}")
        st.write(
            f"LLM: {c.get('mlx', {}).get('model_id', 'mlx-community/Qwen2.5-3B-Instruct-4bit')}"
        )
    st.subheader("CIDOC-CRM")
    mappings = c.get("ner", {}).get("cidoc", {}).get("entity_class_mappings", {})
    if mappings:
        st.dataframe(
            pd.DataFrame([{"Type": k, "CIDOC": v} for k, v in mappings.items()]),
            hide_index=True,
        )

st.divider()
st.markdown(
    "<div style='text-align:center;color:#999;font-size:0.8em'>"
    "\U0001f3db\ufe0f Sentinelle Archivistique</div>",
    unsafe_allow_html=True,
)
