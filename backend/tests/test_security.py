"""Production hardening: login/signup rate limits, the CORS allow-list, the
production JWT_SECRET check, and the security response headers."""
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import security

BACKEND = Path(__file__).resolve().parent.parent


def _limit(spec: str) -> int:
    return int(spec.split("/")[0])


# ---------- rate limiting ----------

def test_login_is_rate_limited_per_ip(client, school_row, rate_limiting_on):
    body = {"email": "nobody@test.gobez-demo.com", "password": "wrong-password"}
    n = _limit(security.LOGIN_RATE_LIMIT)
    for _ in range(n):
        assert client.post("/auth/login", json=body).status_code == 401  # wrong password, but allowed through
    blocked = client.post("/auth/login", json=body)
    assert blocked.status_code == 429
    assert "too many" in blocked.json()["detail"].lower()  # {"detail": ...} like every other error
    assert blocked.headers["Retry-After"] == "60"


def test_signup_is_rate_limited_per_ip(client, school_row, rate_limiting_on):
    n = _limit(security.SIGNUP_RATE_LIMIT)
    for i in range(n):
        resp = client.post("/auth/signup", json={
            "name": "S", "email": f"s{i}@test.gobez-demo.com", "password": "longenough", "role": "student",
            "school_id": school_row.id})
        assert resp.status_code == 200
    resp = client.post("/auth/signup", json={
        "name": "S", "email": "one-too-many@test.gobez-demo.com", "password": "longenough", "role": "student",
        "school_id": school_row.id})
    assert resp.status_code == 429


def test_a_blocked_ip_cannot_log_in_even_with_the_right_password(client, users, rate_limiting_on):
    for _ in range(_limit(security.LOGIN_RATE_LIMIT)):
        client.post("/auth/login", json={"email": users["student"].email, "password": "wrong-password"})
    right = client.post("/auth/login", json={"email": users["student"].email, "password": "password123"})
    assert right.status_code == 429


def test_login_and_signup_have_separate_budgets(client, school_row, rate_limiting_on):
    for _ in range(_limit(security.LOGIN_RATE_LIMIT) + 1):
        client.post("/auth/login", json={"email": "x@test.gobez-demo.com", "password": "wrong-password"})
    resp = client.post("/auth/signup", json={
        "name": "S", "email": "fresh@test.gobez-demo.com", "password": "longenough", "role": "student",
        "school_id": school_row.id})
    assert resp.status_code == 200


def test_other_endpoints_are_not_rate_limited(client, school_row, rate_limiting_on):
    for _ in range(40):
        assert client.get("/schools").status_code == 200


def test_each_client_ip_gets_its_own_bucket_behind_a_proxy(client, monkeypatch, rate_limiting_on):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    body = {"email": "nobody@test.gobez-demo.com", "password": "wrong-password"}
    noisy = {"X-Forwarded-For": "203.0.113.7"}
    for _ in range(_limit(security.LOGIN_RATE_LIMIT)):
        client.post("/auth/login", json=body, headers=noisy)
    assert client.post("/auth/login", json=body, headers=noisy).status_code == 429
    # a different visitor (different address as seen by the proxy) is unaffected
    assert client.post("/auth/login", json=body, headers={"X-Forwarded-For": "198.51.100.9"}).status_code == 401


def test_spoofing_the_forwarded_header_does_not_dodge_the_limit(client, monkeypatch, rate_limiting_on):
    """The proxy appends the real client IP on the right; whatever the client
    prepends on the left must be ignored."""
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    body = {"email": "nobody@test.gobez-demo.com", "password": "wrong-password"}
    for i in range(_limit(security.LOGIN_RATE_LIMIT)):
        client.post("/auth/login", json=body, headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.7"})
    resp = client.post("/auth/login", json=body, headers={"X-Forwarded-For": "10.9.9.9, 203.0.113.7"})
    assert resp.status_code == 429


def _req(peer="192.0.2.1", xff=None):
    headers = {"x-forwarded-for": xff} if xff is not None else {}
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers=headers)


def test_client_ip_ignores_forwarded_header_unless_proxy_hops_configured(monkeypatch):
    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    assert security.client_ip(_req(xff="6.6.6.6")) == "192.0.2.1"


def test_client_ip_takes_the_nth_entry_from_the_right(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    assert security.client_ip(_req(xff="1.1.1.1, 2.2.2.2, 3.3.3.3")) == "3.3.3.3"
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "2")
    assert security.client_ip(_req(xff="1.1.1.1, 2.2.2.2, 3.3.3.3")) == "2.2.2.2"


def test_client_ip_falls_back_to_the_socket_peer(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "2")
    assert security.client_ip(_req(xff="3.3.3.3")) == "192.0.2.1"   # fewer entries than hops
    assert security.client_ip(_req(xff=None)) == "192.0.2.1"        # no header at all
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "not-a-number")
    assert security.client_ip(_req(xff="3.3.3.3")) == "192.0.2.1"


# ---------- CORS ----------

def test_allowed_origins_defaults_to_localhost():
    origins = security.allowed_origins({})
    assert origins and all("localhost" in o or "127.0.0.1" in o for o in origins)
    assert "*" not in origins


def test_allowed_origins_parses_comma_separated_list():
    env = {"ALLOWED_ORIGINS": " https://app.example.com/ ,https://admin.example.com,, "}
    assert security.allowed_origins(env) == ["https://app.example.com", "https://admin.example.com"]


def test_empty_allowed_origins_means_no_cross_origin_access():
    assert security.allowed_origins({"ALLOWED_ORIGINS": ""}) == []


def test_wildcard_origin_is_refused_in_production_but_not_dev():
    with pytest.raises(RuntimeError, match="ALLOWED_ORIGINS"):
        security.allowed_origins({"ENV": "production", "ALLOWED_ORIGINS": "*"})
    assert security.allowed_origins({"ENV": "development", "ALLOWED_ORIGINS": "*"}) == ["*"]


def test_cors_headers_only_for_allowed_origins(client):
    ok = client.get("/schools", headers={"Origin": "http://localhost:8000"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:8000"
    evil = client.get("/schools", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in evil.headers


def test_cors_preflight_rejects_unlisted_origin(client):
    pre = client.options("/auth/login", headers={
        "Origin": "https://evil.example.com", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})
    assert pre.status_code == 400
    assert "access-control-allow-origin" not in pre.headers


# ---------- JWT_SECRET in production ----------

def _import_auth(**env):
    """Import auth.py in a clean subprocess (the secret is checked at import time)."""
    clean = {k: v for k, v in os.environ.items() if k not in ("JWT_SECRET", "ENV")}
    clean.update(env)
    return subprocess.run([sys.executable, "-c", "import auth; print('IMPORTED')"],
                          cwd=BACKEND, env=clean, capture_output=True, text=True, timeout=60)


def test_production_without_jwt_secret_refuses_to_start():
    result = _import_auth(ENV="production")
    assert result.returncode != 0
    assert "JWT_SECRET" in result.stderr and "IMPORTED" not in result.stdout


def test_production_rejects_the_published_dev_secret():
    import auth
    result = _import_auth(ENV="production", JWT_SECRET=auth.DEV_JWT_SECRET)
    assert result.returncode != 0 and "JWT_SECRET" in result.stderr


def test_production_with_a_real_secret_starts():
    result = _import_auth(ENV="production", JWT_SECRET="x" * 48)
    assert result.returncode == 0, result.stderr
    assert "IMPORTED" in result.stdout and "WARNING" not in result.stdout


def test_production_check_is_case_insensitive_about_env():
    assert _import_auth(ENV="Production").returncode != 0


def test_development_without_secret_still_starts_with_a_warning():
    result = _import_auth()
    assert result.returncode == 0, result.stderr
    assert "WARNING: JWT_SECRET is not set" in result.stdout


def test_non_production_env_names_use_the_dev_fallback():
    assert _import_auth(ENV="staging").returncode == 0


# ---------- security headers ----------

@pytest.mark.parametrize("path", ["/schools", "/", "/no/such/route", "/auth/me"])
def test_security_headers_on_every_kind_of_response(client, path):
    resp = client.get(path)  # JSON, static HTML, 404, and 401 responses
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"


def test_security_headers_on_rate_limited_responses(client, rate_limiting_on):
    body = {"email": "nobody@test.gobez-demo.com", "password": "wrong-password"}
    for _ in range(_limit(security.LOGIN_RATE_LIMIT)):
        client.post("/auth/login", json=body)
    blocked = client.post("/auth/login", json=body)
    assert blocked.status_code == 429
    assert blocked.headers["x-content-type-options"] == "nosniff"
    assert blocked.headers["x-frame-options"] == "DENY"
