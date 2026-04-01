"""Page: Lancer un workflow."""

import html as html_mod
import time

import streamlit as st

_PAGE_MAP = {
    "Résultats": "\U0001f4ca Résultats",
    "Rapport": "\U0001f4cb Rapport",
    "Graphe": "\U0001f578\ufe0f Graphe",
    "Alertes": "🚨 Alertes",
}


def render(run_pipeline_fn):
    """Render the 'Lancer' page."""
    st.title("\U0001f680 Lancer un workflow")

    col1, col2 = st.columns([2, 1])
    with col1:
        demo = st.toggle("Mode démonstration", value=True, help="10 lots pré-configurés (rapide)")
        use_llm = st.toggle(
            "LLM local (Qwen 2.5 3B via MLX)",
            value=False,
            help="Vérification NER par IA locale. ~4 GB RAM.",
        )
    with col2:
        st.markdown("""
        **Pipeline :**
        1. \U0001f4e5 Collecteur (scraping Drouot)
        2. \U0001f3f7\ufe0f Analyste (NER + CIDOC)
        3. \U0001f517 Croiseur (BnF SPARQL)
        4. \U0001f578\ufe0f Grapheur (knowledge graph)
        5. \U0001f4cb Rapport (HTML)
        """)

    st.divider()

    if st.button(
        "\u25b6\ufe0f Lancer le pipeline",
        type="primary",
        use_container_width=True,
        disabled=st.session_state.is_running,
    ):
        st.session_state.is_running = True
        with st.status("Exécution du pipeline...", expanded=True) as status:
            t0 = time.time()
            try:
                result = run_pipeline_fn(demo, use_llm)
                st.session_state.run = result
                elapsed = time.time() - t0

                st.write(f"\u2705 {len(result.lots)} lots collectés")
                total_e = sum(len(a.entities) for a in result.analyses)
                total_t = sum(len(a.triples) for a in result.analyses)
                total_m = sum(len(a.archive_matches) for a in result.analyses)
                st.write(f"\U0001f3f7\ufe0f {total_e} entités, {total_t} relations CIDOC-CRM")
                st.write(f"\U0001f517 {total_m} concordances archivistiques")
                st.write(f"\U0001f50d {len(result.weak_signals)} signaux faibles")
                for err in result.errors:
                    st.warning(err)
                status.update(label=f"\u2705 Pipeline terminé en {elapsed:.1f}s", state="complete")
            except Exception as e:
                status.update(label=f"\u274c Erreur: {e}", state="error")
            finally:
                st.session_state.is_running = False

    if st.session_state.run:
        r = st.session_state.run
        st.divider()

        # Preemption summary
        urgent = [lot_item for lot_item in r.lots if lot_item.urgency_level in ("red", "orange")]
        if urgent:
            st.subheader("\u23f0 Fenêtres de préemption actives")
            for lot in sorted(urgent, key=lambda lot_item: lot_item.days_until_sale or 999):
                lvl_class = "urgency-red" if lot.urgency_level == "red" else "urgency-orange"
                icon = "\u23f0" if lot.urgency_level == "red" else "\u23f3"
                est = ""
                if lot.estimation_max:
                    est = f" — {lot.estimation_max:,.0f} \u20ac"
                safe_title = html_mod.escape(lot.title[:80])
                safe_loc = html_mod.escape(lot.location or "?")
                safe_date = html_mod.escape(lot.auction_date or "?")
                st.markdown(
                    f'<div class="{lvl_class}">'
                    f"<strong>{icon} {lot.days_until_sale}j</strong> — "
                    f"{safe_title}{est}"
                    f"<br><small>\U0001f4cd {safe_loc} | \U0001f4c5 {safe_date}</small>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

        st.divider()
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("\U0001f4c4 Lots", len(r.lots))
        c2.metric("\U0001f3f7\ufe0f Entités", sum(len(a.entities) for a in r.analyses))
        c3.metric("\U0001f517 Concordances", sum(len(a.archive_matches) for a in r.analyses))
        c4.metric("\U0001f50d Signaux", len(r.weak_signals))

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
        if st.button("🚨 Voir les alertes", use_container_width=True):
            st.session_state.nav_target = _PAGE_MAP["Alertes"]
            st.rerun()
