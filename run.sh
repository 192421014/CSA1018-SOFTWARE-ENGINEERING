#!/usr/bin/env bash
set -e

echo "============================================"
echo "  Manak Sahayak - BIS Intelligent Assistant"
echo "============================================"

cd "$(dirname "$0")/backend"

if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate

echo "Installing dependencies (first run only, may take a minute)..."
pip install -r requirements.txt --quiet

echo ""
echo "Starting server at http://localhost:8000"
echo "Press CTRL+C to stop."
echo ""
uvicorn app:app --reload --port 8000
