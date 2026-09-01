"""
API-level test suite for Manak Sahayak (BIS Assistant backend).

These are NOT Selenium/browser tests — they hit the FastAPI REST endpoints
directly with `requests`, based on the API reference in README.md:

    POST  /api/chat
    GET   /api/chat/history/{session_id}
    GET   /api/chat/sessions
    GET   /api/standards
    GET   /api/standards/search?q=
    POST  /api/standards/recommend
    GET   /api/schemes
    GET   /api/schemes/search?q=
    GET   /api/labs
    GET   /api/labs/search?q=
    GET   /api/faqs
    GET   /api/health
    POST  /api/admin/reseed

Prerequisites:
    1. Start the backend first (in another terminal):
           ./run.sh          (macOS/Linux)
           run.bat           (Windows)
       or manually:
           cd backend && uvicorn app:app --reload --port 8000
    2. pip install pytest requests

Run:
    pytest test_api.py -v

Note: I don't have the actual backend source (app.py/database.py), so exact
response field names/status codes are inferred from README.md and may need
small tweaks once you run this against the real server. Where a test would
be too speculative to assert on, it just checks status code + that the
response is valid JSON, and prints the payload so you can tighten the
assertions afterward.
"""

import pytest
import requests

BASE_URL = "http://localhost:8000"
API = f"{BASE_URL}/api"
TIMEOUT = 10


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session", autouse=True)
def check_server_is_up():
    """Fail fast with a clear message if the backend isn't running."""
    try:
        requests.get(f"{API}/health", timeout=TIMEOUT)
    except requests.exceptions.ConnectionError:
        pytest.exit(
            f"Could not reach {BASE_URL}. Start the backend first "
            f"(./run.sh or run.bat), then re-run the tests."
        )


def assert_json_ok(response, expected_status=200):
    assert response.status_code == expected_status, (
        f"Expected {expected_status}, got {response.status_code}: {response.text[:300]}"
    )
    try:
        return response.json()
    except ValueError:
        pytest.fail(f"Response was not valid JSON: {response.text[:300]}")


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

class TestHealth:
    def test_health_endpoint_returns_200(self):
        resp = requests.get(f"{API}/health", timeout=TIMEOUT)
        data = assert_json_ok(resp)
        print("Health payload:", data)


# ---------------------------------------------------------------------------
# Standards
# ---------------------------------------------------------------------------

class TestStandards:
    def test_list_all_standards(self):
        resp = requests.get(f"{API}/standards", timeout=TIMEOUT)
        data = assert_json_ok(resp)
        assert isinstance(data, (list, dict))
        # README says ~21 seeded standards
        if isinstance(data, list):
            assert len(data) > 0

    def test_list_standards_by_category_filter(self):
        resp = requests.get(f"{API}/standards", params={"category": "electrical"}, timeout=TIMEOUT)
        assert_json_ok(resp)

    def test_search_standards(self):
        resp = requests.get(f"{API}/standards/search", params={"q": "pressure cooker"}, timeout=TIMEOUT)
        data = assert_json_ok(resp)
        print("Search results for 'pressure cooker':", data)

    def test_search_standards_empty_query(self):
        resp = requests.get(f"{API}/standards/search", params={"q": ""}, timeout=TIMEOUT)
        # Adjust this assertion once you know the real behavior (200 w/ empty
        # list vs 400) — flagging as a likely edge case to check.
        assert resp.status_code in (200, 400, 422)

    def test_recommend_standards_for_product(self):
        payload = {"description": "a stainless steel pressure cooker for home kitchen use"}
        resp = requests.post(f"{API}/standards/recommend", json=payload, timeout=TIMEOUT)
        data = assert_json_ok(resp)
        print("Recommended standards:", data)

    def test_recommend_standards_missing_field(self):
        resp = requests.post(f"{API}/standards/recommend", json={}, timeout=TIMEOUT)
        assert resp.status_code in (400, 422)


# ---------------------------------------------------------------------------
# Schemes
# ---------------------------------------------------------------------------

class TestSchemes:
    def test_list_all_schemes(self):
        resp = requests.get(f"{API}/schemes", timeout=TIMEOUT)
        data = assert_json_ok(resp)
        if isinstance(data, list):
            assert len(data) > 0  # README: ISI, CRS, Hallmarking, FMCS, ECO Mark, Lab Recognition

    def test_search_schemes(self):
        resp = requests.get(f"{API}/schemes/search", params={"q": "hallmark"}, timeout=TIMEOUT)
        data = assert_json_ok(resp)
        print("Scheme search results for 'hallmark':", data)


# ---------------------------------------------------------------------------
# Labs
# ---------------------------------------------------------------------------

class TestLabs:
    def test_list_all_labs(self):
        resp = requests.get(f"{API}/labs", timeout=TIMEOUT)
        data = assert_json_ok(resp)
        if isinstance(data, list):
            assert len(data) > 0  # README: ~10 seeded labs

    def test_search_labs(self):
        resp = requests.get(f"{API}/labs/search", params={"q": "delhi"}, timeout=TIMEOUT)
        data = assert_json_ok(resp)
        print("Lab search results for 'delhi':", data)


# ---------------------------------------------------------------------------
# FAQs
# ---------------------------------------------------------------------------

class TestFaqs:
    def test_list_all_faqs(self):
        resp = requests.get(f"{API}/faqs", timeout=TIMEOUT)
        data = assert_json_ok(resp)
        if isinstance(data, list):
            assert len(data) > 0  # README: ~15 seeded FAQs

    def test_list_faqs_by_category(self):
        resp = requests.get(f"{API}/faqs", params={"category": "complaints"}, timeout=TIMEOUT)
        assert_json_ok(resp)


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

class TestChat:
    def test_send_chat_message(self):
        payload = {
            "session_id": "pytest-session-001",
            "message": "What Indian Standard applies to a pressure cooker?",
        }
        resp = requests.post(f"{API}/chat", json=payload, timeout=TIMEOUT)
        data = assert_json_ok(resp)
        print("Chat response:", data)
        # A source-backed answer is a core feature per README — sanity check
        # that *some* text answer key exists once you confirm the field name.

    def test_send_chat_message_missing_message_field(self):
        resp = requests.post(f"{API}/chat", json={"session_id": "pytest-session-002"}, timeout=TIMEOUT)
        assert resp.status_code in (400, 422)

    def test_get_chat_history_for_known_session(self):
        session_id = "pytest-session-001"
        # Seed a message first so history isn't empty
        requests.post(
            f"{API}/chat",
            json={"session_id": session_id, "message": "What is the ISI mark?"},
            timeout=TIMEOUT,
        )
        resp = requests.get(f"{API}/chat/history/{session_id}", timeout=TIMEOUT)
        data = assert_json_ok(resp)
        print("Chat history:", data)

    def test_get_chat_history_for_unknown_session(self):
        resp = requests.get(f"{API}/chat/history/does-not-exist-session", timeout=TIMEOUT)
        # Adjust once you know actual behavior: empty list vs 404
        assert resp.status_code in (200, 404)

    def test_list_chat_sessions(self):
        resp = requests.get(f"{API}/chat/sessions", timeout=TIMEOUT)
        data = assert_json_ok(resp)
        print("Chat sessions:", data)


# ---------------------------------------------------------------------------
# Admin (destructive — run last / opt-in)
# ---------------------------------------------------------------------------

class TestAdmin:
    @pytest.mark.skip(reason="Destructive: wipes and re-seeds the DB. Un-skip to run deliberately.")
    def test_reseed_database(self):
        resp = requests.post(f"{API}/admin/reseed", timeout=TIMEOUT)
        assert_json_ok(resp)


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-v"]))
