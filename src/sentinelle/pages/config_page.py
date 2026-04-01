"""Page: Configuration."""

import pandas as pd
import streamlit as st


def render():
    """Render the 'Config' page."""
    st.title("\u2699\ufe0f Configuration")
    c = st.session_state.config
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Sources de données")
        drouot_ok = c.get("collecteur", {}).get("drouot", {}).get("enabled")
        st.write(f"Drouot : {'\u2705 Actif' if drouot_ok else '\u274c Désactivé'}")
        st.write("Interenchères : \u26a0\ufe0f Bloqué (Cloudflare WAF)")
        st.write("Gallica SRU : \u26a0\ufe0f TLS variable selon réseau")
        st.write("POP (Joconde/Palissy) : \u26a0\ufe0f TLS variable selon réseau")
        st.write("data.bnf.fr SPARQL : \u2705 Actif")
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
        "**au moment de l'adjudication**. Délai procédure : note argumentée \u2192 DRAC \u2192 ministère. "
        "Prévoir 2-4 semaines entre publication du catalogue et vente."
    )
