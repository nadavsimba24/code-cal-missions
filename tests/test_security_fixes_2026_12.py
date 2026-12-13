"""Security review, December 2026 — the holes it found stay closed.

Each section pins one finding, and each is the same mistake in a different
room: a route that answered whoever asked.

1. The audit log is every change anyone made to anything — who, what, the old
   value and the new. It was readable by any signed-in user. It is a system
   administrator's view.
2. The LLM proxy and the AI agent spend real money per call and had no limit,
   so one script (or one stuck browser tab) could run the bill up without end.
   They now share one per-user budget (CITYOS_LLM_RATE_PER_MIN, default 60 a
   minute), answered with 429 and a Retry-After. The proxy also stopped passing
   the body through untouched: `n` is forced to 1 and `max_tokens` is clamped,
   because both multiply the cost of a single allowed call, and a body past
   ~200KB is refused before it leaves.
3. The agent's project tools read and wrote the legacy project module with no
   permission check — the HTTP routes were closed but the agent was a side door.
4. The legacy project module's write routes accepted a write from anyone, and
   took "who did this" (requested_by, uploaded_by) from the body. Writes are
   for system administrators, and the author is whoever is signed in.
5. The BIM routes built and returned a model of every board's items regardless
   of who asked. They are now per board, and the board's membership decides.
6. Dev mode hands identity to whoever names one. It decided "local" from the
   Host header, which the caller writes; and on an App Service a leaked
   CITYOS_AUTH_MODE=dev would have opened the picker to the internet. The
   socket peer decides now, and on App Service dev mode is refused outright.

No test here reaches the network: the outbound DeepSeek call is replaced by a
stub that records what it was sent.
"""
import json

import httpx
import pytest
from sqlalchemy.orm import Session
from starlette.requests import Request

import auth
import main as cityos_main
from models import (Approval, ApprovalStatus, AuditLog, BudgetLineItem,
                    ChangeRequest, Dependency, Document, KPI, Project,
                    ProjectStep)


def _as(uid):
    return {"X-CityOS-User": str(uid)}


# ── 1. the audit log ──────────────────────────────────────────────────

def test_the_audit_log_is_refused_to_a_member_who_is_not_a_system_admin(client, member_id):
    r = client.get("/api/audit-log", headers=_as(member_id))
    assert r.status_code == 403, r.text


def test_the_audit_log_is_open_to_a_system_admin(client, admin_id):
    r = client.get("/api/audit-log", headers=_as(admin_id))
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), list)


# ── 2. the AI budget ──────────────────────────────────────────────────

_REPLY = {"id": "stub", "object": "chat.completion",
          "choices": [{"index": 0, "finish_reason": "stop",
                       "message": {"role": "assistant", "content": "שלום"}}]}


class _FakeResponse:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload
        self.content = json.dumps(payload).encode()
        self.text = self.content.decode()
        self.headers = {"content-type": "application/json"}

    def json(self):
        return self._payload

    def raise_for_status(self):
        return None


@pytest.fixture
def deepseek(monkeypatch):
    """Replace every way the app reaches DeepSeek with a recorder.

    The proxy uses httpx.AsyncClient, the agent uses httpx.post. Both are
    looked up on the module at call time, so patching the module is enough.
    `sent` collects each JSON body that would have left the building."""
    sent = []

    class _FakeAsyncClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None, **kw):
            sent.append(json)
            return _FakeResponse(_REPLY)

        async def request(self, method, url, json=None, **kw):
            sent.append(json)
            return _FakeResponse(_REPLY)

    def _fake_post(url, json=None, **kw):
        sent.append(json)
        return _FakeResponse(_REPLY)

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-not-real")
    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
    monkeypatch.setattr(httpx, "post", _fake_post)
    _clear_llm_budget()
    yield sent
    _clear_llm_budget()


def _clear_llm_budget():
    """Empty the AI budget, so a test starts with a full one and leaves none of
    its spending to the next. It is the "llm" bucket of the shared limiter,
    keyed by user id; conftest clears the whole limiter between tests too, this
    is only so the fixture does not depend on that."""
    for k in [k for k in cityos_main._rl_hits if k[0] == "llm"]:
        cityos_main._rl_hits.pop(k, None)


def _proxy(client, uid, body=None):
    return client.post("/api/llm/v1/chat/completions",
                       json=body or {"messages": [{"role": "user", "content": "hi"}]},
                       headers=_as(uid))


def _agent(client, uid):
    return client.post("/api/ai/query", json={"prompt": "שלום", "model": "kremer"},
                       headers=_as(uid))


def test_a_member_past_the_ai_limit_is_refused_and_told_when_to_return(client, member_id, deepseek, monkeypatch):
    monkeypatch.setenv("CITYOS_LLM_RATE_PER_MIN", "2")
    assert _proxy(client, member_id).status_code == 200
    assert _proxy(client, member_id).status_code == 200
    r = _proxy(client, member_id)
    assert r.status_code == 429, r.text
    assert "retry-after" in {k.lower() for k in r.headers}
    assert int(r.headers["Retry-After"]) > 0
    # the refused call never reached the provider
    assert len(deepseek) == 2


def test_the_proxy_and_the_agent_spend_one_budget(client, member_id, deepseek, monkeypatch):
    monkeypatch.setenv("CITYOS_LLM_RATE_PER_MIN", "2")
    assert _proxy(client, member_id).status_code == 200
    r = _agent(client, member_id)
    assert r.status_code == 200, r.text
    # both doors are now spent, whichever is knocked on next
    r = _agent(client, member_id)
    assert r.status_code == 429, r.text
    assert r.headers.get("Retry-After")
    assert _proxy(client, member_id).status_code == 429


def test_one_person_at_the_ai_limit_does_not_slow_down_another(client, member_id, guinea_id, deepseek, monkeypatch):
    monkeypatch.setenv("CITYOS_LLM_RATE_PER_MIN", "2")
    _proxy(client, member_id)
    _proxy(client, member_id)
    assert _proxy(client, member_id).status_code == 429
    assert _proxy(client, guinea_id).status_code == 200
    assert _agent(client, guinea_id).status_code == 200


def test_the_ai_limit_defaults_to_sixty_a_minute(client, member_id, deepseek, monkeypatch):
    # 60, not 30: the in-page agent makes one proxy call per step and runs up
    # to 40 steps a task, so 30 a minute could cut a fast task off half-way.
    monkeypatch.delenv("CITYOS_LLM_RATE_PER_MIN", raising=False)
    for i in range(60):
        r = _proxy(client, member_id)
        assert r.status_code == 200, f"call {i + 1}: {r.status_code} {r.text}"
    assert _proxy(client, member_id).status_code == 429


def test_the_proxy_asks_the_provider_for_one_answer_of_bounded_length(client, member_id, deepseek):
    r = _proxy(client, member_id, {"messages": [{"role": "user", "content": "hi"}],
                                   "n": 8, "max_tokens": 1_000_000})
    assert r.status_code == 200, r.text
    sent = deepseek[-1]
    assert sent.get("n", 1) == 1
    assert sent["max_tokens"] <= 4096
    assert sent["model"] == "deepseek-chat"


def test_the_proxy_leaves_a_modest_max_tokens_as_asked(client, member_id, deepseek):
    """A clamp, not a rewrite: a caller asking for less than the ceiling gets it."""
    r = _proxy(client, member_id, {"messages": [{"role": "user", "content": "hi"}], "max_tokens": 500})
    assert r.status_code == 200, r.text
    assert deepseek[-1]["max_tokens"] == 500


def test_an_oversized_proxy_body_is_refused_before_it_leaves(client, member_id, deepseek):
    big = "א" * 150_000                     # two bytes each in UTF-8: ~300KB on the wire
    r = _proxy(client, member_id, {"messages": [{"role": "user", "content": big}]})
    assert r.status_code == 413, r.text
    assert deepseek == []


# ── 3. the agent's project tools ──────────────────────────────────────

@pytest.fixture
def a_project():
    with Session(cityos_main.engine) as db:
        p = Project(name="פרויקט בדיקת הרשאות סוכן", department_id=1, planned_budget=1234)
        db.add(p)
        db.commit()
        pid, name = p.id, p.name
    try:
        yield pid, name
    finally:
        with Session(cityos_main.engine) as db:
            db.query(Project).filter(Project.id == pid).delete()
            db.commit()


def _refused(text):
    return isinstance(text, str) and text.strip().startswith("❌")


def test_the_agent_will_not_list_projects_for_a_member(member_id, admin_id, a_project):
    pid, name = a_project
    out = cityos_main.execute_ai_tool("list_projects", {}, member_id)
    assert _refused(out), out
    assert name not in out
    assert name in cityos_main.execute_ai_tool("list_projects", {}, admin_id)


def test_the_agent_will_not_show_a_project_to_a_member(member_id, admin_id, a_project):
    pid, name = a_project
    out = cityos_main.execute_ai_tool("get_project_detail", {"project_id": pid}, member_id)
    assert _refused(out), out
    assert name not in out
    assert name in cityos_main.execute_ai_tool("get_project_detail", {"project_id": pid}, admin_id)


def test_the_agent_will_not_create_a_project_for_a_member(member_id, admin_id):
    marker = "פרויקט שחבר ביקש מהסוכן"
    try:
        out = cityos_main.execute_ai_tool("create_project", {"name": marker}, member_id)
        assert _refused(out), out
        with Session(cityos_main.engine) as db:
            assert db.query(Project).filter(Project.name == marker).count() == 0
        out = cityos_main.execute_ai_tool("create_project", {"name": marker}, admin_id)
        assert not _refused(out), out
        with Session(cityos_main.engine) as db:
            assert db.query(Project).filter(Project.name == marker).count() == 1
    finally:
        with Session(cityos_main.engine) as db:
            db.query(Project).filter(Project.name == marker).delete()
            db.commit()


# ── 4. the legacy project module's writes ─────────────────────────────

_LEGACY_TABLES = (Document, KPI, ChangeRequest, Dependency, Approval,
                  ProjectStep, BudgetLineItem, Project, AuditLog)


@pytest.fixture
def legacy():
    """Two projects and one of everything hanging off them, made in the DB.

    Everything any test here creates — through a route that should have
    refused it, or one that rightly allowed it — has an id past the snapshot
    taken first, and is deleted at the end, children before parents."""
    with Session(cityos_main.engine) as db:
        before = {t: (db.query(t.id).order_by(t.id.desc()).limit(1).scalar() or 0)
                  for t in _LEGACY_TABLES}
        p1 = Project(name="פרויקט ישן א", department_id=1)
        p2 = Project(name="פרויקט ישן ב", department_id=1)
        db.add_all([p1, p2])
        db.flush()
        kpi = KPI(project_id=p1.id, name="מדד", target=10, actual=1, unit="%")
        cr = ChangeRequest(project_id=p1.id, title="בקשה")
        dep = Dependency(source_type="project", source_id=p1.id,
                         target_type="project", target_id=p2.id)
        ap = Approval(entity_type="project", entity_id=p1.id,
                      approver_role="גזבר", status=ApprovalStatus.PENDING)
        db.add_all([kpi, cr, dep, ap])
        db.commit()
        ids = {"p1": p1.id, "p2": p2.id, "kpi": kpi.id, "cr": cr.id,
               "dep": dep.id, "ap": ap.id}
    try:
        yield ids
    finally:
        with Session(cityos_main.engine) as db:
            for t in _LEGACY_TABLES:
                db.query(t).filter(t.id > before[t]).delete(synchronize_session=False)
            db.commit()


def _legacy_writes(ids):
    p, p2 = ids["p1"], ids["p2"]
    return [
        ("POST", "/api/projects", {"name": "פרויקט מחבר"}),
        ("PATCH", f"/api/projects/{p}", {"name": "שונה בידי חבר"}),
        ("POST", f"/api/projects/{p}/recalculate", None),
        ("POST", f"/api/projects/{p}/steps", {"name": "שלב"}),
        ("POST", f"/api/projects/{p}/budget-items", {"name": "סעיף"}),
        ("POST", f"/api/projects/{p}/documents", {"name": "מסמך"}),
        ("POST", "/api/kpis", {"project_id": p, "name": "מדד חדש", "target": 5, "unit": "%"}),
        ("PATCH", f"/api/kpis/{ids['kpi']}", {"actual": 9}),
        ("POST", "/api/dependencies", {"source_id": p2, "target_id": p}),
        ("DELETE", f"/api/dependencies/{ids['dep']}", None),
        ("POST", "/api/change-requests", {"project_id": p, "title": "בקשה מחבר"}),
        ("PATCH", f"/api/change-requests/{ids['cr']}", {"status": "approved"}),
        ("POST", "/api/approvals", {"entity_type": "project", "entity_id": p,
                                    "approver_roles": ["מנכ\"ל"]}),
        ("POST", f"/api/approvals/{ids['ap']}/approve", {"status": "approved"}),
    ]


def _send(client, method, path, body, uid):
    kw = {"headers": _as(uid)}
    if body is not None:
        kw["json"] = body
    elif method in ("POST", "PATCH"):
        kw["json"] = {}
    return client.request(method, path, **kw)


def test_a_member_cannot_write_to_the_legacy_project_module(client, member_id, legacy):
    allowed = []
    for method, path, body in _legacy_writes(legacy):
        r = _send(client, method, path, body, member_id)
        if r.status_code != 403:
            allowed.append(f"{method} {path} → {r.status_code}")
    assert not allowed, "a plain member was not refused:\n" + "\n".join(allowed)
    # and nothing the member sent took effect
    with Session(cityos_main.engine) as db:
        assert db.get(Project, legacy["p1"]).name == "פרויקט ישן א"
        assert db.get(KPI, legacy["kpi"]).actual == 1
        assert db.get(Dependency, legacy["dep"]) is not None
        st = db.get(Approval, legacy["ap"]).status
        assert (st.value if hasattr(st, "value") else st) == "pending"


def test_a_system_admin_can_write_to_the_legacy_project_module(client, admin_id, legacy):
    refused = []
    for method, path, body in _legacy_writes(legacy):
        r = _send(client, method, path, body, admin_id)
        if r.status_code != 200:
            refused.append(f"{method} {path} → {r.status_code} {r.text[:120]}")
    assert not refused, "the system admin was refused:\n" + "\n".join(refused)


def test_a_change_request_is_filed_under_whoever_is_signed_in(client, admin_id, member_id, legacy):
    r = client.post("/api/change-requests",
                    json={"project_id": legacy["p1"], "title": "בקשה בשם אחר",
                          "requested_by": member_id},
                    headers=_as(admin_id))
    assert r.status_code == 200, r.text
    with Session(cityos_main.engine) as db:
        assert db.get(ChangeRequest, r.json()["id"]).requested_by == admin_id


def test_a_project_document_is_filed_under_whoever_is_signed_in(client, admin_id, member_id, legacy):
    r = client.post(f"/api/projects/{legacy['p1']}/documents",
                    json={"name": "מסמך בשם אחר", "uploaded_by": member_id},
                    headers=_as(admin_id))
    assert r.status_code == 200, r.text
    with Session(cityos_main.engine) as db:
        assert db.get(Document, r.json()["id"]).uploaded_by == admin_id


# ── 5. BIM, per board ─────────────────────────────────────────────────

def _ifcopenshell_available():
    try:
        import ifcopenshell  # noqa: F401
        return True
    except Exception:
        return False


@pytest.fixture
def a_private_board(client, admin_id):
    """A board the admin made and invited nobody to."""
    r = client.post("/api/boards", json={"name": "לוח BIM פרטי"}, headers=_as(admin_id))
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    try:
        yield bid
    finally:
        client.delete(f"/api/boards/{bid}", headers=_as(admin_id))


@pytest.mark.parametrize("path", ["/api/bim/viewer-data", "/api/bim/bcf-topics"])
def test_a_non_member_cannot_read_a_boards_bim_model(client, guinea_id, a_private_board, path):
    """Refused before any IFC work is attempted — so this holds whether or not
    ifcopenshell is installed (an import failure would surface as a 500)."""
    r = client.get(f"{path}?board_id={a_private_board}", headers=_as(guinea_id))
    assert r.status_code == 403, r.text


def test_a_board_member_can_read_its_bcf_topics(client, admin_id, a_private_board):
    r = client.get(f"/api/bim/bcf-topics?board_id={a_private_board}", headers=_as(admin_id))
    assert r.status_code == 200, r.text
    assert "topics" in r.json()


def test_a_board_member_can_read_its_bim_viewer_data(client, admin_id, a_private_board):
    if not _ifcopenshell_available():
        pytest.skip("ifcopenshell is not installed in ./venv — the IFC build cannot run, "
                    "so only the permission boundary (above) is checked here")
    r = client.get(f"/api/bim/viewer-data?board_id={a_private_board}", headers=_as(admin_id))
    assert r.status_code == 200, r.text


# ── 6. what dev mode counts as local ──────────────────────────────────

def _request(host, peer):
    scope = {"type": "http", "method": "GET", "path": "/", "query_string": b"",
             "headers": [(b"host", host.encode())], "client": (peer, 50123),
             "server": ("127.0.0.1", 8000), "scheme": "http"}
    return Request(scope)


@pytest.fixture
def not_on_app_service(monkeypatch):
    monkeypatch.delenv("WEBSITE_SITE_NAME", raising=False)


def test_a_request_from_this_machine_to_localhost_is_local(not_on_app_service):
    assert auth._is_local(_request("localhost:8000", "127.0.0.1"))
    assert auth._is_local(_request("localhost", "::1"))


def test_a_host_header_saying_localhost_does_not_make_a_remote_caller_local(not_on_app_service):
    assert not auth._is_local(_request("localhost", "203.0.113.7"))
    assert not auth._is_local(_request("127.0.0.1:8000", "10.0.0.5"))


def test_a_remote_caller_claiming_localhost_is_not_given_dev_mode(monkeypatch, not_on_app_service):
    monkeypatch.setenv("CITYOS_AUTH_MODE", "dev")
    assert auth.effective_auth_mode(_request("localhost", "203.0.113.7")) != "dev"
    assert auth.effective_auth_mode(_request("localhost", "127.0.0.1")) == "dev"


def test_on_app_service_dev_mode_is_refused_even_from_loopback(monkeypatch):
    monkeypatch.setenv("CITYOS_AUTH_MODE", "dev")
    monkeypatch.setenv("WEBSITE_SITE_NAME", "Missions-Qa-Webapp")
    assert auth.effective_auth_mode(_request("localhost", "127.0.0.1")) != "dev"


def test_a_remote_caller_naming_an_admin_over_the_picker_header_is_not_signed_in(not_on_app_service):
    """End to end: the picker header from a non-loopback peer, Host forged to
    localhost, is not an identity."""
    from fastapi.testclient import TestClient
    remote = TestClient(cityos_main.app, client=("203.0.113.7", 40000))
    r = remote.get("/api/users", headers={"host": "localhost", "X-CityOS-User": "1"})
    assert r.status_code == 401, r.text
