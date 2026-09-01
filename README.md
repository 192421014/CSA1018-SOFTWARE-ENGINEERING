# Manak Sahayak — AI-Powered Intelligent Assistant for Indian Standards & BIS Services

A local, full-stack conversational assistant prototype for the problem statement
*"AI-powered Intelligent Assistant for Indian Standards and BIS Services for Industries
and Consumers"* (Ministry of Consumer Affairs, Food & Public Distribution — Department
of Consumer Affairs).

It lets users ask plain-language questions and get **source-backed** answers about:

- Applicable Indian Standards for a product
- BIS certification schemes (ISI Mark, CRS, Hallmarking, FMCS, ECO Mark)
- Certification/licensing processes, documents and fees
- Hallmarking of gold & silver jewellery
- Recommended testing laboratories
- General consumer FAQs (complaints, verification, MSME concessions, etc.)

Every chatbot answer cites the specific IS number / clause / scheme / FAQ it came from.

---

## How it works (architecture)

```
bis-assistant/
├── backend/                 FastAPI application (REST API + serves the frontend)
│   ├── app.py                API routes
│   ├── database.py           SQLite database layer (auto-creates + auto-seeds)
│   ├── nlp_engine.py          Retrieval engine: TF-IDF search + intent classification
│   ├── seed_data.py           Knowledge base seed content (standards, schemes, labs, FAQs)
│   ├── requirements.txt
│   └── bis_assistant.db       (created automatically on first run)
├── frontend/                 Plain HTML/CSS/JS single-page app (no build step needed)
│   ├── index.html
│   ├── style.css
│   └── script.js
├── run.sh / run.bat           One-command start scripts (mac/linux and windows)
└── .vscode/                   Ready-to-use VS Code run/debug configuration
```

**No external API key or internet connection is required.** The assistant retrieves
answers from a local SQLite knowledge base using a small hand-rolled TF-IDF + cosine
similarity search engine (pure Python standard library — no numpy/scipy/scikit-learn),
combined with a small rule-based intent classifier, so it works fully offline out of the
box and has **no compiled/native dependencies** for the search logic itself. This also
makes it reliable on locked-down machines (college/office laptops) where Application
Control / antivirus policies sometimes block compiled DLLs bundled with packages like
numpy or scipy.

The architecture is intentionally modular — `nlp_engine.py` can later be swapped to call
a hosted LLM (e.g. via the Anthropic or OpenAI API) for generative answers, or the TF-IDF
index can be swapped for a real vector database (FAISS/Chroma) with embeddings, without
changing the REST API contract used by the frontend.

**Note on data:** `seed_data.py` contains a representative sample knowledge base (~21
standards, 6 schemes, 10 labs, 15 FAQs) for demonstration. For a production deployment,
this would be replaced with an ETL pipeline pulling from the official BIS Standards
Catalogue, Manak Online, and CARE portal exports — the database schema already supports
this (see `database.py`).

---

## Prerequisites

- **Python 3.10+** installed and on your PATH (check with `python --version` or `python3 --version`)
- **VS Code** (recommended) with the Python extension installed
- No Node.js, Docker, or database server needed — SQLite ships with Python.

---

## Quick start

### Option A — one-command scripts

**Windows:**
```
run.bat
```

**macOS / Linux:**
```
./run.sh
```

This creates a virtual environment, installs dependencies, and starts the server at
**http://localhost:8000** — open that URL in your browser. The chat UI, standards
browser, schemes, labs and FAQs are all served from the same page.

### Option B — manual setup (step by step, e.g. inside VS Code's terminal)

```bash
cd bis-assistant/backend
python -m venv venv

# Activate the virtual environment:
source venv/bin/activate        # macOS/Linux
venv\Scripts\activate           # Windows (cmd/powershell)

pip install -r requirements.txt

uvicorn app:app --reload --port 8000
```

Then open **http://localhost:8000** in your browser.

### Option C — VS Code "Run and Debug"

1. Open the `bis-assistant` folder in VS Code.
2. Select the Python interpreter (`Ctrl+Shift+P` → "Python: Select Interpreter") — point
   it at `backend/venv` after creating it via Option B once, or let VS Code create one.
3. Go to the "Run and Debug" panel and run **"Run BIS Assistant (FastAPI)"** (already
   configured in `.vscode/launch.json`).
4. Open http://localhost:8000.

The server auto-reloads on code changes (`--reload` flag), so you can edit
`seed_data.py`, `nlp_engine.py`, or the frontend files and see changes live (frontend:
just refresh the browser; backend: the server restarts automatically).

---

## Using the app

- **Ask the Assistant** — main chat interface. Try the suggested questions in the
  sidebar, or type your own (e.g. *"What Indian Standard applies to a pressure
  cooker?"*).
- **Browse Standards** — full-text search over the standards knowledge base, plus a
  "Recommend" box where you describe a product in plain language to get matching IS
  numbers.
- **BIS Schemes** — ISI Mark, CRS, Hallmarking, FMCS, ECO Mark and Lab Recognition, with
  process steps, required documents, and fee information.
- **Testing Laboratories** — searchable directory of BIS-recognised/departmental labs.
- **Consumer FAQs** — common questions on certification, hallmarking, verification and
  complaints.

## API reference (for developers)

All endpoints are served under `http://localhost:8000/api/`:

| Method | Endpoint                          | Description                                      |
|--------|------------------------------------|---------------------------------------------------|
| POST   | `/api/chat`                        | Main conversational endpoint                       |
| GET    | `/api/chat/history/{session_id}`   | Retrieve a session's chat history                  |
| GET    | `/api/chat/sessions`               | List all chat sessions                             |
| GET    | `/api/standards`                   | List all standards (optional `?category=`)         |
| GET    | `/api/standards/search?q=`         | Search standards                                   |
| POST   | `/api/standards/recommend`         | Recommend standards for a product description      |
| GET    | `/api/schemes`                     | List all BIS schemes                               |
| GET    | `/api/schemes/search?q=`           | Search schemes                                     |
| GET    | `/api/labs`                        | List all testing laboratories                      |
| GET    | `/api/labs/search?q=`              | Search laboratories                                |
| GET    | `/api/faqs`                        | List FAQs (optional `?category=`)                  |
| GET    | `/api/health`                      | Health check + index stats                         |
| POST   | `/api/admin/reseed`                | Wipe & re-seed the database from `seed_data.py`     |

Interactive API docs (Swagger UI) are auto-generated by FastAPI at:
**http://localhost:8000/docs**

---

## Extending the knowledge base

To add more Indian Standards, schemes, labs, or FAQs, simply edit the lists in
`backend/seed_data.py` and then call:

```bash
curl -X POST http://localhost:8000/api/admin/reseed
```

(or delete `backend/bis_assistant.db` and restart the server) to re-seed the database.
For a larger dataset, consider writing a script that bulk-inserts rows via
`database.py`'s helper functions, or importing from a CSV export of the official BIS
catalogue.

---

## Troubleshooting

- **"run.bat: The term ... is not recognized" (PowerShell)** — PowerShell doesn't run
  scripts from the current folder by default. Use `.\run.bat` (with the `.\` prefix),
  not just `run.bat`.

- **`numpy`/`scipy` fails to build, or `ImportError: DLL load failed ... Application
  Control policy has blocked this file`** — this project no longer depends on
  numpy/scipy/scikit-learn at all (the search engine is pure Python), so this shouldn't
  occur with the current `requirements.txt`. If you still see it, you likely have a
  stale/partially-installed virtual environment from an earlier attempt — delete it and
  reinstall:
  ```
  Remove-Item -Recurse -Force backend\venv      (Windows PowerShell)
  rm -rf backend/venv                            (macOS/Linux)
  ```
  then run `.\run.bat` / `./run.sh` again.

- **"uvicorn: command not found"** — make sure the virtual environment is activated
  before running `uvicorn app:app ...` (see Option B above), or use `run.sh`/`run.bat`
  which handle this for you.
- **Port 8000 already in use** — run `uvicorn app:app --reload --port 8001` instead, and
  open `http://localhost:8001`.
- **Blank page / "Failed to fetch" in chat** — confirm the backend terminal shows
  `Application startup complete` and that you're browsing to the same host/port shown in
  the terminal (default `http://localhost:8000`).
- **Fonts look different** — the UI loads optional Google Fonts (Newsreader, IBM Plex) if
  you're online; it falls back gracefully to system fonts when offline, and all
  functionality still works.

---

## Disclaimer

This is a **prototype / proof-of-concept** built for a hackathon-style problem
statement. The knowledge base is a representative sample, not the full official BIS
catalogue. For authoritative, up-to-date information always cross-check with the
official BIS website (https://www.bis.gov.in), Manak Online, and BIS CARE portal.
