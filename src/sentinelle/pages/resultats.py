"""Page: Résultats (Lots, Entités, Concordances, Signaux)."""

import html as html_mod

import pandas as pd
import streamlit as st

from sentinelle.core.database import Database
from sentinelle.pages.shared import SIGNAL_ICONS, filter_lots, urgency_badge


def render():
    """Render the 'Résultats' page."""
    st.title("\U0001f4ca Résultats")
    db = Database()
    db.initialize_sync()
    runs = db.list_runs_sync(limit=50)
    run_options = [item["run_id"] for item in runs]
    current_run_id = st.session_state.run.run_id if st.session_state.run else None

    if run_options:
        selected = st.selectbox(
            "Run à afficher",
            options=run_options,
            index=run_options.index(current_run_id) if current_run_id in run_options else 0,
        )
        if not st.session_state.run or st.session_state.run.run_id != selected:
            st.session_state.run = db.load_run_sync(selected)

    r = st.session_state.run
    if not r:
        st.info("Lancez un workflow d'abord.")
        return

    geo = st.session_state.get("geo_filter", "")
    urgency_opts = st.session_state.get("urgency_filter", [])
    filtered_lots, filtered_analyses = filter_lots(r, geo, urgency_opts)

    if geo or urgency_opts:
        st.caption(f"Filtres actifs \u2192 {len(filtered_lots)}/{len(r.lots)} lots affichés")

    tab1, tab2, tab3, tab4 = st.tabs(["Lots", "Entités & CIDOC", "Concordances", "Signaux"])

    # Tab 1: Lots
    with tab1:
        if not filtered_lots:
            st.info("Aucun lot ne correspond aux filtres.")
        else:
            PAGE_SIZE = 20
            total_pages = max(1, (len(filtered_lots) - 1) // PAGE_SIZE + 1)
            page_num = (
                st.number_input("Page", min_value=1, max_value=total_pages, value=1, step=1)
                if total_pages > 1
                else 1
            )
            start = (page_num - 1) * PAGE_SIZE
            page_lots = filtered_lots[start : start + PAGE_SIZE]

            st.caption(f"{len(filtered_lots)} lots — page {page_num}/{total_pages}")

            for lot in page_lots:
                badge = urgency_badge(lot)
                est = (
                    f"{lot.estimation_min:,.0f}\u2013{lot.estimation_max:,.0f} \u20ac"
                    if lot.estimation_min
                    else "\u2014"
                )
                label = (
                    f"{badge}  **{lot.title[:80]}** — {est}"
                    if badge
                    else f"**{lot.title[:80]}** — {est}"
                )
                with st.expander(label):
                    if lot.description and lot.description != lot.title:
                        st.write(lot.description[:500])
                    cols = st.columns(3)
                    em_dash = "\u2014"
                    cols[0].caption(f"\U0001f4cd {lot.location or em_dash}")
                    cols[1].caption(f"\U0001f4c5 {lot.auction_date or em_dash}")
                    cols[2].caption(f"\U0001f3e0 {lot.source_site}")
                    if lot.source_url and lot.source_url.startswith("https://"):
                        safe_site = html_mod.escape(lot.source_site)
                        st.markdown(f"[Voir sur {safe_site}]({lot.source_url})")

    # Tab 2: Entités & CIDOC
    with tab2:
        all_ents = []
        for a in filtered_analyses:
            for e in a.entities:
                all_ents.append(
                    {
                        "Entité": e.text,
                        "Type": e.type.value,
                        "CIDOC-CRM": e.cidoc_class.value,
                        "Confiance": f"{e.confidence:.0%}",
                        "LLM": "\u2713" if e.verified_by_llm else "",
                    }
                )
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
                    all_t.append(
                        {
                            "Sujet": t.subject,
                            "Prédicat": t.predicate,
                            "Objet": t.object,
                            "Confiance": f"{t.confidence:.0%}",
                        }
                    )
            if all_t:
                st.subheader(f"Relations CIDOC-CRM ({len(all_t)})")
                st.dataframe(pd.DataFrame(all_t), use_container_width=True, hide_index=True)
        else:
            st.info("Aucune entité pour ces filtres.")

    # Tab 3: Concordances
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
                    row["Dates"] = f"{m.birth_year}\u2013{m.death_year or '?'}"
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

    # Tab 4: Signaux faibles
    with tab4:
        signals = r.weak_signals
        if not signals:
            st.info("Aucun signal faible détecté.")
        else:
            for s in signals:
                icon = SIGNAL_ICONS.get(s.signal_type, "\U0001f4a1")
                importance_pct = int(s.importance * 100)
                with st.expander(f"{icon} {s.description}  *(importance: {importance_pct}%)*"):
                    if s.entities:
                        st.write(", ".join(s.entities[:10]))
