@echo off
echo ============================================
echo   Manak Sahayak - BIS Intelligent Assistant
echo ============================================

cd backend

if not exist venv (
    echo Creating virtual environment...
    python -m venv venv
)

call venv\Scripts\activate.bat

echo Installing dependencies (first run only, may take a minute)...
pip install -r requirements.txt --quiet

echo.
echo Starting server at http://localhost:8000
echo Press CTRL+C to stop.
echo.
uvicorn app:app --reload --port 8000
