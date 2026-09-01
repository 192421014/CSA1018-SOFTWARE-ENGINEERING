"""
Lightweight retrieval / NLP engine for the BIS Intelligent Assistant.

Design notes:
- Works fully OFFLINE with no external API keys - uses a hand-rolled TF-IDF +
  cosine similarity implementation (pure Python standard library only - no
  numpy/scipy/scikit-learn) over the seeded knowledge base for retrieval,
  plus rule-based intent classification and templated, source-cited answer
  composition.
- Pure-Python on purpose: some locked-down/managed Windows machines block
  compiled DLLs (numpy/scipy native extensions) via Application Control
  policies. Avoiding any compiled dependency here means the assistant runs
  anywhere Python + pip run, with no admin rights or native build tools needed.
- This keeps the assistant "source-backed": every answer references the
  specific IS number / scheme / lab / FAQ record it was derived from, which
  is exactly what the problem statement asks for.
- The architecture is intentionally modular: `search_*` functions can later
  be swapped for a real vector DB (e.g. FAISS / Chroma) + LLM generation
  layer without changing the API contract.
"""

import re
import math
from collections import Counter

import database


# A small, general-purpose English stopword list (kept local so there is no
# dependency on nltk/spacy or any downloaded corpus).
STOPWORDS = set("""
a an the is are was were be been being of for and or to in on at by with
from as it its this that these those i you he she we they what which who
whom how when where why can could should would will shall do does did not
no yes if then than so such into out up down over under again further once
here there all any both each few more most other some only own same too
very s t just don now my your his her our their
""".split())


def _tokenize(text: str):
    text = (text or "").lower()
    tokens = re.findall(r"[a-z0-9]+", text)
    return [t for t in tokens if t not in STOPWORDS and len(t) > 1]


class TinyTfidfIndex:
    """A minimal TF-IDF + cosine-similarity index, pure Python, no external deps."""

    def __init__(self, documents):
        """documents: list[str] - raw text per record, in the same order as the records."""
        self.doc_tokens = [_tokenize(d) for d in documents]
        self.n_docs = len(documents)

        df = Counter()
        for tokens in self.doc_tokens:
            for term in set(tokens):
                df[term] += 1
        # Smoothed idf (standard formulation): log((1+N)/(1+df)) + 1
        self.idf = {term: math.log((1 + self.n_docs) / (1 + freq)) + 1.0 for term, freq in df.items()}

        self.doc_vectors = [self._vectorize(tokens) for tokens in self.doc_tokens]

    def _vectorize(self, tokens):
        if not tokens:
            return {}
        tf = Counter(tokens)
        length = len(tokens)
        vec = {term: (count / length) * self.idf.get(term, 0.0) for term, count in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {term: v / norm for term, v in vec.items()}

    def _query_vector(self, query):
        tokens = _tokenize(query)
        if not tokens:
            return {}
        tf = Counter(tokens)
        length = len(tokens)
        vec = {}
        for term, count in tf.items():
            idf = self.idf.get(term)
            if idf:  # skip terms never seen in the corpus (idf undefined -> weight 0)
                vec[term] = (count / length) * idf
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {term: v / norm for term, v in vec.items()}

    @staticmethod
    def _cosine(vec_a, vec_b):
        if not vec_a or not vec_b:
            return 0.0
        if len(vec_a) > len(vec_b):
            vec_a, vec_b = vec_b, vec_a
        return sum(w * vec_b.get(term, 0.0) for term, w in vec_a.items())

    def search(self, query, top_k=3, min_score=0.05):
        """Returns list of (doc_index, score) sorted by score desc."""
        if self.n_docs == 0:
            return []
        qvec = self._query_vector(query)
        scored = [(i, self._cosine(qvec, dvec)) for i, dvec in enumerate(self.doc_vectors)]
        scored.sort(key=lambda x: x[1], reverse=True)
        return [(i, s) for i, s in scored[:top_k] if s >= min_score]


class KnowledgeIndex:
    """Holds an in-memory TF-IDF index per knowledge base table."""

    def __init__(self):
        self.standards = []
        self.schemes = []
        self.labs = []
        self.faqs = []
        self._idx_standards = None
        self._idx_schemes = None
        self._idx_faqs = None
        self.build()

    def build(self):
        self.standards = database.fetch_all("standards")
        self.schemes = database.fetch_all("schemes")
        self.labs = database.fetch_all("labs")
        self.faqs = database.fetch_all("faqs")

        self._idx_standards = self._index(
            self.standards,
            lambda r: f"{r['is_number']} {r['title']} {r['category']} {r['scope']} {r['description']} {r['keywords']}",
        )
        self._idx_schemes = self._index(
            self.schemes,
            lambda r: f"{r['name']} {r['description']} {r['applicable_to']} {r['keywords']}",
        )
        self._idx_faqs = self._index(
            self.faqs,
            lambda r: f"{r['question']} {r['answer']} {r['category']}",
        )

    @staticmethod
    def _index(records, text_fn):
        if not records:
            return None
        corpus = [text_fn(r) for r in records]
        return TinyTfidfIndex(corpus)

    def _search(self, query, records, index, top_k=3, min_score=0.05):
        if not records or index is None:
            return []
        hits = index.search(query, top_k=top_k, min_score=min_score)
        return [(records[i], score) for i, score in hits]

    def search_standards(self, query, top_k=3):
        return self._search(query, self.standards, self._idx_standards, top_k)

    def search_schemes(self, query, top_k=3):
        return self._search(query, self.schemes, self._idx_schemes, top_k)

    def search_faqs(self, query, top_k=3):
        return self._search(query, self.faqs, self._idx_faqs, top_k, min_score=0.08)

    def search_labs(self, query, top_k=5):
        """Simple keyword match over labs (small table, no need for TF-IDF)."""
        q = query.lower()
        terms = [t for t in re.split(r"\W+", q) if t]
        scored = []
        for lab in self.labs:
            hay = f"{lab['name']} {lab['city']} {lab['state']} {lab['testing_scope']} {lab['accreditation']}".lower()
            score = sum(1 for t in terms if t in hay)
            scored.append((lab, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        top = [x for x in scored if x[1] > 0][:top_k]
        if not top:
            # fall back to returning a general spread of labs
            top = [(lab, 0) for lab in self.labs[:top_k]]
        return top


INDEX = KnowledgeIndex()  # database.init_db() has already run by the time this module
                          # is first imported (see database.py, which self-initializes
                          # on import), so it is always safe to build the index here.


# ---------------------------------------------------------------------------
# Intent classification (simple, explainable rule-based classifier)
# ---------------------------------------------------------------------------

INTENT_KEYWORDS = {
    "hallmarking": ["hallmark", "huid", "gold", "silver", "jewellery", "jeweler", "jeweller", "carat", "assay", "purity"],
    "certification": ["certificat", "license", "licence", "isi mark", "isi", "crs", "register", "registration",
                       "scheme", "fmcs", "foreign manufacturer", "eco mark", "quality control order", "qco",
                       "apply", "application", "process", "procedure", "fee", "documents needed", "how to get"],
    "lab": ["lab", "laboratory", "test house", "testing centre", "testing center", "accredited", "nabl", "where can i test"],
    "standard_lookup": ["is number", "indian standard", "is code", "clause", "specification for", "which standard",
                         "applicable standard", "standard for", "is 302", "is 383"],
    "consumer": ["complaint", "fake", "counterfeit", "verify", "genuine", "duplicate", "grievance", "consumer",
                 "fraud", "cheated"],
}


def classify_intent(query: str) -> str:
    q = query.lower()
    scores = {intent: 0 for intent in INTENT_KEYWORDS}
    for intent, kws in INTENT_KEYWORDS.items():
        for kw in kws:
            if kw in q:
                scores[intent] += 1
    best_intent = max(scores, key=scores.get)
    if scores[best_intent] == 0:
        return "general"
    return best_intent


# ---------------------------------------------------------------------------
# Answer composition
# ---------------------------------------------------------------------------

def _format_standard(rec, score):
    return {
        "type": "standard",
        "ref": rec["is_number"],
        "title": rec["title"],
        "detail": rec["description"],
        "scope": rec["scope"],
        "clauses": rec["clauses"],
        "mandatory": rec["mandatory"],
        "related_standards": rec["related_standards"],
        "score": round(score, 3),
    }


def _format_scheme(rec, score):
    return {
        "type": "scheme",
        "ref": rec["short_code"],
        "title": rec["name"],
        "detail": rec["description"],
        "process_steps": rec["process_steps"],
        "documents_required": rec["documents_required"],
        "fee_info": rec["fee_info"],
        "validity": rec["validity"],
        "score": round(score, 3),
    }


def _format_faq(rec, score):
    return {
        "type": "faq",
        "ref": rec["category"],
        "title": rec["question"],
        "detail": rec["answer"],
        "score": round(score, 3),
    }


def _format_lab(rec, score):
    return {
        "type": "lab",
        "ref": rec["accreditation"],
        "title": rec["name"],
        "detail": f"{rec['city']}, {rec['state']} — Scope: {rec['testing_scope']} — Contact: {rec['contact']}",
        "score": score,
    }


def answer_query(query: str):
    """
    Main entry point used by the /api/chat endpoint.
    Returns a dict: { answer: str, intent: str, sources: [...] }
    """
    intent = classify_intent(query)
    sources = []
    answer_parts = []

    if intent == "hallmarking":
        scheme_hits = [h for h in INDEX.search_schemes(query, top_k=2)]
        # Bias toward the hallmarking scheme specifically
        hm = next((h for h in INDEX.schemes if h["short_code"] == "HALLMARK"), None)
        if hm and not any(h[0]["short_code"] == "HALLMARK" for h in scheme_hits):
            scheme_hits.insert(0, (hm, 1.0))
        faq_hits = INDEX.search_faqs(query, top_k=2)

        if scheme_hits:
            top = scheme_hits[0][0]
            answer_parts.append(
                f"**{top['name']}**: {top['description']}\n\n"
                f"**Applicable to:** {top['applicable_to']}\n\n"
                f"**Process:** {top['process_steps']}"
            )
            sources.extend(_format_scheme(r, s) for r, s in scheme_hits)
        for r, s in faq_hits:
            answer_parts.append(f"**Q: {r['question']}**\n{r['answer']}")
            sources.append(_format_faq(r, s))

    elif intent == "certification":
        scheme_hits = INDEX.search_schemes(query, top_k=2)
        faq_hits = INDEX.search_faqs(query, top_k=2)
        if scheme_hits:
            top = scheme_hits[0][0]
            answer_parts.append(
                f"**{top['name']} ({top['short_code']})**\n{top['description']}\n\n"
                f"**Applicable to:** {top['applicable_to']}\n\n"
                f"**Process steps:**\n{top['process_steps']}\n\n"
                f"**Documents required:** {top['documents_required']}\n\n"
                f"**Fee info:** {top['fee_info']} | **Validity:** {top['validity']}"
            )
            sources.extend(_format_scheme(r, s) for r, s in scheme_hits)
        for r, s in faq_hits:
            sources.append(_format_faq(r, s))
        if not scheme_hits and faq_hits:
            top_faq = faq_hits[0][0]
            answer_parts.append(f"**{top_faq['question']}**\n{top_faq['answer']}")

    elif intent == "lab":
        lab_hits = INDEX.search_labs(query, top_k=5)
        if lab_hits:
            lines = [f"- **{r['name']}** ({r['city']}, {r['state']}) — {r['testing_scope']} [{r['accreditation']}]"
                     for r, s in lab_hits]
            answer_parts.append("Here are testing laboratories that may be relevant:\n" + "\n".join(lines))
            sources.extend(_format_lab(r, s) for r, s in lab_hits)

    elif intent == "consumer":
        faq_hits = INDEX.search_faqs(query, top_k=3)
        if faq_hits:
            for r, s in faq_hits:
                answer_parts.append(f"**{r['question']}**\n{r['answer']}")
                sources.append(_format_faq(r, s))

    else:  # "standard_lookup" or "general" -> try standards first, then FAQs
        std_hits = INDEX.search_standards(query, top_k=3)
        if std_hits:
            lines = []
            for r, s in std_hits:
                lines.append(
                    f"**{r['is_number']} — {r['title']}**\n"
                    f"Scope: {r['scope']}\n"
                    f"Relevant clauses: {r['clauses']}\n"
                    f"Mandatory status: {r['mandatory']}"
                )
                sources.append(_format_standard(r, s))
            answer_parts.append("\n\n".join(lines))

        faq_hits = INDEX.search_faqs(query, top_k=2)
        for r, s in faq_hits:
            if not any(src["title"] == r["question"] for src in sources):
                answer_parts.append(f"**{r['question']}**\n{r['answer']}")
                sources.append(_format_faq(r, s))

        if not std_hits and not faq_hits:
            scheme_hits = INDEX.search_schemes(query, top_k=2)
            for r, s in scheme_hits:
                answer_parts.append(f"**{r['name']}**\n{r['description']}")
                sources.append(_format_scheme(r, s))

    if not answer_parts:
        answer_parts.append(
            "I couldn't find a confident match in the current knowledge base for that query. "
            "Try rephrasing with the product name (e.g. 'mixer grinder', 'packaged drinking water'), "
            "or ask about a specific scheme (ISI mark, CRS, Hallmarking, FMCS), a lab, or a consumer complaint process. "
            "You can also check the official BIS website (bis.gov.in) or Manak Online portal for the authoritative record."
        )
        intent = "no_match"

    return {
        "answer": "\n\n---\n\n".join(answer_parts),
        "intent": intent,
        "sources": sources,
    }


def recommend_standards_for_product(product_description: str, top_k=5):
    hits = INDEX.search_standards(product_description, top_k=top_k)
    return [_format_standard(r, s) for r, s in hits]
