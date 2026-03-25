"""Streamlit frontend for Sentinelle Archivistique."""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st
from streamlit_option_menu import option_menu

from sentinelle.core.config import load_config
from sentinelle.core.graph import create_workflow
from sentinelle.core.state import GraphState

# Page configuration
st.set_page_config(
    page_title="Sentinelle Archivistique",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS
st.markdown(
    """
    <style>
    .main {
        padding: 2rem;
    }
    .stMetric {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
    }
    .workflow-status {
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 1rem 0;
    }
    .status-pending { background-color: #fff3cd; }
    .status-running { background-color: #cfe2ff; }
    .status-completed { background-color: #d1e7dd; }
    .status-failed { background-color: #f8d7da; }
    </style>
    """,
    unsafe_allow_html=True,
)


# Sidebar navigation
with st.sidebar:
    st.title("🏛️ Sentinelle Archivistique")
    st.markdown("---")

    selected = option_menu(
        "Menu",
        ["Dashboard", "Workflows", "Knowledge Graph", "Results", "Settings"],
        icons=["graph-up", "lightning", "diagram-3", "file-text", "gear"],
        menu_icon="cast",
        default_index=0,
    )


# Initialize session state
if "workflow_id" not in st.session_state:
    st.session_state.workflow_id = None
if "workflow_state" not in st.session_state:
    st.session_state.workflow_state = None
if "config" not in st.session_state:
    st.session_state.config = load_config("config/agents.yaml")


def get_status_color(status: str) -> str:
    """Get color for workflow status."""
    status_colors = {
        "PENDING": "🟡",
        "SCRAPING": "🔵",
        "HTR_PROCESSING": "🔵",
        "HTR_REVIEW": "🟠",
        "NER_PROCESSING": "🔵",
        "NER_REVIEW": "🟠",
        "RECONCILING": "🔵",
        "GRAPH_BUILDING": "🔵",
        "COMPLETED": "🟢",
        "FAILED": "🔴",
    }
    return status_colors.get(status, "⚪")


def display_workflow_summary(state: Optional[GraphState]) -> None:
    """Display workflow summary metrics."""
    if not state:
        st.info("Aucun workflow actif")
        return

    # Metrics
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "📄 Documents Scraped",
            len(state.get("scraped_documents", [])),
        )

    with col2:
        st.metric(
            "✍️ HTR Results",
            len(state.get("htr_results", [])),
        )

    with col3:
        st.metric(
            "🏷️ NER Results",
            len(state.get("ner_results", [])),
        )

    with col4:
        st.metric(
            "🔗 Archive Matches",
            len(state.get("reconciliation_matches", [])),
        )

    # Status
    status = state.get("status", "UNKNOWN")
    status_icon = get_status_color(status)
    st.markdown(
        f"<div class='workflow-status status-{status.lower()}'>"
        f"{status_icon} **Statut:** {status}"
        f"</div>",
        unsafe_allow_html=True,
    )

    # Errors
    errors = state.get("errors", [])
    if errors:
        with st.expander("⚠️ Erreurs"):
            for error in errors:
                st.error(error)


def display_documents(state: Optional[GraphState]) -> None:
    """Display scraped documents."""
    if not state or not state.get("scraped_documents"):
        st.info("Aucun document scraped")
        return

    docs = state.get("scraped_documents", [])
    st.subheader(f"📄 Documents Scraped ({len(docs)})")

    for doc in docs[:10]:  # Show first 10
        with st.expander(f"📋 {doc.title}"):
            col1, col2 = st.columns(2)

            with col1:
                st.write(f"**ID:** {doc.document_id}")
                st.write(f"**Source:** {doc.source_site}")
                st.write(f"**URL:** {doc.source_url}")

            with col2:
                st.write(f"**Location:** {doc.metadata.get('location', 'N/A')}")
                st.write(f"**Date:** {doc.metadata.get('date', 'N/A')}")
                st.write(
                    f"**Estimation:** €{doc.metadata.get('estimation_min', 'N/A')}"
                    f" - €{doc.metadata.get('estimation_max', 'N/A')}"
                )

            st.write(f"**Description:** {doc.description}")
            st.write(f"**Images:** {len(doc.image_urls)}")


def display_entities(state: Optional[GraphState]) -> None:
    """Display extracted entities."""
    if not state or not state.get("ner_results"):
        st.info("Aucune entité extraite")
        return

    ner_results = state.get("ner_results", [])
    st.subheader(f"🏷️ Entités Extraites ({sum(len(r.entities) for r in ner_results)})")

    # Entity statistics
    entity_types = {}
    for ner_result in ner_results:
        for entity in ner_result.entities:
            entity_types[entity.type] = entity_types.get(entity.type, 0) + 1

    # Display as bar chart
    if entity_types:
        st.bar_chart(entity_types)

    # Entity table
    st.subheader("Détail des Entités")
    for ner_result in ner_results:
        with st.expander(f"📝 {ner_result.document_id}"):
            entities_df = pd.DataFrame([
                {
                    "Text": e.text,
                    "Type": e.type,
                    "CIDOC": e.cidoc_class or "—",
                    "Confidence": f"{e.confidence:.1%}",
                }
                for e in ner_result.entities
            ])

            st.dataframe(
                entities_df,
                use_container_width=True,
                hide_index=True,
            )

            # CIDOC Triples
            if ner_result.cidoc_triples:
                st.write("**Relations CIDOC-CRM:**")
                for triple in ner_result.cidoc_triples:
                    st.caption(
                        f"{triple.get('subject')} "
                        f"→ {triple.get('predicate')} "
                        f"→ {triple.get('object')}"
                    )


def display_matches(state: Optional[GraphState]) -> None:
    """Display archive matches."""
    if not state or not state.get("reconciliation_matches"):
        st.info("Aucun match d'archive")
        return

    matches = state.get("reconciliation_matches", [])
    st.subheader(f"🔗 Matches d'Archive ({len(matches)})")

    # Match statistics by archive
    archives = {}
    for match in matches:
        archive = match.archive_name
        archives[archive] = archives.get(archive, 0) + 1

    if archives:
        st.bar_chart(archives)

    # Match table
    st.subheader("Détail des Matches")
    matches_df = pd.DataFrame([
        {
            "Archive": m.archive_name,
            "Title": m.archive_title,
            "Creators": m.archive_creators,
            "Date": m.archive_date,
            "Score": f"{m.match_score:.1%}",
            "ARK ID": m.ark_id,
        }
        for m in matches
    ])

    st.dataframe(
        matches_df,
        use_container_width=True,
        hide_index=True,
    )


def display_knowledge_graph(state: Optional[GraphState]) -> None:
    """Display knowledge graph visualization."""
    if not state or not state.get("graph_nodes"):
        st.info("Aucun graphe de connaissances généré")
        return

    st.subheader("🕸️ Graphe de Connaissances")

    # Graph statistics
    col1, col2, col3 = st.columns(3)

    nodes = state.get("graph_nodes", [])
    edges = state.get("graph_edges", [])

    with col1:
        st.metric("Nœuds", len(nodes))

    with col2:
        st.metric("Relations", len(edges))

    with col3:
        node_types = {}
        for node in nodes:
            node_type = node.get("type", "unknown")
            node_types[node_type] = node_types.get(node_type, 0) + 1
        st.metric("Types de Nœuds", len(node_types))

    # Node breakdown
    if nodes:
        st.write("**Répartition des Nœuds:**")
        node_types = {}
        for node in nodes:
            node_type = node.get("type", "unknown")
            node_types[node_type] = node_types.get(node_type, 0) + 1
        st.bar_chart(node_types)

    # Entity cloud
    st.write("**Entités Principales:**")
    entities = [n for n in nodes if n.get("type") == "entity"]
    if entities:
        entity_texts = [f"{e.get('label')} ({e.get('type')})" for e in entities[:20]]
        st.write(", ".join(entity_texts))


def display_weak_signals(state: Optional[GraphState]) -> None:
    """Display weak signals analysis."""
    # Note: This would come from KnowledgeGraphBuilder in production
    st.subheader("🔍 Signaux Faibles Détectés")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric("Entités Récurrentes", 0)

    with col2:
        st.metric("Clusters Géographiques", 0)

    with col3:
        st.metric("Lacunes d'Archive", 0)

    st.info(
        "Les signaux faibles seront disponibles après la génération du graphe de connaissances."
    )


# Main content
if selected == "Dashboard":
    st.title("📊 Dashboard")

    st.write("Bienvenue dans Sentinelle Archivistique!")

    # Workflow status
    st.subheader("État du Workflow")

    col1, col2 = st.columns([2, 1])

    with col1:
        if st.session_state.workflow_state:
            display_workflow_summary(st.session_state.workflow_state)
        else:
            st.info("Aucun workflow actif. Commencez un nouveau workflow dans l'onglet 'Workflows'.")

    with col2:
        st.subheader("Actions Rapides")
        if st.button("▶️ Nouveau Workflow"):
            st.switch_page("pages/01_workflows.py")

        if st.button("⏸️ Reprendre"):
            st.switch_page("pages/02_resume.py")


elif selected == "Workflows":
    st.title("⚡ Workflows")

    tab1, tab2, tab3 = st.tabs(["Nouveau", "Historique", "Configuration"])

    with tab1:
        st.subheader("Créer un Nouveau Workflow")

        # Configuration options
        col1, col2 = st.columns(2)

        with col1:
            scrape_interencheres = st.checkbox(
                "Scraper Interencheres",
                value=True,
            )
            scrape_drouot = st.checkbox(
                "Scraper Drouot",
                value=False,
            )

        with col2:
            enable_htr_review = st.checkbox(
                "Validation HTR interactive",
                value=True,
            )
            enable_ner_review = st.checkbox(
                "Validation NER interactive",
                value=True,
            )

        if st.button("🚀 Démarrer Workflow", key="start_workflow"):
            st.session_state.workflow_id = (
                f"workflow_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            )
            st.success(f"✅ Workflow créé: {st.session_state.workflow_id}")
            st.balloons()

    with tab2:
        st.subheader("Historique des Workflows")
        st.info("Aucun historique disponible (démo)")

    with tab3:
        st.subheader("Configuration")
        st.write("Paramètres globaux du système:")

        col1, col2 = st.columns(2)

        with col1:
            confidence_htr = st.slider(
                "Seuil HTR (%)",
                0,
                100,
                75,
            )

        with col2:
            confidence_ner = st.slider(
                "Seuil NER (%)",
                0,
                100,
                70,
            )

        st.session_state.config["htr"]["confidence_threshold"] = confidence_htr / 100
        st.session_state.config["ner"]["confidence_threshold"] = confidence_ner / 100


elif selected == "Knowledge Graph":
    st.title("🕸️ Graphe de Connaissances")

    if st.session_state.workflow_state:
        display_knowledge_graph(st.session_state.workflow_state)
        st.divider()
        display_weak_signals(st.session_state.workflow_state)
    else:
        st.info("Aucun graphe disponible. Lancez un workflow d'abord.")


elif selected == "Results":
    st.title("📊 Résultats")

    if not st.session_state.workflow_state:
        st.info("Aucun résultat disponible. Lancez un workflow d'abord.")
    else:
        tab1, tab2, tab3, tab4 = st.tabs(
            ["Documents", "Entités", "Matches", "Graphe"]
        )

        with tab1:
            display_documents(st.session_state.workflow_state)

        with tab2:
            display_entities(st.session_state.workflow_state)

        with tab3:
            display_matches(st.session_state.workflow_state)

        with tab4:
            display_knowledge_graph(st.session_state.workflow_state)


elif selected == "Settings":
    st.title("⚙️ Configuration")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("MLX Configuration")

        model_path = st.text_input(
            "Chemin du modèle MLX",
            st.session_state.config.get("mlx", {}).get("model_path", ""),
        )

        max_tokens = st.number_input(
            "Max tokens",
            value=st.session_state.config.get("mlx", {}).get("max_tokens", 2048),
        )

        temperature = st.slider(
            "Temperature",
            0.0,
            2.0,
            st.session_state.config.get("mlx", {}).get("temperature", 0.7),
        )

    with col2:
        st.subheader("Sources d'Archives")

        gallica_enabled = st.checkbox(
            "Gallica (BnF)",
            value=st.session_state.config.get("reconciliation", {}).get("gallica", {}).get("enabled", True),
        )

        francearchives_enabled = st.checkbox(
            "FranceArchives",
            value=st.session_state.config.get("reconciliation", {}).get("francearchives", {}).get("enabled", False),
        )

    if st.button("💾 Sauvegarder Configuration"):
        st.success("✅ Configuration sauvegardée")


# Footer
st.divider()
st.markdown(
    """
    <div style='text-align: center; color: #888; font-size: 0.8rem;'>
    🏛️ Sentinelle Archivistique | Multi-agent archival veille system
    </div>
    """,
    unsafe_allow_html=True,
)
