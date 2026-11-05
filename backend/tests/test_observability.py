"""GET /health, structured request logging, and the generic-500 behaviour."""
import json
import logging

import pytest
from fastapi.routing import APIRoute
from sqlalchemy.exc import OperationalError

import assessment
import main
import observability
import security


def _request_lines(caplog, level=logging.INFO):
    caplog.set_level(level, logger="gobez")
    return caplog


def _events(caplog, event="request"):
    out = []
    for rec in caplog.records:
        if rec.name.startswith("gobez"):
            try:
                data = json.loads(rec.getMessage())
            except ValueError:
                continue
            if data.get("event") == event:
                out.append(data)
    return out


# ---------- /health ----------

def test_health_ok_needs_no_auth(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_health_has_security_headers_and_is_never_rate_limited(client, rate_limiting_on):
    for _ in range(40):
        resp = client.get("/health")
        assert resp.status_code == 200
    assert resp.headers["x-content-type-options"] == "nosniff"


class _BrokenSession:
    def execute(self, *_a, **_k):
        raise OperationalError("SELECT 1", {}, Exception("connection refused: host=db.internal password=hunter2"))


def test_health_returns_503_when_the_database_is_down(client, caplog):
    def broken_db():
        yield _BrokenSession()

    main.app.dependency_overrides[main.get_db] = broken_db
    caplog.set_level(logging.ERROR, logger="gobez")
    resp = client.get("/health")
    assert resp.status_code == 503
    assert resp.json() == {"status": "unavailable"}
    # nothing about the failure leaks to the caller...
    assert "hunter2" not in resp.text and "db.internal" not in resp.text
    # ...but it is in the server log
    failures = [r for r in caplog.records if '"health_check_failed"' in r.getMessage()]
    assert len(failures) == 1 and failures[0].exc_info is not None


# ---------- request logging ----------

def test_each_request_logs_method_path_status_duration(client, caplog):
    caplog.set_level(logging.INFO, logger="gobez")
    client.get("/schools")
    (line,) = [e for e in _events(caplog) if e["path"] == "/schools"]
    assert line["method"] == "GET"
    assert line["status"] == 200
    assert isinstance(line["duration_ms"], (int, float)) and line["duration_ms"] >= 0
    assert line["user_id"] is None  # anonymous
    assert line["level"] == "INFO" and line["ts"]


def test_authenticated_requests_log_the_user_id(client, users, headers_for, caplog):
    caplog.set_level(logging.INFO, logger="gobez")
    client.get("/auth/me", headers=headers_for(users["student"]))
    (line,) = [e for e in _events(caplog) if e["path"] == "/auth/me"]
    assert line["user_id"] == users["student"].id and line["status"] == 200


def test_failed_auth_logs_status_without_a_user_id(client, caplog):
    caplog.set_level(logging.INFO, logger="gobez")
    client.get("/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    (line,) = [e for e in _events(caplog) if e["path"] == "/auth/me"]
    assert line["status"] == 401 and line["user_id"] is None


def test_query_strings_passwords_and_tokens_are_never_logged(client, users, headers_for, caplog):
    caplog.set_level(logging.DEBUG, logger="gobez")
    admin_headers = headers_for(users["admin"])
    client.get("/admin/search?q=secret-search-term@example.com", headers=admin_headers)
    client.post("/auth/login", json={"email": users["student"].email, "password": "my-very-secret-password"})
    everything = "\n".join(r.getMessage() for r in caplog.records)
    assert "secret-search-term" not in everything
    assert "my-very-secret-password" not in everything
    assert admin_headers["Authorization"].split()[1] not in everything
    (search_line,) = [e for e in _events(caplog) if e["path"] == "/admin/search"]
    assert search_line["user_id"] == users["admin"].id  # path logged, query string dropped


def test_request_id_header_matches_the_log_line(client, caplog):
    caplog.set_level(logging.INFO, logger="gobez")
    resp = client.get("/schools")
    (line,) = [e for e in _events(caplog) if e["path"] == "/schools"]
    assert resp.headers["x-request-id"] == line["request_id"]
    other = client.get("/schools").headers["x-request-id"]
    assert other != line["request_id"]


def test_health_checks_are_logged_at_debug_only(client, caplog):
    caplog.set_level(logging.INFO, logger="gobez")
    client.get("/health")
    assert not [e for e in _events(caplog) if e["path"] == "/health"]
    caplog.set_level(logging.DEBUG, logger="gobez")
    client.get("/health")
    assert [e for e in _events(caplog) if e["path"] == "/health"]


def test_logging_setup_is_idempotent():
    before = len(logging.getLogger("gobez").handlers)
    observability.configure_logging()
    observability.configure_logging()
    assert len(logging.getLogger("gobez").handlers) == before >= 1


def test_log_lines_go_to_stdout_as_json(client, capsys):
    client.get("/schools")
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert any(e["event"] == "request" and e["path"] == "/schools" for e in out)


# ---------- unhandled exceptions ----------

SECRET_DETAIL = "db password=hunter2 at C:\\secret\\path\\settings.py"


@pytest.fixture()
def exploding_progress(monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError(SECRET_DETAIL)
    monkeypatch.setattr(assessment, "course_progress", boom)


def test_unhandled_exception_returns_a_generic_500(client, users, headers_for, exploding_progress):
    resp = client.get("/me/progress/1", headers=headers_for(users["student"]))
    assert resp.status_code == 500
    body = resp.json()
    assert body["detail"].startswith("Internal server error")
    assert body["request_id"] and body["request_id"] in body["detail"]
    for leaked in ("hunter2", "Traceback", "RuntimeError", "settings.py", "assessment.py", "boom"):
        assert leaked not in resp.text
    assert resp.headers["x-request-id"] == body["request_id"]


def test_unhandled_exception_logs_the_full_traceback_once(client, users, headers_for, exploding_progress, caplog):
    caplog.set_level(logging.INFO, logger="gobez")
    resp = client.get("/me/progress/1", headers=headers_for(users["student"]))
    rid = resp.json()["request_id"]

    with_tb = [r for r in caplog.records if r.exc_info]
    assert len(with_tb) == 1  # exactly one traceback, not a duplicate from the server too
    tb_text = logging.Formatter().formatException(with_tb[0].exc_info)
    assert "RuntimeError" in tb_text and "hunter2" in tb_text and "boom" in tb_text  # the real detail IS logged

    err = json.loads(with_tb[0].getMessage())
    assert err["event"] == "unhandled_exception" and err["request_id"] == rid
    assert err["method"] == "GET" and err["path"] == "/me/progress/1"
    assert err["user_id"] == users["student"].id and err["error_type"] == "RuntimeError"

    (line,) = [e for e in _events(caplog) if e["path"] == "/me/progress/1"]
    assert line["status"] == 500 and line["level"] == "ERROR" and line["request_id"] == rid


def test_500_responses_still_carry_security_and_cors_headers(client, users, headers_for, exploding_progress):
    headers = {**headers_for(users["student"]), "Origin": "http://localhost:8000"}
    resp = client.get("/me/progress/1", headers=headers)
    assert resp.status_code == 500
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["access-control-allow-origin"] == "http://localhost:8000"


def test_a_crashing_route_does_not_break_later_requests(client, users, headers_for, exploding_progress):
    assert client.get("/me/progress/1", headers=headers_for(users["student"])).status_code == 500
    assert client.get("/schools").status_code == 200


def test_expected_errors_are_not_turned_into_500s(client, users, headers_for):
    missing = client.get("/courses/99999")
    assert missing.status_code == 404 and missing.json()["detail"] == "No such course."
    assert client.post("/auth/login", json={"email": "not-an-email"}).status_code == 422
    assert client.get("/admin/users", headers=headers_for(users["student"])).status_code == 403


def test_an_exception_in_any_route_gets_the_same_treatment(client):
    """Not just the one route above: the guard is middleware, so it covers every endpoint."""
    async def crash():
        raise ValueError("kaboom internal")

    route = APIRoute("/__test_crash", crash)
    main.app.router.routes.insert(0, route)  # ahead of the catch-all static mount
    try:
        resp = client.get("/__test_crash")
    finally:
        main.app.router.routes.remove(route)
    assert resp.status_code == 500 and "kaboom" not in resp.text
    assert resp.json()["detail"].startswith("Internal server error")
