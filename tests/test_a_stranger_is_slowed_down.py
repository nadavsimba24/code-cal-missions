"""The doors a stranger can knock on answer 429 when knocked on too often.

The penetration test of 2026-11 sent runs of bad requests at sign-in and
guessed public-form tokens, and never met a 429 or a Retry-After. Pinned here:

  - the sign-in doors and the public forms are limited per client address,
    and the refusal says when to come back (Retry-After);
  - guessing form tokens — lookups that find nothing — spends a much smaller
    budget, after which the address gets no form answers at all;
  - unauthenticated /api/ noise is limited too, and a signed-in user from the
    SAME address is never refused by it;
  - a callback that signs nobody in spends a separate, small budget, so a run
    of guessed codes is refused well before the generous sign-in budget runs
    out — counted on the real entra routes, where such a callback is a 302;
  - the defaults are tight enough that the retest's own runs (15 sign-in
    starts, 20 bad callbacks, 20 form guesses — 2026-11-26) meet a 429;
  - the address is the one the front end appended to X-Forwarded-For, so
    writing a new first entry on every request does not reset the count.

Limits are lowered for the test; the counters are cleared afterwards so no
other test inherits them.
"""
import pytest

import main

H = lambda uid: {"X-CityOS-User": str(uid)}


@pytest.fixture
def small_limits(monkeypatch):
    main._rl_hits.clear()
    monkeypatch.setitem(main._RL_LIMITS, "auth", (3, 60))
    monkeypatch.setitem(main._RL_LIMITS, "form", (50, 60))
    monkeypatch.setitem(main._RL_LIMITS, "miss", (4, 600))
    monkeypatch.setitem(main._RL_LIMITS, "unauth", (5, 60))
    monkeypatch.setitem(main._RL_LIMITS, "authfail", (50, 600))
    try:
        yield
    finally:
        main._rl_hits.clear()


def test_signing_in_is_limited_and_says_when_to_come_back(client, small_limits):
    codes = [client.get("/auth/callback?code=brute&state=x", follow_redirects=False).status_code
             for _ in range(5)]
    assert 429 not in codes[:3], codes
    assert codes[3:] == [429, 429], codes
    r = client.get("/auth/login", follow_redirects=False)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_guessing_form_tokens_runs_out_fast(client, small_limits):
    codes = [client.get(f"/api/public/forms/token-guess-{i}").status_code for i in range(6)]
    assert codes[:4] == [404] * 4, codes
    assert codes[4:] == [429, 429], codes


def test_unauthenticated_noise_is_limited_but_a_signed_in_user_is_not(client, small_limits, member_id):
    blank = {"X-CityOS-User": ""}
    codes = [client.get("/api/users", headers=blank).status_code for _ in range(7)]
    assert codes[:5] == [401] * 5 and codes[5:] == [429, 429], codes
    # same address, a real identity: untouched
    assert client.get("/api/auth/me", headers=H(member_id)).status_code == 200


def test_a_forged_first_forwarded_address_does_not_reset_the_count(client, small_limits):
    codes = [client.get(f"/api/public/forms/guess-{i}",
                        headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.7:5{i}000"}).status_code
             for i in range(6)]
    assert codes[4:] == [429, 429], codes


@pytest.fixture
def entra_client(monkeypatch):
    """The real sign-in doors behind the real limiter.

    The suite runs in dev mode, where entra.router is not mounted and
    /auth/callback falls through to the static files' 404 — a 4xx that has
    nothing to do with signing in. This app has exactly the two things under
    test: main's rate_limit middleware and entra's routes."""
    import entra
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    monkeypatch.setenv("ENTRA_TENANT_ID", "tenant-x")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "client-x")
    monkeypatch.setenv("ENTRA_CLIENT_SECRET", "secret-x")
    monkeypatch.setenv("ENTRA_REDIRECT_URI", "https://missions.test/auth/callback")
    monkeypatch.setenv("CITYOS_SESSION_SECRET", "test-session-secret-" + "x" * 32)
    monkeypatch.setattr(entra, "discovery", lambda: {
        "authorization_endpoint": "https://login.test/authorize",
        "token_endpoint": "https://login.test/token",
        "issuer": "https://login.test/tenant-x/v2.0",
        "jwks_uri": "https://login.test/keys"})
    app = FastAPI()
    app.middleware("http")(main.rate_limit)
    app.include_router(entra.router)
    main._rl_hits.clear()
    try:
        with TestClient(app, base_url="https://missions.test", follow_redirects=False) as c:
            yield c
    finally:
        main._rl_hits.clear()


def test_a_guessed_callback_is_answered_with_a_restart_and_still_counted(entra_client, monkeypatch):
    """A made-up code with a made-up state, from a browser with no sign-in
    pending, is answered 302 (restart the sign-in), not 4xx — so the limiter
    counts callbacks that did not sign anybody in, not refusals."""
    monkeypatch.setitem(main._RL_LIMITS, "authfail", (3, 600))
    codes = []
    for i in range(5):
        entra_client.cookies.clear()                  # curl keeps nothing
        codes.append(entra_client.get(f"/auth/callback?code=brute{i}&state=test").status_code)
    assert codes[:3] == [302, 302, 302], codes
    assert codes[3:] == [429, 429], codes
    r = entra_client.get("/auth/callback?code=x&state=y")
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    assert "text/html" in r.headers["content-type"]   # a person may meet it
    # starting a sign-in is not what ran out
    entra_client.cookies.clear()
    assert entra_client.get("/auth/login").status_code == 302


def test_the_retests_own_runs_meet_a_429_with_the_default_limits(client, entra_client):
    """No limits lowered here: the shipped defaults, against what the tester
    sent on 2026-11-26 — 20 bad callbacks, 15 unauthenticated /api/auth/login,
    20 form-token guesses."""
    cbs = []
    for i in range(20):
        entra_client.cookies.clear()
        cbs.append(entra_client.get(f"/auth/callback?code=brute{i}&state=test").status_code)
    assert 429 in cbs, cbs
    main._rl_hits.clear()
    # no identity at all, as curl sends it (blank: dev mode would otherwise
    # fall back to a default user)
    blank = {"X-CityOS-User": ""}
    logins = [client.get("/api/auth/login", headers=blank).status_code for _ in range(15)]
    assert 429 in logins, logins
    main._rl_hits.clear()
    forms = [client.get(f"/api/public/forms/token-guess-{i}").status_code for i in range(20)]
    assert 429 in forms, forms
    main._rl_hits.clear()


def test_a_returning_browser_without_a_cookie_is_sent_to_sign_in_not_refused(client, monkeypatch):
    """/api/auth/me is the first thing a returning browser asks, and an expired
    session sends no cookie. The SPA turns a 401 there into the sign-in page
    and a 429 into a dead screen, so it is counted but never refused."""
    monkeypatch.setitem(main._RL_LIMITS, "unauth", (2, 60))
    blank = {"X-CityOS-User": ""}
    codes = [client.get("/api/auth/me", headers=blank).status_code for _ in range(5)]
    assert codes == [401] * 5, codes
    assert client.get("/api/users", headers=blank).status_code == 429
