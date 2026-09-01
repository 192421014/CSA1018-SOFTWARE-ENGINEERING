"""
SQLite database layer for the BIS Intelligent Assistant.
Uses only the Python standard library's sqlite3 module - no external DB server required.
"""

import sqlite3
import os
import json
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bis_assistant.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS standards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    is_number TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT,
    scope TEXT,
    description TEXT,
    keywords TEXT,
    clauses TEXT,
    related_standards TEXT,
    mandatory TEXT
);

CREATE TABLE IF NOT EXISTS schemes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    short_code TEXT,
    description TEXT,
    applicable_to TEXT,
    process_steps TEXT,
    documents_required TEXT,
    fee_info TEXT,
    validity TEXT,
    keywords TEXT
);

CREATE TABLE IF NOT EXISTS labs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    city TEXT,
    state TEXT,
    accreditation TEXT,
    testing_scope TEXT,
    contact TEXT
);

CREATE TABLE IF NOT EXISTS faqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    category TEXT
);

CREATE TABLE IF NOT EXISTS chat_sessions (
    id TEXT PRIMARY KEY,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    message TEXT NOT NULL,
    sources TEXT,
    intent TEXT,
    created_at TEXT,
    FOREIGN KEY (session_id) REFERENCES chat_sessions(id)
);
"""


def init_db(reset: bool = False):
    """Create tables if they don't exist, and seed data if the tables are empty."""
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = get_connection()
    cur = conn.cursor()
    cur.executescript(SCHEMA)
    conn.commit()

    cur.execute("SELECT COUNT(*) as c FROM standards")
    if cur.fetchone()["c"] == 0:
        _seed(conn)

    conn.close()


def _seed(conn):
    from seed_data import STANDARDS, SCHEMES, LABS, FAQS

    cur = conn.cursor()

    for s in STANDARDS:
        cur.execute(
            """INSERT INTO standards
               (is_number, title, category, scope, description, keywords, clauses, related_standards, mandatory)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                s["is_number"], s["title"], s["category"], s["scope"], s["description"],
                s["keywords"], s["clauses"], s["related_standards"], s["mandatory"],
            ),
        )

    for s in SCHEMES:
        cur.execute(
            """INSERT INTO schemes
               (name, short_code, description, applicable_to, process_steps, documents_required, fee_info, validity, keywords)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                s["name"], s["short_code"], s["description"], s["applicable_to"], s["process_steps"],
                s["documents_required"], s["fee_info"], s["validity"], s["keywords"],
            ),
        )

    for l in LABS:
        cur.execute(
            """INSERT INTO labs (name, city, state, accreditation, testing_scope, contact)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (l["name"], l["city"], l["state"], l["accreditation"], l["testing_scope"], l["contact"]),
        )

    for f in FAQS:
        cur.execute(
            """INSERT INTO faqs (question, answer, category) VALUES (?, ?, ?)""",
            (f["question"], f["answer"], f["category"]),
        )

    conn.commit()


def fetch_all(table: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(f"SELECT * FROM {table}")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def save_message(session_id: str, role: str, message: str, sources=None, intent=None):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id FROM chat_sessions WHERE id = ?", (session_id,))
    if cur.fetchone() is None:
        cur.execute(
            "INSERT INTO chat_sessions (id, created_at) VALUES (?, ?)",
            (session_id, datetime.utcnow().isoformat()),
        )
    cur.execute(
        "INSERT INTO chat_messages (session_id, role, message, sources, intent, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (session_id, role, message, json.dumps(sources or []), intent, datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()


def get_history(session_id: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT role, message, sources, intent, created_at FROM chat_messages WHERE session_id = ? ORDER BY id ASC",
        (session_id,),
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    for r in rows:
        r["sources"] = json.loads(r["sources"]) if r["sources"] else []
    return rows


def list_sessions():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """SELECT s.id, s.created_at,
                  (SELECT message FROM chat_messages m WHERE m.session_id = s.id AND m.role = 'user' ORDER BY m.id ASC LIMIT 1) as first_message
           FROM chat_sessions s ORDER BY s.created_at DESC"""
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ---------------------------------------------------------------------------
# Self-initialize on import.
#
# nlp_engine.py builds its search index (which reads from these tables) at
# MODULE IMPORT time, before FastAPI's @app.on_event("startup") handler runs.
# So we cannot rely on app.py calling init_db() first - this module must
# guarantee its own tables exist the moment it is imported, on a completely
# fresh checkout with no bis_assistant.db file yet. init_db() is idempotent
# (CREATE TABLE IF NOT EXISTS + seeds only if empty), so calling it here is
# always safe, including when app.py also calls it again on startup.
# ---------------------------------------------------------------------------
init_db(reset=False)
