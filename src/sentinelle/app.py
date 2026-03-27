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

st.set_page_config(page_title="Sentinelle Archivistique", page_icon="🏛️", layout="wide")

st.markdown("""<style>
.block-container { padding: 1.5rem 2rem; }
.urgency-red   { background:#fdecea; border-left:4px solid #e74c3c; border-radius:4px; padding:8px 12px; margin:4px 0; }
.urgency-orange{ background:#fef9e7; border-left:4px solid #f39c12; border-radius:4px; padding:8px 12px; margin:4px 0; }
.urgency-green { background:#eafaf1; border-left:4px solid #27ae60; border-radius:4px; padding:8px 12px; margin:4px 0; }
</style>""", unsafe_allow_html=True)

_NAV_PAGES = [
    "🚀 Lancer", "📊 Résultats", "📋 Rapport", "🕸️ Graphe", "⚙️ Config",
]
_PAGE_MAP = {
    "Résultats": "📊 Résultats",
    "Rapport": "📋 Rapport",
    "Graphe": "🕸️ Graphe",
}

_default_index = 0
if "nav_target" in st.session_state and st.session_state.nav_target in _NAV_PAGES:
    _default_index = _NAV_PAGES.index(st.session_state.nav_target)
    del st.session_state.nav_target

# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("🏛️ Sentinelle")
    st.caption("Veille patrimoniale multi-agents")
    st.divider()
    page = st.radio("Navigation", _NAV_PAGES, index=_default_index, label_visibility="collapsed")
    st.divider()

    # Geographic filter (persisted across pages)
    st.subheader("🗺️ Filtre géographique")
    geo_filter = st.text_input(
        "Département / Ville",
        value=st.session_state.get("geo_filter", ""),
        placeholder="ex: Bourgogne, Paris, Lyon…",
        help="Filtre les lots par lieu. Laisser vide = tous les lots.",
    )
    st.session_state.geo_filter = geo_filter

    urgency_filter = st.multiselect(
        "Urgence préemption",
        options=["🔴 < 7j (rouge)", "🟠 7-14j (orange)", "🟢 > 14j (vert)"],
        default=[],
        help="Filtrer par délai avant vente. Vide = tous.",
    )
    st.session_state.urgency_filter = urgency_filter

# ── State ─────────────────────────────────────────────────────────────────────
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
    pipeline = Pipeline(st.session_state.config, use_llm=use_llm)
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(pipeline.run(demo=demo))
    finally:
        loop.close()


def _filter_lots(run, geo: str, urgency_opts: list):
    """Apply geographic and urgency filters to run lots and analyses."""
    if not run:
        return [], []

    geo_lower = geo.strip().lower()
    urgency_map = {
        "🔴 < 7j (rouge)": "red",
        "🟠 7-14j (orange)": "orange",
        "🟢 > 14j (vert)": "green",
    }
    selected_levels = {urgency_map[o] for o in urgency_opts if o in urgency_map}

    filtered_lots = []
    filtered_analyses = []
    for lot, analysis in zip(run.lots, run.analyses):
        # Geographic filter
        if geo_lower:
            haystack = f"{lot.title} {lot.description} {lot.location or ''}".lower()
            if geo_lower not in haystack:
                continue
        # Urgency filter
        if selected_levels and lot.urgency_level not in selected_levels:
            continue
        filtered_lots.append(lot)
        filtered_analyses.append(analysis)

    return filtered_lots, filtered_analyses


def _urgency_badge(lot) -> str:
    if lot.urgency_level is None:
        return ""
    icons = {"red": "⏰", "orange": "⏳", "green": "✅", "past": "⏱️"}
    icon = icons.get(lot.urgency_level, "")
    days = lot.days_until_sale
    if days is None:
        return ""
    return f"{icon} {days}j"


# ── LANCER ────────────────────────────────────────────────────────────────────
if page == "🚀 Lancer":
    st.title("🚀 Lancer un workflow")

    col1, col2 = st.columns([2, 1])
    with col1:
        demo = st.toggle("Mode démonstration", value=True,
                         help="10 lots pré-configurés (rapide)")
        use_llm = st.toggle("LLM local (Qwen 2.5 3B via MLX)", value=False,
                            help="Vérification NER par IA locale. ~4 GB RAM.")
    with col2:
        st.markdown("""
        **Pipeline :**
        1. 📥 Collecteur (scraping Drouot)
        2. 🏷️ Analyste (NER + CIDOC)
        3. 🔗 Croiseur (BnF SPARQL)
        4. 🕸️ Grapheur (knowledge graph)
        5. 📋 Rapport (HTML)
        """)

    st.divider()

    if st.button("▶️ Lancer le pipeline", type="primary",
                 use_container_width=True, disabled=st.session_state.is_running):
        st.session_state.is_running = True
        with st.status("Exécution du pipeline...", expanded=True) as status:
            t0 = time.time()
            try:
                result = run_pipeline(demo, use_llm)
                st.session_state.run = result
                elapsed = time.time() - t0

                st.write(f"✅ {len(result.lots)} lots collectés")
                total_e = sum(len(a.entities) for a in result.analyses)
                total_t = sum(len(a.triples) for a in result.analyses)
                total_m = sum(len(a.archive_matches) for a in result.analyses)
                st.write(f"🏷️ {total_e} entités, {total_t} relations CIDOC-CRM")
                st.write(f"🔗 {total_m} concordances archivistiques")
                st.write(f"🔍 {len(result.weak_signals)} signaux faibles")
                for err in result.errors:
                    st.warning(err)
                status.update(label=f"✅ Pipeline terminé en {elapsed:.1f}s", state="complete")
            except Exception as e:
                status.update(label=f"❌ Erreur: {e}", state="error")
            finally:
                st.session_state.is_running = False

    if st.session_state.run:
        r = st.session_state.run
        st.divider()

        # Preemption summary
        urgent = [l for l in r.lots if l.urgency_level in ("red", "orange")]
        if urgent:
            st.subheader("⏰ Fenêtres de préemption actives")
            for lot in sorted(urgent, key=lambda l: l.days_until_sale or 999):
                lvl_class = "urgency-red" if lot.urgency_level == "red" else "urgency-orange"
                icon = "⏰" if lot.urgency_level == "red" else "⏳"
                est = ""
                if lot.estimation_max:
                    est = f" — {lot.estimation_max:,.0f} €"
                st.markdown(
                    f'<div class="{lvl_class}">'
                    f'<strong>{icon} {lot.days_until_sale}j</strong> — '
                    f'{lot.title[:80]}{est}'
                    f'<br><small>📍 {lot.location or "?"} | 📅 {lot.auction_date or "?"}</small>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        st.divider()
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("📄 Lots", len(r.lots))
        c2.metric("🏷️ Entités", sum(len(a.entities) for a in r.analyses))
        c3.metric("🔗 Concordances", sum(len(a.archive_matches) for a in r.analyses))
        c4.metric("🔍 Signaux", len(r.weak_signals))

        nav1, nav2, nav3 = st.columns(3)
        with nav1:
            if st.button("📊 Voir les résultats", use_container_width=True):
                st.session_state.nav_target = _PAGE_MAP["Résultats"]
                st.rerun()
        with nav2:
            if st.button("📋 Voir le rapport", use_container_width=True):
                st.session_state.nav_target = _PAGE_MAP["Rapport"]
                st.rerun()
        with nav3:
            if st.button("🕸️ Voir le graphe", use_container_width=True):
                st.session_state.nav_target = _PAGE_MAP["Graphe"]
                st.rerun()


# ── RÉSULTATS ─────────────────────────────────────────────────────────────────
elif page == "📊 Résultats":
    st.title("📊 Résultats")
    r = st.session_state.run
    if not r:
        st.info("Lancez un workflow d'abord.")
    else:
        geo = st.session_state.get("geo_filter", "")
        urgency_opts = st.session_state.get("urgency_filter", [])
        filtered_lots, filtered_analyses = _filter_lots(r, geo, urgency_opts)

        # Filter info
        if geo or urgency_opts:
            total = len(r.lots)
            shown = len(filtered_lots)
            st.caption(f"Filtres actifs → {shown}/{total} lots affichés")

        tab1, tab2, tab3, tab4 = st.tabs(["Lots", "Entités & CIDOC", "Concordances", "Signaux"])

        # ── Tab 1: Lots ──
        with tab1:
            if not filtered_lots:
                st.info("Aucun lot ne correspond aux filtres.")
            else:
                # Pagination
                PAGE_SIZE = 20
                total_pages = max(1, (len(filtered_lots) - 1) // PAGE_SIZE + 1)
                if total_pages > 1:
                    page_num = st.number_input("Page", min_value=1, max_value=total_pages,
                                               value=1, step=1)
                else:
                    page_num = 1
                start = (page_num - 1) * PAGE_SIZE
                page_lots = filtered_lots[start:start + PAGE_SIZE]

                st.caption(f"{len(filtered_lots)} lots — page {page_num}/{total_pages}")

                for lot in page_lots:
                    badge = _urgency_badge(lot)
                    est = (
                        f"{lot.estimation_min:,.0f}–{lot.estimation_max:,.0f} €"
                        if lot.estimation_min else "—"
                    )
                    label = f"{badge}  **{lot.title[:80]}** — {est}" if badge else f"**{lot.title[:80]}** — {est}"
                    with st.expander(label):
                        if lot.description and lot.description != lot.title:
                            st.write(lot.description[:500])
                        cols = st.columns(3)
                        cols[0].caption(f"📍 {lot.location or '—'}")
                        cols[1].caption(f"📅 {lot.auction_date or '—'}")
                        cols[2].caption(f"🏠 {lot.source_site}")
                        if lot.source_url:
                            st.markdown(f"[Voir sur {lot.source_site}]({lot.source_url})")

        # ── Tab 2: Entités & CIDOC ──
        with tab2:
            all_ents = []
            for a in filtered_analyses:
                for e in a.entities:
                    all_ents.append({
                        "Entité": e.text,
                        "Type": e.type.value,
                        "CIDOC-CRM": e.cidoc_class.value,
                        "Confiance": f"{e.confidence:.0%}",
                        "LLM": "✓" if e.verified_by_llm else "",
                    })
            if all_ents:
                types: dict[str, int] = {}
                for e in all_ents:
                    types[e["Type"]] = types.get(e["Type"], 0) + 1
                st.subheader("Répartition par type")
                st.bar_chart(types)
                st.dataframe(pd.DataFrame(all_ents), use_container_width=True, hide_index=True)

                all_t = []
                for a in filtered_analyses:
                    for t in a.triples:
                        all_t.append({
                            "Sujet": t.subject,
                            "Prédicat": t.predicate,
                            "Objet": t.object,
                            "Confiance": f"{t.confidence:.0%}",
                        })
                if all_t:
                    st.subheader(f"Relations CIDOC-CRM ({len(all_t)})")
                    st.dataframe(pd.DataFrame(all_t), use_container_width=True, hide_index=True)
            else:
                st.info("Aucune entité pour ces filtres.")

        # ── Tab 3: Concordances ──
        with tab3:
            all_m = []
            for a in filtered_analyses:
                for m in a.archive_matches:
                    row = {
                        "Source": m.archive_name,
                        "Titre": m.archive_title,
                        "Auteur": m.archive_creator,
                        "Score": f"{m.match_score:.0%}",
                    }
                    if m.authority_uri:
                        row["URI"] = m.authority_uri
                    if m.birth_year:
                        row["Dates"] = f"{m.birth_year}–{m.death_year or '?'}"
                    if m.ark_id:
                        row["ARK"] = m.ark_id
                    all_m.append(row)

            if all_m:
                sources = sorted(set(m["Source"] for m in all_m))
                for source in sources:
                    src_matches = [m for m in all_m if m["Source"] == source]
                    st.subheader(f"{source} ({len(src_matches)})")
                    st.dataframe(pd.DataFrame(src_matches), use_container_width=True, hide_index=True)
            else:
                st.info(
                    "Aucune concordance. Gallica/BnF peuvent être bloqués TLS sur ce réseau. "
                    "Fonctionnel sur réseau ouvert."
                )

        # ── Tab 4: Signaux faibles ──
        with tab4:
            signals = r.weak_signals
            if not signals:
                st.info("Aucun signal faible détecté.")
            else:
                _SIGNAL_ICONS = {
                    "recurring_entity": "🔄",
                    "geographic_cluster": "🗺️",
                    "heritage_alert": "⚠️",
                    "archive_dispersion_risk": "📜",
                    "collection_dispersal": "🏛️",
                    "archive_gap": "🔍",
                }
                for s in signals:
                    icon = _SIGNAL_ICONS.get(s.signal_type, "💡")
                    importance_pct = int(s.importance * 100)
                    with st.expander(f"{icon} {s.description}  *(importance: {importance_pct}%)*"):
                        if s.entities:
                            st.write(", ".join(s.entities[:10]))


# ── RAPPORT ────────────────────────────────────────────────────────────────────
elif page == "📋 Rapport":
    st.title("📋 Rapport archivistique")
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
            "📥 Télécharger le rapport",
            data=html,
            file_name=os.path.basename(report_path),
            mime="text/html",
            use_container_width=True,
        )
        st.divider()
        st.components.v1.html(html, height=900, scrolling=True)


# ── GRAPHE ─────────────────────────────────────────────────────────────────────
elif page == "🕸️ Graphe":
    st.title("🕸️ Graphe de connaissances")
    r = st.session_state.run

    graph_path = r.graph_html_path if r else None
    if not graph_path or not os.path.exists(graph_path):
        graph_path = "outputs/graphs/knowledge_graph.html"

    if os.path.exists(graph_path):
        if r and r.stats:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Nœuds", r.stats.get("total_nodes", 0))
            c2.metric("Arêtes", r.stats.get("total_edges", 0))
            c3.metric("Entités", r.stats.get("entities", 0))
            c4.metric("Archives", r.stats.get("archives", 0))

        st.subheader("Visualisation interactive")
        st.caption("🟢 Personne · 🔵 Lieu · 🟠 Objet · 🟣 Organisation · 🔴 Lot")
        html_graph = Path(graph_path).read_text(encoding="utf-8")
        st.components.v1.html(html_graph, height=650, scrolling=False)

        if r and r.weak_signals:
            st.divider()
            st.subheader(f"Signaux faibles ({len(r.weak_signals)})")
            _SIGNAL_ICONS = {
                "recurring_entity": "🔄",
                "geographic_cluster": "🗺️",
                "heritage_alert": "⚠️",
                "archive_dispersion_risk": "📜",
                "collection_dispersal": "🏛️",
                "archive_gap": "🔍",
            }
            for s in r.weak_signals:
                icon = _SIGNAL_ICONS.get(s.signal_type, "💡")
                st.markdown(f"**{icon} {s.description}**")
                if s.entities:
                    st.caption(", ".join(s.entities[:8]))
    else:
        st.info("Lancez un workflow pour générer le graphe.")


# ── CONFIG ─────────────────────────────────────────────────────────────────────
elif page == "⚙️ Config":
    st.title("⚙️ Configuration")
    c = st.session_state.config
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Sources de données")
        drouot_ok = c.get("collecteur", {}).get("drouot", {}).get("enabled")
        st.write(f"Drouot : {'✅ Actif' if drouot_ok else '❌ Désactivé'}")
        st.write("Interenchères : ⚠️ Bloqué (Cloudflare WAF)")
        st.write("Gallica SRU : ⚠️ TLS variable selon réseau")
        st.write("POP (Joconde/Palissy) : ⚠️ TLS variable selon réseau")
        st.write("data.bnf.fr SPARQL : ✅ Actif")
    with col2:
        st.subheader("Modèles IA")
        st.write(f"spaCy : `{c.get('ner', {}).get('spacy_model', 'fr_core_news_sm')}`")
        st.write(f"LLM : `{c.get('mlx', {}).get('model_path', 'Qwen2.5-3B-Instruct-4bit')}`")

    st.subheader("Mapping CIDOC-CRM")
    mappings = c.get("ner", {}).get("cidoc", {}).get("entity_class_mappings", {})
    if mappings:
        st.dataframe(
            pd.DataFrame([{"Type NER": k, "Classe CIDOC": v} for k, v in mappings.items()]),
            hide_index=True, use_container_width=True,
        )

    st.subheader("Rappel juridique")
    st.info(
        "**Art. L.123-1 Code du patrimoine** — Le droit de préemption s'exerce "
        "**au moment de l'adjudication**. Délai procédure : note argumentée → DRAC → ministère. "
        "Prévoir 2-4 semaines entre publication du catalogue et vente."
    )

st.divider()
st.markdown(
    "<div style='text-align:center;color:#999;font-size:0.8em'>"
    "🏛️ Sentinelle Archivistique — veille patrimoniale multi-agents</div>",
    unsafe_allow_html=True,
)
