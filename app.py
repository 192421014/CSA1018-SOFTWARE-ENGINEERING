"""
BIS Intelligent Assistant - FastAPI backend.

Run with:
    uvicorn app:app --reload --port 8000

Serves:
    - REST API under /api/*
    - The static frontend (../frontend) at "/"
"""

import os
import uuid

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional, List

import database
import nlp_engine

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend")

app = FastAPI(
    title="BIS Intelligent Assistant API",
    description="AI-powered assistant for Indian Standards and BIS services",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    database.init_db(reset=False)
    # (Re)build the in-memory search index against the (possibly freshly seeded) DB
    nlp_engine.INDEX.build()


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    intent: str
    sources: List[dict]


class RecommendRequest(BaseModel):
    product_description: str


# ---------------------------------------------------------------------------
# Chat endpoints
# ---------------------------------------------------------------------------

@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    if not req.message or not req.message.strip():
        raise HTTPException(status_code=400, detail="message must not be empty")

    session_id = req.session_id or str(uuid.uuid4())

    result = nlp_engine.answer_query(req.message.strip())

    database.save_message(session_id, "user", req.message.strip())
    database.save_message(session_id, "assistant", result["answer"], sources=result["sources"], intent=result["intent"])

    return ChatResponse(
        session_id=session_id,
        answer=result["answer"],
        intent=result["intent"],
        sources=result["sources"],
    )


@app.get("/api/chat/history/{session_id}")
def chat_history(session_id: str):
    return {"session_id": session_id, "messages": database.get_history(session_id)}


@app.get("/api/chat/sessions")
def chat_sessions():
    return {"sessions": database.list_sessions()}


# ---------------------------------------------------------------------------
# Standards
# ---------------------------------------------------------------------------

@app.get("/api/standards")
def list_standards(category: Optional[str] = None):
    rows = database.fetch_all("standards")
    if category:
        rows = [r for r in rows if r["category"].lower() == category.lower()]
    return {"count": len(rows), "results": rows}


@app.get("/api/standards/search")
def search_standards(q: str = Query(..., min_length=1)):
    hits = nlp_engine.INDEX.search_standards(q, top_k=10)
    return {"query": q, "results": [nlp_engine._format_standard(r, s) for r, s in hits]}


@app.post("/api/standards/recommend")
def recommend_standards(req: RecommendRequest):
    if not req.product_description.strip():
        raise HTTPException(status_code=400, detail="product_description must not be empty")
    results = nlp_engine.recommend_standards_for_product(req.product_description.strip())
    return {"product_description": req.product_description, "results": results}


# ---------------------------------------------------------------------------
# Schemes
# ---------------------------------------------------------------------------

@app.get("/api/schemes")
def list_schemes():
    rows = database.fetch_all("schemes")
    return {"count": len(rows), "results": rows}


@app.get("/api/schemes/search")
def search_schemes(q: str = Query(..., min_length=1)):
    hits = nlp_engine.INDEX.search_schemes(q, top_k=5)
    return {"query": q, "results": [nlp_engine._format_scheme(r, s) for r, s in hits]}


# ---------------------------------------------------------------------------
# Labs
# ---------------------------------------------------------------------------

@app.get("/api/labs")
def list_labs():
    rows = database.fetch_all("labs")
    return {"count": len(rows), "results": rows}


@app.get("/api/labs/search")
def search_labs(q: str = Query(..., min_length=1)):
    hits = nlp_engine.INDEX.search_labs(q, top_k=10)
    # Return raw lab records (same shape as GET /api/labs) plus a relevance score,
    # so the frontend can use a single renderer for both listing and search results.
    return {"query": q, "results": [{**r, "score": s} for r, s in hits]}


# ---------------------------------------------------------------------------
# FAQs
# ---------------------------------------------------------------------------

@app.get("/api/faqs")
def list_faqs(category: Optional[str] = None):
    rows = database.fetch_all("faqs")
    if category:
        rows = [r for r in rows if r["category"].lower() == category.lower()]
    return {"count": len(rows), "results": rows}


# ---------------------------------------------------------------------------
# Health / meta
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "standards_indexed": len(nlp_engine.INDEX.standards),
        "schemes_indexed": len(nlp_engine.INDEX.schemes),
        "labs_indexed": len(nlp_engine.INDEX.labs),
        "faqs_indexed": len(nlp_engine.INDEX.faqs),
    }


@app.post("/api/admin/reseed")
def reseed():
    """Danger: wipes and re-seeds the database from seed_data.py. Useful during development."""
    database.init_db(reset=True)
    nlp_engine.INDEX.build()
    return {"status": "reseeded"}


# ---------------------------------------------------------------------------
# Serve frontend (static files) - mounted LAST so /api/* routes take priority
# ---------------------------------------------------------------------------

app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
