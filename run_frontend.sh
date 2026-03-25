#!/bin/bash
# Run Sentinelle Archivistique Streamlit Frontend

echo "🏛️ Sentinelle Archivistique Frontend"
echo "=================================="
echo ""

# Check if poetry is available
if ! command -v poetry &> /dev/null; then
    echo "❌ Poetry not found. Please install Poetry first."
    exit 1
fi

# Install dependencies if needed
echo "📦 Checking dependencies..."
poetry install

echo ""
echo "🚀 Starting Streamlit frontend..."
echo "📱 Open http://localhost:8501 in your browser"
echo ""

poetry run streamlit run src/sentinelle/frontend.py
