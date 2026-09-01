// ---------------------------------------------------------------------
// Manak Sahayak — frontend application logic
// Talks to the FastAPI backend at /api/* (same origin, since the
// backend also serves this frontend as static files).
// ---------------------------------------------------------------------

const API_BASE = "/api";

let sessionId = localStorage.getItem("bis_session_id") || null;

// -----------------------------------------------------------------
// Navigation between views
// -----------------------------------------------------------------
const navItems = document.querySelectorAll(".nav-item");
const views = document.querySelectorAll(".view");

navItems.forEach((btn) => {
  btn.addEventListener("click", () => {
    navItems.forEach((b) => b.classList.remove("active"));
    views.forEach((v) => v.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`view-${btn.dataset.view}`).classList.add("active");

    // Lazy-load data the first time a view is opened
    if (btn.dataset.view === "schemes" && !schemesLoaded) loadSchemes();
    if (btn.dataset.view === "labs" && !labsLoaded) loadLabs();
    if (btn.dataset.view === "faqs" && !faqsLoaded) loadFaqs();
  });
});

// -----------------------------------------------------------------
// Chat
// -----------------------------------------------------------------
const chatWindow = document.getElementById("chat-window");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const chatSend = document.getElementById("chat-send");

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

// Very small markdown-ish renderer: supports **bold** and line breaks.
function renderRichText(text) {
  let safe = escapeHtml(text);
  safe = safe.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  return safe;
}

function addUserMessage(text) {
  const row = document.createElement("div");
  row.className = "msg msg-user";
  row.innerHTML = `<div class="msg-bubble">${escapeHtml(text)}</div>`;
  chatWindow.appendChild(row);
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

function addBotMessage(answer, sources, intent) {
  const row = document.createElement("div");
  row.className = "msg msg-bot";

  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  bubble.innerHTML = renderRichText(answer);
  row.appendChild(bubble);

  if (sources && sources.length) {
    const box = document.createElement("div");
    box.className = "sources-box";
    sources.forEach((s) => {
      const chip = document.createElement("div");
      chip.className = "source-chip";
      chip.innerHTML = `<span class="src-ref">${escapeHtml(s.ref || s.type)}</span><span class="src-title">${escapeHtml(s.title || "")}</span>`;
      box.appendChild(chip);
    });
    bubble.appendChild(box);
  }

  const meta = document.createElement("div");
  meta.className = "msg-meta";
  meta.textContent = `intent: ${intent}`;
  bubble.appendChild(meta);

  chatWindow.appendChild(row);
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

function addTypingIndicator() {
  const row = document.createElement("div");
  row.className = "msg msg-bot";
  row.id = "typing-row";
  row.innerHTML = `<div class="msg-bubble typing-indicator">Searching Indian Standards &amp; BIS knowledge base…</div>`;
  chatWindow.appendChild(row);
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

function removeTypingIndicator() {
  const el = document.getElementById("typing-row");
  if (el) el.remove();
}

async function sendChatMessage(message) {
  addUserMessage(message);
  chatInput.value = "";
  chatSend.disabled = true;
  addTypingIndicator();

  try {
    const resp = await fetch(`${API_BASE}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, session_id: sessionId }),
    });

    if (!resp.ok) throw new Error(`Server returned ${resp.status}`);

    const data = await resp.json();
    sessionId = data.session_id;
    localStorage.setItem("bis_session_id", sessionId);

    removeTypingIndicator();
    addBotMessage(data.answer, data.sources, data.intent);
  } catch (err) {
    removeTypingIndicator();
    addBotMessage(
      `Sorry, I couldn't reach the assistant backend (${err.message}). Make sure the FastAPI server is running (see README).`,
      [],
      "error"
    );
  } finally {
    chatSend.disabled = false;
    chatInput.focus();
  }
}

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const message = chatInput.value.trim();
  if (!message) return;
  sendChatMessage(message);
});

document.querySelectorAll(".suggestion-list li").forEach((li) => {
  li.addEventListener("click", () => {
    document.querySelector('.nav-item[data-view="chat"]').click();
    sendChatMessage(li.dataset.q);
  });
});

// -----------------------------------------------------------------
// Standards search / recommend
// -----------------------------------------------------------------
const standardsResults = document.getElementById("standards-results");

function renderStandardCard(s) {
  return `
    <div class="kb-card">
      <div class="kb-card-top">
        <div></div>
        <div class="kb-card-ref">${escapeHtml(s.ref || s.is_number || "")}</div>
      </div>
      <div class="kb-card-title">${escapeHtml(s.title)}</div>
      <div class="kb-card-body">
        <p>${escapeHtml(s.scope || s.detail || "")}</p>
        ${s.clauses ? `<p><b>Relevant clauses:</b> ${escapeHtml(s.clauses)}</p>` : ""}
        ${s.mandatory ? `<p><b>Status:</b> ${escapeHtml(s.mandatory)}</p>` : ""}
        ${s.related_standards ? `<span class="kb-tag">Related: ${escapeHtml(s.related_standards)}</span>` : ""}
      </div>
    </div>`;
}

async function runStandardsSearch(query) {
  standardsResults.innerHTML = `<div class="empty-state">Searching…</div>`;
  const resp = await fetch(`${API_BASE}/standards/search?q=${encodeURIComponent(query)}`);
  const data = await resp.json();
  if (!data.results.length) {
    standardsResults.innerHTML = `<div class="empty-state">No matching standards found. Try a different term.</div>`;
    return;
  }
  standardsResults.innerHTML = data.results.map(renderStandardCard).join("");
}

async function runRecommend(productDescription) {
  standardsResults.innerHTML = `<div class="empty-state">Finding applicable standards…</div>`;
  const resp = await fetch(`${API_BASE}/standards/recommend`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ product_description: productDescription }),
  });
  const data = await resp.json();
  if (!data.results.length) {
    standardsResults.innerHTML = `<div class="empty-state">No confident match found for that product description.</div>`;
    return;
  }
  standardsResults.innerHTML = data.results.map(renderStandardCard).join("");
}

document.getElementById("standards-search-btn").addEventListener("click", () => {
  const q = document.getElementById("standards-search").value.trim();
  if (q) runStandardsSearch(q);
});
document.getElementById("standards-search").addEventListener("keydown", (e) => {
  if (e.key === "Enter") document.getElementById("standards-search-btn").click();
});

document.getElementById("recommend-btn").addEventListener("click", () => {
  const q = document.getElementById("recommend-input").value.trim();
  if (q) runRecommend(q);
});
document.getElementById("recommend-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") document.getElementById("recommend-btn").click();
});

// Load a default browse list when the Standards view first opens
async function loadDefaultStandards() {
  standardsResults.innerHTML = `<div class="empty-state">Loading standards…</div>`;
  const resp = await fetch(`${API_BASE}/standards`);
  const data = await resp.json();
  standardsResults.innerHTML = data.results
    .slice(0, 8)
    .map((s) => renderStandardCard({ ...s, ref: s.is_number }))
    .join("");
}
document.querySelector('.nav-item[data-view="standards"]').addEventListener("click", () => {
  if (!standardsResults.dataset.loaded) {
    loadDefaultStandards();
    standardsResults.dataset.loaded = "1";
  }
}, { once: false });

// -----------------------------------------------------------------
// Schemes
// -----------------------------------------------------------------
let schemesLoaded = false;
const schemesResults = document.getElementById("schemes-results");

async function loadSchemes() {
  schemesResults.innerHTML = `<div class="empty-state">Loading schemes…</div>`;
  const resp = await fetch(`${API_BASE}/schemes`);
  const data = await resp.json();
  schemesResults.innerHTML = data.results
    .map(
      (s) => `
      <div class="kb-card">
        <div class="kb-card-top">
          <div></div>
          <div class="kb-card-ref">${escapeHtml(s.short_code)}</div>
        </div>
        <div class="kb-card-title">${escapeHtml(s.name)}</div>
        <div class="kb-card-body">
          <p>${escapeHtml(s.description)}</p>
          <p><b>Applicable to:</b> ${escapeHtml(s.applicable_to)}</p>
          <p><b>Process:</b> ${escapeHtml(s.process_steps)}</p>
          <p><b>Documents required:</b> ${escapeHtml(s.documents_required)}</p>
          <p><b>Fee:</b> ${escapeHtml(s.fee_info)} &nbsp;|&nbsp; <b>Validity:</b> ${escapeHtml(s.validity)}</p>
        </div>
      </div>`
    )
    .join("");
  schemesLoaded = true;
}

// -----------------------------------------------------------------
// Labs
// -----------------------------------------------------------------
let labsLoaded = false;
const labsResults = document.getElementById("labs-results");

function renderLabCard(l) {
  return `
    <div class="kb-card">
      <div class="kb-card-top">
        <div></div>
        <div class="kb-card-ref">${escapeHtml(l.accreditation || "")}</div>
      </div>
      <div class="kb-card-title">${escapeHtml(l.name)}</div>
      <div class="kb-card-body">
        <p>${escapeHtml(l.city || "")}${l.city && l.state ? ", " : ""}${escapeHtml(l.state || "")}</p>
        <p><b>Testing scope:</b> ${escapeHtml(l.testing_scope || "")}</p>
        ${l.contact ? `<p><b>Contact:</b> ${escapeHtml(l.contact)}</p>` : ""}
      </div>
    </div>`;
}

async function loadLabs() {
  labsResults.innerHTML = `<div class="empty-state">Loading laboratories…</div>`;
  const resp = await fetch(`${API_BASE}/labs`);
  const data = await resp.json();
  labsResults.innerHTML = data.results.map(renderLabCard).join("");
  labsLoaded = true;
}

document.getElementById("labs-search-btn").addEventListener("click", async () => {
  const q = document.getElementById("labs-search").value.trim();
  if (!q) return loadLabs();
  labsResults.innerHTML = `<div class="empty-state">Searching…</div>`;
  const resp = await fetch(`${API_BASE}/labs/search?q=${encodeURIComponent(q)}`);
  const data = await resp.json();
  labsResults.innerHTML = data.results.length
    ? data.results.map(renderLabCard).join("")
    : `<div class="empty-state">No matching laboratories found.</div>`;
});
document.getElementById("labs-search").addEventListener("keydown", (e) => {
  if (e.key === "Enter") document.getElementById("labs-search-btn").click();
});

// -----------------------------------------------------------------
// FAQs
// -----------------------------------------------------------------
let faqsLoaded = false;
const faqsResults = document.getElementById("faqs-results");

async function loadFaqs() {
  faqsResults.innerHTML = `<div class="empty-state">Loading FAQs…</div>`;
  const resp = await fetch(`${API_BASE}/faqs`);
  const data = await resp.json();
  faqsResults.innerHTML = data.results
    .map(
      (f) => `
      <div class="kb-card">
        <div class="kb-card-top">
          <div></div>
          <div class="kb-card-ref">${escapeHtml(f.category || "")}</div>
        </div>
        <div class="kb-card-title">${escapeHtml(f.question)}</div>
        <div class="kb-card-body"><p>${escapeHtml(f.answer)}</p></div>
      </div>`
    )
    .join("");
  faqsLoaded = true;
}

// -----------------------------------------------------------------
// Initial load
// -----------------------------------------------------------------
window.addEventListener("DOMContentLoaded", () => {
  chatInput.focus();
});
