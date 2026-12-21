"""Unit tests for the stage-3 HTTP layer (item 3-http).

These tests exercise ``http_api.make_handler`` end-to-end over loopback sockets
with a fake store implementing the binding interface from
``factory/work/stage-1/decisions.md``. They cover:
- R11-R12: the service module starts a threaded HTTP server and serves /health.
- R34: GET /health returns 200.
- R57: POST /yanks requires an Idempotency-Key.
- R62: POST /freezes requires an Idempotency-Key.
- R68: GET /dashboard serves the public dashboard page as HTML.
- R118-R119: Python standard-library only, no outbound network calls.
Plus the HTTP-owned parts of the runtime contract: strict error envelope,
auth/permission/path/body/key check order, idempotency wrapper and query rules.
"""
from __future__ import annotations

import http.client
import importlib.util
import json
import pathlib
import socket
import sys
import threading
import time
from http.server import ThreadingHTTPServer

import pytest

STAGE_DIR = pathlib.Path(__file__).resolve().parents[2]
if str(STAGE_DIR) not in sys.path:
    sys.path.insert(0, str(STAGE_DIR))

import types  # noqa: E402

try:  # the real core module is owned by item 1-core; stub only if not yet present
    import core as _real_core  # noqa: F401
except ImportError:
    _stub = types.ModuleType("core")

    class _StubApiError(Exception):
        def __init__(self, status=500, code="error", message=None):
            super().__init__(code)
            self.status, self.code, self.message = status, code, message or code

    _stub.ApiError = _StubApiError
    sys.modules["core"] = _stub

import http_api  # noqa: E402
import app as app_module  # noqa: E402

ExposureServer = app_module.ExposureServer


class FakeApiError(Exception):
    def __init__(self, status, code, message=None):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message or code


def _body_for_route(path: str, body):
    if path == "/releases":
        return {"package": body["package"], "version": body["version"], "day": body["day"]}
    if path == "/advisories":
        return {
            "advisory_id": body["advisory_id"],
            "package": body["package"],
            "ranges": body["ranges"],
            "severity": body["severity"],
            "likelihood": body["likelihood"],
            "day": body["day"],
        }
    if path.endswith("/exploited"):
        return {"day": body["day"]}
    if path.endswith("/scans"):
        return {"day": body["day"], "packages": body["packages"]}
    if path.endswith("/changes"):
        out = {"day": body["day"]}
        if "criticality" in body:
            out["criticality"] = body["criticality"]
        if "windows" in body:
            out["windows"] = body["windows"]
        return out
    if path == "/tokens":
        return dict(body)
    if path == "/plans":
        return {"day": body["day"], "slots": body["slots"]}
    return dict(body)


class FakeStore:
    """Implements only the Store methods that http_api is allowed to call."""

    def __init__(self):
        self.calls = []
        self.idem = {}
        self.tokens = {
            "feed-token": {"kind": "feed"},
            "scanner-token": {"kind": "scanner"},
            "ops-token": {"kind": "ops"},
            "team1-token": {"kind": "team", "team_id": "t1"},
            "team2-token": {"kind": "team", "team_id": "t2"},
        }
        self.deployments = {"d1": {"deployment_id": "d1", "team_id": "t1"}}
        self.advisories = {"A1": {"advisory_id": "A1"}}
        self.highest_day = 0
        self.plans = {}
        self.export_doc = {"format": "fake", "payload": {"day": 3}}
        self.import_calls = []
        self.reset_calls = []
        self.raise_on = None

    # -- caller/auth -----------------------------------------------------
    def caller_for_token(self, token):
        return self.tokens.get(token)

    def caller_key(self, caller):
        if caller["kind"] == "team":
            return f"team:{caller['team_id']}"
        return caller["kind"]

    # -- read lookups ----------------------------------------------------
    def get_deployment(self, deployment_id, caller, as_of=None):
        self.calls.append(("get_deployment", deployment_id, as_of))
        row = self.deployments.get(deployment_id)
        if row is None or (caller["kind"] == "team" and row["team_id"] != caller["team_id"]):
            raise FakeApiError(404, "not_found")
        if as_of is not None and (as_of < 0 or as_of > self.highest_day):
            raise FakeApiError(422, "validation_failed")
        return dict(row)

    def get_advisory(self, advisory_id):
        row = self.advisories.get(advisory_id)
        if row is None:
            raise FakeApiError(404, "not_found")
        return dict(row)

    def list_exposures(self, caller, deployment_id=None, ecosystem=None, limit=100, after=None,
                       as_of=None, known=None):
        entry = ("list_exposures", caller, deployment_id, ecosystem, limit, after, as_of)
        self.calls.append(entry if known is None else entry + (known,))
        if as_of is not None and (as_of < 0 or as_of > self.highest_day):
            raise FakeApiError(422, "validation_failed")
        return {"exposures": [], "has_more": False}

    def summary(self, as_of=None, known=None):
        self.calls.append(("summary", as_of) if known is None else ("summary", as_of, known))
        if as_of is not None and (as_of < 0 or as_of > self.highest_day):
            raise FakeApiError(422, "validation_failed")
        return {"day": as_of if as_of is not None else 0, "open_exposures": 0,
                "overdue": 0, "exploited_open": 0, "risk": 0}

    # -- state transfer --------------------------------------------------
    def reset(self, body):
        self.reset_calls.append(body)

    def export_state(self):
        return self.export_doc

    def import_state(self, doc):
        if doc.get("format") not in ("fake", "stage-1"):
            raise FakeApiError(422, "validation_failed")
        self.import_calls.append(doc)

    # -- idempotency -----------------------------------------------------
    def get_idem(self, caller_key, key):
        return self.idem.get((caller_key, key))

    def put_idem(self, caller_key, key, record):
        self.idem[(caller_key, key)] = record

    # -- mutations -------------------------------------------------------
    def _maybe_raise(self):
        if self.raise_on is not None:
            raise self.raise_on

    def add_release(self, data):
        self.calls.append(("add_release", data))
        self._maybe_raise()
        return {"release": {"package": data["package"], "version": data["version"],
                            "day": data["day"]}}

    def add_advisory(self, data):
        self.calls.append(("add_advisory", data))
        self._maybe_raise()
        return {"advisory": {"advisory_id": data["advisory_id"]}}

    def flag_exploited(self, advisory_id, data):
        self.calls.append(("flag_exploited", advisory_id, data))
        self._maybe_raise()
        return {"advisory": {"advisory_id": advisory_id, "exploited_day": data["day"]}}

    def amend_advisory(self, advisory_id, data):
        self.calls.append(("amend_advisory", advisory_id, data))
        self._maybe_raise()
        return {"advisory": {"advisory_id": advisory_id, "amended_day": data["day"]}}

    def withdraw_advisory(self, advisory_id, data):
        self.calls.append(("withdraw_advisory", advisory_id, data))
        self._maybe_raise()
        return {"advisory": {"advisory_id": advisory_id, "withdrawn_day": data["day"]}}

    def create_acceptance(self, data, caller):
        self.calls.append(("create_acceptance", data, caller))
        self._maybe_raise()
        return {"acceptance": {"deployment_id": data["deployment_id"],
                               "advisory_id": data["advisory_id"], "from": data["day"],
                               "until": data["until"]}}

    def scan(self, deployment_id, data):
        self.calls.append(("scan", deployment_id, data))
        self._maybe_raise()
        return {"deployment": {"deployment_id": deployment_id, "packages": data["packages"]}}

    def change_deployment(self, deployment_id, data):
        self.calls.append(("change_deployment", deployment_id, data))
        self._maybe_raise()
        return {"deployment": {"deployment_id": deployment_id}}

    def create_token(self, data):
        self.calls.append(("create_token", data))
        self._maybe_raise()
        return {"token": {"team_id": data.get("team_id"), "day": data["day"]}}

    def create_plan(self, day, slots):
        self.calls.append(("create_plan", day, slots))
        self._maybe_raise()
        return {"plan": {"day": day, "slots": slots, "upgrades": []}}

    def create_yank(self, data):
        self.calls.append(("create_yank", data))
        self._maybe_raise()
        return {"yank": {"ecosystem": data["ecosystem"], "package": data["package"],
                         "version": data["version"], "day": data["day"]}}

    def create_freeze(self, data, caller):
        self.calls.append(("create_freeze", data, caller))
        self._maybe_raise()
        return {"freeze": {"deployment_id": data["deployment_id"], "from": data["from"],
                           "until": data["until"], "day": data["day"]}}


# -- validators, mimicking the core.validate_* contract --------------------

def _need_object(body):
    if not isinstance(body, dict):
        raise FakeApiError(422, "validation_failed")


def validate_reset_body(body):
    _need_object(body)
    required = {"teams", "deployments", "feed_token", "scanner_token", "ops_token"}
    if set(body) != required:
        raise FakeApiError(422, "validation_failed")
    return body


def _day(body):
    _need_object(body)
    day = body.get("day")
    if isinstance(day, bool) or not isinstance(day, int) or day < 0:
        raise FakeApiError(422, "validation_failed")
    return day


def validate_release_body(body):
    _day(body)
    if set(body) != {"package", "version", "day"}:
        raise FakeApiError(422, "validation_failed")
    return {"package": body["package"], "version": body["version"], "day": body["day"]}


def validate_advisory_body(body):
    _day(body)
    if set(body) != {"advisory_id", "package", "ranges", "severity", "likelihood", "day"}:
        raise FakeApiError(422, "validation_failed")
    return dict(body)


def validate_exploited_body(body):
    _day(body)
    if set(body) != {"day"}:
        raise FakeApiError(422, "validation_failed")
    return {"day": body["day"]}


def validate_scan_body(body):
    _day(body)
    if set(body) != {"day", "packages"} or not isinstance(body["packages"], list):
        raise FakeApiError(422, "validation_failed")
    return {"day": body["day"], "packages": body["packages"]}


def validate_change_body(body):
    _day(body)
    if not (set(body) - {"day"}) <= {"criticality", "windows"} or set(body) == {"day"}:
        raise FakeApiError(422, "validation_failed")
    return dict(body)


def validate_token_body(body):
    _day(body)
    if "token" not in body or len(body) < 2:
        raise FakeApiError(422, "validation_failed")
    return dict(body)


def validate_plan_body(body):
    _day(body)
    slots = body.get("slots")
    if isinstance(slots, bool) or not isinstance(slots, int) or not 0 <= slots <= 1000:
        raise FakeApiError(422, "validation_failed")
    if set(body) != {"day", "slots"}:
        raise FakeApiError(422, "validation_failed")
    return {"day": body["day"], "slots": slots}


def validate_yank_body(body):
    _day(body)
    if not {"package", "version", "day"} <= set(body) <= {"package", "version", "day", "ecosystem"}:
        raise FakeApiError(422, "validation_failed")
    return {"ecosystem": body.get("ecosystem", "plain"), "package": body["package"],
            "version": body["version"], "day": body["day"]}


def validate_freeze_body(body):
    day = _day(body)
    if set(body) != {"deployment_id", "from", "until", "day"}:
        raise FakeApiError(422, "validation_failed")
    start, until = body["from"], body["until"]
    if (isinstance(start, bool) or not isinstance(start, int) or start < day
            or isinstance(until, bool) or not isinstance(until, int) or until < start):
        raise FakeApiError(422, "validation_failed")
    return {"deployment_id": body["deployment_id"], "from": start, "until": until,
            "day": day}


def validate_amendment_body(body):
    _day(body)
    if not set(body) <= {"day", "ranges", "severity"} or not set(body) & {"ranges", "severity"}:
        raise FakeApiError(422, "validation_failed")
    return dict(body)


def validate_withdrawal_body(body):
    _day(body)
    if set(body) != {"day"}:
        raise FakeApiError(422, "validation_failed")
    return {"day": body["day"]}


def validate_acceptance_body(body):
    day = _day(body)
    if set(body) != {"deployment_id", "advisory_id", "until", "day"}:
        raise FakeApiError(422, "validation_failed")
    until = body["until"]
    if isinstance(until, bool) or not isinstance(until, int) or until < day:
        raise FakeApiError(422, "validation_failed")
    return dict(body)


class FakeCore:
    ApiError = FakeApiError
    validate_reset_body = staticmethod(validate_reset_body)
    validate_release_body = staticmethod(validate_release_body)
    validate_advisory_body = staticmethod(validate_advisory_body)
    validate_exploited_body = staticmethod(validate_exploited_body)
    validate_scan_body = staticmethod(validate_scan_body)
    validate_change_body = staticmethod(validate_change_body)
    validate_token_body = staticmethod(validate_token_body)
    validate_plan_body = staticmethod(validate_plan_body)
    validate_yank_body = staticmethod(validate_yank_body)
    validate_freeze_body = staticmethod(validate_freeze_body)
    validate_amendment_body = staticmethod(validate_amendment_body)
    validate_withdrawal_body = staticmethod(validate_withdrawal_body)
    validate_acceptance_body = staticmethod(validate_acceptance_body)


@pytest.fixture()
def server(monkeypatch):
    monkeypatch.setattr(http_api, "core", FakeCore)
    store = FakeStore()
    handler = http_api.make_handler(store)
    srv = ExposureServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    yield srv, store
    srv.shutdown()
    srv.server_close()
    thread.join(timeout=2)


def _request(srv, method, path, body=None, token=None, key=None, raw_body=None,
             headers=None, timeout=2.0):
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=timeout)
    hdrs = dict(headers or {})
    if token is not None:
        hdrs["Authorization"] = f"Bearer {token}"
    if key is not None:
        hdrs["Idempotency-Key"] = key
    data = None
    if raw_body is not None:
        data = raw_body
        hdrs.setdefault("Content-Type", "application/json")
    elif body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    try:
        conn.request(method, path, body=data, headers=hdrs)
        resp = conn.getresponse()
        payload = resp.read()
        try:
            parsed = json.loads(payload) if payload else None
        except ValueError:
            parsed = None
        return resp.status, parsed, payload
    finally:
        conn.close()


RELEASE = {"package": "libz", "version": "1.0.0", "day": 0}


# -- R34: health ------------------------------------------------------------

def test_health_returns_200_without_auth(server):
    srv, _ = server
    status, body, _ = _request(srv, "GET", "/health")
    assert status == 200
    assert body == {"status": "ok"}


def test_health_is_reachable_immediately_after_bind(server):
    srv, _ = server
    started = time.monotonic()
    status, _, _ = _request(srv, "GET", "/health", timeout=1.0)
    elapsed = time.monotonic() - started
    assert status == 200
    assert elapsed < 1.0


# -- R11/R12/R118/R119: delivery shape / stdlib only ------------------------

def test_app_module_imports_without_third_party_or_network():
    source = (STAGE_DIR / "app.py").read_text()
    assert "ThreadingHTTPServer" in source
    assert "0.0.0.0" in source
    assert 'os.environ.get("PORT"' in source
    assert "/app/data" in source
    # http_api only imports stdlib + local core
    api_source = (STAGE_DIR / "http_api.py").read_text()
    third_party = ("flask", "fastapi", "django", "requests", "httpx", "aiohttp", "starlette")
    assert not any(name in api_source for name in third_party)
    dockerfile = (STAGE_DIR / "Dockerfile").read_text()
    assert "python:3.12" in dockerfile
    assert "EXPOSE 8080" in dockerfile
    assert "PORT=8080" in dockerfile
    run_md = (STAGE_DIR / "RUN.md").read_text()
    assert "docker build" in run_md and "docker run" in run_md


def test_server_listen_backlog_supports_fifty_in_flight_connections():
    # Regression: the stdlib default request_queue_size is 5, which makes a
    # burst of 50 concurrent connections time out under the 1 s limit.
    assert ExposureServer.request_queue_size >= 64
    assert ExposureServer.daemon_threads is True
    assert ExposureServer.allow_reuse_address is True


def test_dockerfile_copies_exactly_the_service_modules():
    dockerfile = (STAGE_DIR / "Dockerfile").read_text()
    assert ("COPY app.py http_api.py core.py graph.py planner.py versions.py dashboard.html ./"
            in dockerfile)
    assert "mkdir -p /app/data" in dockerfile
    for name in ("app.py", "http_api.py", "core.py", "graph.py", "planner.py", "versions.py",
                 "dashboard.html", "Dockerfile", "RUN.md"):
        assert (STAGE_DIR / name).is_file(), f"missing {name}"


# -- strict error envelope --------------------------------------------------

def test_unknown_route_is_404_error_envelope(server):
    srv, _ = server
    status, body, _ = _request(srv, "GET", "/openapi.json")
    assert status == 404
    assert body["error"]["code"] == "not_found"
    assert isinstance(body["error"]["message"], str)


def test_malformed_json_is_422_validation_failed(server):
    srv, _ = server
    status, body, _ = _request(srv, "POST", "/releases", raw_body=b"{not json",
                                                                  token="feed-token", key="k1")
    assert status == 422
    assert body == {"error": {"code": "validation_failed", "message": "malformed body"}}


def test_non_object_body_is_422(server):
    srv, _ = server
    status, body, _ = _request(srv, "POST", "/releases", raw_body=b"[]",
                               token="feed-token", key="k2")
    assert status == 422
    assert body["error"]["code"] == "validation_failed"


def test_missing_body_is_422(server):
    srv, _ = server
    status, body, _ = _request(srv, "POST", "/releases", token="feed-token", key="k3")
    assert status == 422
    assert body["error"]["code"] == "validation_failed"


# -- auth and permission ----------------------------------------------------

def test_missing_and_unknown_token_are_401(server):
    srv, _ = server
    status, body, _ = _request(srv, "GET", "/summary")
    assert (status, body["error"]["code"]) == (401, "unauthenticated")
    status, body, _ = _request(srv, "GET", "/summary", token="nope")
    assert (status, body["error"]["code"]) == (401, "unauthenticated")


def test_malformed_authorization_header_is_401(server):
    srv, _ = server
    for header in ("Bearer", "Basic abc", "Token x"):
        status, body, _ = _request(srv, "GET", "/summary", headers={"Authorization": header})
        assert (status, body["error"]["code"]) == (401, "unauthenticated")


def test_known_token_without_permission_is_403(server):
    srv, _ = server
    status, body, _ = _request(srv, "GET", "/summary", token="team1-token")
    assert (status, body["error"]["code"]) == (403, "forbidden")
    status, body, _ = _request(srv, "POST", "/releases", RELEASE, token="ops-token",
                               key="perm1")
    assert (status, body["error"]["code"]) == (403, "forbidden")
    status, body, _ = _request(srv, "POST", "/releases", RELEASE, token="scanner-token",
                               key="perm2")
    assert (status, body["error"]["code"]) == (403, "forbidden")


def test_team_cannot_read_another_team_deployment(server):
    srv, store = server
    store.deployments["d2"] = {"deployment_id": "d2", "team_id": "t2"}
    status, _, _ = _request(srv, "GET", "/deployments/d2", token="team1-token")
    assert status == 404
    status, _, _ = _request(srv, "GET", "/deployments/d2", token="ops-token")
    assert status == 200


def test_check_order_token_before_permission_before_path_before_body_before_key(server):
    srv, store = server
    # bad token beats bad permission, bad path and bad body
    status, body, _ = _request(srv, "POST", "/deployments/nope/scans", {"bad": 1},
                               token="bad", key=None)
    assert (status, body["error"]["code"]) == (401, "unauthenticated")
    # permission beats bad path and bad body
    status, body, _ = _request(srv, "POST", "/deployments/nope/changes", {"bad": 1},
                               token="scanner-token", key=None)
    assert (status, body["error"]["code"]) == (403, "forbidden")
    # path id beats bad body
    status, body, _ = _request(srv, "POST", "/deployments/nope/changes", {"bad": 1},
                               token="ops-token", key=None)
    assert (status, body["error"]["code"]) == (404, "not_found")
    # body beats missing key
    status, body, _ = _request(srv, "POST", "/releases", {"package": "libz", "day": 0},
                               token="feed-token", key=None)
    assert (status, body["error"]["code"]) == (422, "validation_failed")
    # missing key beats state
    status, body, _ = _request(srv, "POST", "/releases", RELEASE, token="feed-token", key=None)
    assert (status, body["error"]["code"]) == (422, "validation_failed")


# -- idempotency ------------------------------------------------------------

def test_idempotency_key_length_bounds(server):
    srv, _ = server
    for key in (None, "", "k" * 201):
        status, body, _ = _request(srv, "POST", "/releases", RELEASE, token="feed-token",
                                   key=key)
        assert (status, body["error"]["code"]) == (422, "validation_failed")
    status, _, _ = _request(srv, "POST", "/releases", RELEASE, token="feed-token", key="k")
    assert status == 201
    status, _, _ = _request(srv, "POST", "/releases", {"package": "libz", "version": "1.0.1",
                                                       "day": 0},
                            token="feed-token", key="k" * 200)
    assert status == 201


def test_repeat_same_key_and_body_returns_first_response_without_second_call(server):
    srv, store = server
    status1, body1, _ = _request(srv, "POST", "/releases", RELEASE, token="feed-token", key="r1")
    assert status1 == 201
    status2, body2, _ = _request(srv, "POST", "/releases", RELEASE, token="feed-token", key="r1")
    assert (status2, body2) == (status1, body1)
    assert len([c for c in store.calls if c[0] == "add_release"]) == 1


def test_same_key_different_body_is_409_reuse(server):
    srv, _ = server
    _request(srv, "POST", "/releases", RELEASE, token="feed-token", key="r2")
    status, body, _ = _request(srv, "POST", "/releases",
                               {"package": "libz", "version": "1.0.1", "day": 0},
                               token="feed-token", key="r2")
    assert (status, body["error"]["code"]) == (409, "idempotency_key_reuse")


def test_same_key_different_path_is_409_reuse(server):
    srv, _ = server
    _request(srv, "POST", "/releases", RELEASE, token="feed-token", key="r3")
    status, body, _ = _request(
        srv, "POST", "/advisories",
        {"advisory_id": "A1", "package": "libz",
         "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
         "severity": 10, "likelihood": 0, "day": 0},
        token="feed-token", key="r3")
    assert (status, body["error"]["code"]) == (409, "idempotency_key_reuse")
    # same key name under another caller is a separate scope
    status, _, _ = _request(srv, "POST", "/plans", {"day": 0, "slots": 0},
                            token="ops-token", key="r3")
    assert status == 201


def test_first_refusal_is_replayed(server):
    srv, store = server
    store.raise_on = FakeApiError(409, "already_released")
    status1, body1, _ = _request(srv, "POST", "/releases", RELEASE, token="feed-token", key="r4")
    assert (status1, body1["error"]["code"]) == (409, "already_released")
    store.raise_on = None
    status2, body2, _ = _request(srv, "POST", "/releases", RELEASE, token="feed-token", key="r4")
    assert (status2, body2) == (status1, body1)
    assert len([c for c in store.calls if c[0] == "add_release"]) == 1


def test_keys_are_scoped_to_caller_not_token(server):
    srv, store = server
    _request(srv, "POST", "/releases", RELEASE, token="feed-token", key="r5")
    store.tokens["feed-rotated"] = {"kind": "feed"}
    status, body, _ = _request(srv, "POST", "/releases", RELEASE, token="feed-rotated",
                               key="r5")
    assert status == 201
    assert len([c for c in store.calls if c[0] == "add_release"]) == 1


def test_idempotency_applies_to_all_nine_post_endpoints(server):
    srv, store = server
    endpoints = [
        ("/releases", RELEASE, "feed-token"),
        ("/advisories", {"advisory_id": "A1", "package": "libz",
                         "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                         "severity": 10, "likelihood": 0, "day": 0}, "feed-token"),
        ("/advisories/A1/exploited", {"day": 0}, "feed-token"),
        ("/deployments/d1/scans", {"day": 0, "packages": []}, "scanner-token"),
        ("/deployments/d1/changes", {"day": 0, "criticality": 2}, "ops-token"),
        ("/tokens", {"team_id": "t1", "token": "new-tok", "day": 0}, "ops-token"),
        ("/plans", {"day": 0, "slots": 0}, "ops-token"),
        ("/yanks", {"ecosystem": "heron", "package": "libz", "version": "2.0.0",
                    "day": 0}, "feed-token"),
        ("/freezes", {"deployment_id": "d1", "from": 1, "until": 2, "day": 0},
         "ops-token"),
    ]
    for index, (path, body, token) in enumerate(endpoints):
        status, _, _ = _request(srv, "POST", path, body, token=token, key=None)
        assert status == 422, f"{path} must require Idempotency-Key"
        status, _, _ = _request(srv, "POST", path, body, token=token, key=f"key-{index}")
        assert status in (200, 201), f"{path} accepted {status}"
        status2, body2, _ = _request(srv, "POST", path, body, token=token, key=f"key-{index}")
        assert status2 == status


# -- query validation on /exposures -----------------------------------------

def test_exposures_query_parsing_and_errors(server):
    srv, store = server
    status, _, _ = _request(srv, "GET", "/exposures", token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("list_exposures", {"kind": "ops"}, None, None, 100, None, None)

    status, _, _ = _request(srv, "GET", "/exposures?limit=1&after=d1/A1&deployment_id=d1",
                            token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("list_exposures", {"kind": "ops"}, "d1", None, 1, "d1/A1", None)

    status, _, _ = _request(srv, "GET", "/exposures?ecosystem=heron&limit=7&after=d1/A1",
                            token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("list_exposures", {"kind": "ops"}, None, "heron", 7, "d1/A1",
                               None)

    for ecosystem in ("plain", "wren", "heron", "crane"):
        status, _, _ = _request(srv, "GET", f"/exposures?ecosystem={ecosystem}",
                                token="ops-token")
        assert status == 200
        assert store.calls[-1][3] == ecosystem


@pytest.mark.parametrize("query", [
    "limit=0", "limit=501", "limit=-1", "limit=abc", "limit=1.5",
    "after=d1", "after=d1/A1/x", "after=/A1", "after=d1/", "after=d1/A%201",
    "after=d1/A@1", "after=d1//A1", "after=/", "unknown=1", "limit=1&limit=2",
    "ecosystem=", "ecosystem=other", "ecosystem=HERON",
    "ecosystem=heron&ecosystem=wren", "ecosystem=heron&unknown=1",
    "as_of=", "as_of=-1", "as_of=%2B1", "as_of=1.5", "as_of=abc",
    "as_of=1%20", "as_of=1000000000", "as_of=1&as_of=2", "as_of=1&unknown=1",
])
def test_exposures_bad_query_is_422(server, query):
    srv, _ = server
    status, body, _ = _request(srv, "GET", "/exposures?" + query, token="ops-token")
    assert (status, body["error"]["code"]) == (422, "validation_failed")


def test_r23_r28_exposures_as_of_passes_int_and_keeps_other_params(server):
    srv, store = server
    store.highest_day = 10
    status, _, _ = _request(srv, "GET", "/exposures?as_of=4", token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("list_exposures", {"kind": "ops"}, None, None, 100, None, 4)

    status, _, _ = _request(
        srv,
        "GET",
        "/exposures?as_of=7&ecosystem=heron&limit=3&after=d1/A1&deployment_id=d1",
        token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("list_exposures", {"kind": "ops"}, "d1", "heron", 3, "d1/A1", 7)

    status, body, _ = _request(srv, "GET", "/exposures?as_of=10", token="ops-token")
    assert status == 200
    assert store.calls[-1][-1] == 10
    status, body, _ = _request(srv, "GET", "/exposures?as_of=11", token="ops-token")
    assert (status, body["error"]["code"]) == (422, "validation_failed")


def test_r24_exposures_limit_and_after_checked_before_as_of(server):
    srv, store = server
    # invalid limit wins over invalid as_of
    status, body, _ = _request(srv, "GET", "/exposures?as_of=bad&limit=0", token="ops-token")
    assert (status, body["error"]["code"]) == (422, "validation_failed")
    # invalid after wins over invalid as_of
    status, body, _ = _request(srv, "GET", "/exposures?as_of=bad&after=d1", token="ops-token")
    assert (status, body["error"]["code"]) == (422, "validation_failed")
    # as_of is still rejected once limit/after are valid
    status, body, _ = _request(srv, "GET", "/exposures?as_of=bad&limit=1&after=d1/A1",
                               token="ops-token")
    assert (status, body["error"]["code"]) == (422, "validation_failed")


def test_r23_r24_summary_as_of(server):
    srv, store = server
    store.highest_day = 10
    status, body, _ = _request(srv, "GET", "/summary?as_of=6", token="ops-token")
    assert status == 200
    assert body["day"] == 6
    assert store.calls[-1] == ("summary", 6)

    status, body, _ = _request(srv, "GET", "/summary", token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("summary", None)

    for query in ("as_of=", "as_of=-1", "as_of=%2B1", "as_of=abc", "as_of=1000000000",
                  "as_of=1&as_of=2"):
        status, body, _ = _request(srv, "GET", "/summary?" + query, token="ops-token")
        assert (status, body["error"]["code"]) == (422, "validation_failed"), query

    status, body, _ = _request(srv, "GET", "/summary?as_of=11", token="ops-token")
    assert (status, body["error"]["code"]) == (422, "validation_failed")

    status, _, _ = _request(srv, "GET", "/summary?unknown=1", token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("summary", None)


def test_r29_deployment_as_of(server):
    srv, store = server
    store.highest_day = 10
    status, body, _ = _request(srv, "GET", "/deployments/d1?as_of=5", token="ops-token")
    assert status == 200
    assert body["deployment"]["deployment_id"] == "d1"
    assert store.calls[-1] == ("get_deployment", "d1", 5)

    status, _, _ = _request(srv, "GET", "/deployments/d1", token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("get_deployment", "d1", None)

    for query in ("as_of=", "as_of=-1", "as_of=abc", "as_of=1.5", "as_of=1000000000",
                  "as_of=1&as_of=2"):
        status, body, _ = _request(srv, "GET", "/deployments/d1?" + query, token="ops-token")
        assert (status, body["error"]["code"]) == (422, "validation_failed"), query

    status, body, _ = _request(srv, "GET", "/deployments/d1?as_of=11", token="ops-token")
    assert (status, body["error"]["code"]) == (422, "validation_failed")

    status, _, _ = _request(srv, "GET", "/deployments/d1?unknown=1", token="ops-token")
    assert status == 200

    status, body, _ = _request(srv, "GET", "/deployments/nope?as_of=5", token="ops-token")
    assert (status, body["error"]["code"]) == (404, "not_found")


def test_exposures_deployment_query_404_when_unknown_or_other_team(server):
    srv, store = server
    store.deployments["d2"] = {"deployment_id": "d2", "team_id": "t2"}
    status, body, _ = _request(srv, "GET", "/exposures?deployment_id=missing",
                               token="ops-token")
    assert (status, body["error"]["code"]) == (404, "not_found")
    status, body, _ = _request(srv, "GET", "/exposures?deployment_id=d2",
                               token="team1-token")
    assert (status, body["error"]["code"]) == (404, "not_found")
    status, _, _ = _request(srv, "GET", "/exposures?deployment_id=d2", token="team2-token")
    assert status == 200


# -- state transfer routes --------------------------------------------------

def test_reset_and_import_return_204_and_validate(server):
    srv, store = server
    good = {"teams": [], "deployments": [], "feed_token": "f", "scanner_token": "s",
            "ops_token": "o"}
    status, body, payload = _request(srv, "POST", "/_test/reset", good)
    assert status == 204 and payload == b""
    assert store.reset_calls == [good]
    status, body, _ = _request(srv, "POST", "/_test/reset", {"bad": 1})
    assert (status, body["error"]["code"]) == (422, "validation_failed")
    status, _, _ = _request(srv, "POST", "/_test/import", store.export_doc)
    assert status == 204
    status, body, _ = _request(srv, "POST", "/_test/import", {"format": "other"})
    assert (status, body["error"]["code"]) == (422, "validation_failed")


def test_export_returns_store_document_without_auth(server):
    srv, store = server
    status, body, _ = _request(srv, "GET", "/_test/export")
    assert status == 200
    assert body == store.export_doc


def test_import_passes_stage1_document_to_store(server):
    srv, store = server
    doc = {"format": "stage-1", "payload": {"day": 7}}
    status, _, payload = _request(srv, "POST", "/_test/import", doc)
    assert status == 204 and payload == b""
    assert store.import_calls == [doc]


# -- R68: public dashboard route -------------------------------------------

def test_dashboard_serves_html_without_token(server):
    srv, _ = server
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=2.0)
    try:
        conn.request("GET", "/dashboard")
        resp = conn.getresponse()
        body = resp.read()
    finally:
        conn.close()
    assert resp.status == 200
    assert resp.getheader("Content-Type") == "text/html; charset=utf-8"
    assert body == (STAGE_DIR / "dashboard.html").read_bytes()
    assert body.lstrip().startswith(b"<!")
    assert b"dashboard-token" in body
    assert b"dashboard-error" in body
    assert b"exposures-ecosystem" in body


def test_dashboard_does_not_require_or_reject_authorization(server):
    srv, _ = server
    for headers in ({"Authorization": "Bearer bogus"}, {"Authorization": "Basic x"}):
        status, _, payload = _request(srv, "GET", "/dashboard", headers=headers)
        assert status == 200
        assert payload == (STAGE_DIR / "dashboard.html").read_bytes()


def test_health_stays_json_after_dashboard_route(server):
    srv, _ = server
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=2.0)
    try:
        conn.request("GET", "/health")
        resp = conn.getresponse()
        body = resp.read()
    finally:
        conn.close()
    assert resp.status == 200
    assert resp.getheader("Content-Type") == "application/json; charset=utf-8"
    assert json.loads(body) == {"status": "ok"}


# -- R57: yanked releases ---------------------------------------------------

YANK = {"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 9}


def test_yank_requires_feed_token(server):
    srv, _ = server
    status, body, _ = _request(srv, "POST", "/yanks", YANK, key="y0")
    assert (status, body["error"]["code"]) == (401, "unauthenticated")
    for token in ("ops-token", "scanner-token", "team1-token"):
        status, body, _ = _request(srv, "POST", "/yanks", YANK, token=token, key="y0")
        assert (status, body["error"]["code"]) == (403, "forbidden")


def test_yank_returns_200_and_replays_refusals(server):
    srv, store = server
    status, body, _ = _request(srv, "POST", "/yanks", YANK, token="feed-token", key="y1")
    assert status == 200
    assert body["yank"] == {"ecosystem": "heron", "package": "libz",
                            "version": "2.0.0", "day": 9}
    assert store.calls[-1] == ("create_yank", YANK)

    store.raise_on = FakeApiError(409, "unknown_release")
    status1, body1, _ = _request(srv, "POST", "/yanks", YANK, token="feed-token", key="y2")
    assert (status1, body1["error"]["code"]) == (409, "unknown_release")
    store.raise_on = None
    status2, body2, _ = _request(srv, "POST", "/yanks", YANK, token="feed-token", key="y2")
    assert (status2, body2) == (status1, body1)
    assert len([c for c in store.calls if c[0] == "create_yank"]) == 2


def test_yank_idempotency_body_validation_and_reuse(server):
    srv, store = server
    status, body, _ = _request(srv, "POST", "/yanks", YANK, token="feed-token", key=None)
    assert (status, body["error"]["code"]) == (422, "validation_failed")
    status, body, _ = _request(srv, "POST", "/yanks", {"ecosystem": "heron", "package": "libz"},
                               token="feed-token", key="ybad")
    assert (status, body["error"]["code"]) == (422, "validation_failed")
    status, body, _ = _request(srv, "POST", "/yanks", YANK, token="feed-token", key="y3")
    assert status == 200
    status, body, _ = _request(srv, "POST", "/yanks", YANK, token="feed-token", key="y3")
    assert status == 200
    assert len([c for c in store.calls if c[0] == "create_yank"]) == 1
    changed = dict(YANK, version="2.1.0")
    status, body, _ = _request(srv, "POST", "/yanks", changed, token="feed-token", key="y3")
    assert (status, body["error"]["code"]) == (409, "idempotency_key_reuse")


def test_yank_check_order(server):
    srv, _ = server
    status, body, _ = _request(srv, "POST", "/yanks", {"bad": 1}, token="bad", key=None)
    assert (status, body["error"]["code"]) == (401, "unauthenticated")
    status, body, _ = _request(srv, "POST", "/yanks", {"bad": 1}, token="team1-token", key=None)
    assert (status, body["error"]["code"]) == (403, "forbidden")
    status, body, _ = _request(srv, "POST", "/yanks", {"bad": 1}, token="feed-token", key=None)
    assert (status, body["error"]["code"]) == (422, "validation_failed")
    status, body, _ = _request(srv, "POST", "/yanks", YANK, token="feed-token", key=None)
    assert (status, body["error"]["code"]) == (422, "validation_failed")


# -- R62: freezes -----------------------------------------------------------

FREEZE = {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}


def test_freeze_allows_ops_and_team_and_passes_caller(server):
    srv, store = server
    status, body, _ = _request(srv, "POST", "/freezes", FREEZE, token="ops-token", key="f1")
    assert status == 201
    assert body["freeze"] == {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}
    assert store.calls[-1] == ("create_freeze", FREEZE, {"kind": "ops"})

    status, body, _ = _request(srv, "POST", "/freezes", FREEZE, token="team1-token", key="f2")
    assert status == 201
    assert store.calls[-1] == ("create_freeze", FREEZE,
                               {"kind": "team", "team_id": "t1"})

    for token in ("feed-token", "scanner-token"):
        status, body, _ = _request(srv, "POST", "/freezes", FREEZE, token=token, key="f3")
        assert (status, body["error"]["code"]) == (403, "forbidden")


def test_freeze_idempotency_validation_and_refusals(server):
    srv, store = server
    status, body, _ = _request(srv, "POST", "/freezes", FREEZE, token="ops-token", key=None)
    assert (status, body["error"]["code"]) == (422, "validation_failed")
    bad = dict(FREEZE, until=9)
    status, body, _ = _request(srv, "POST", "/freezes", bad, token="ops-token", key="fb")
    assert (status, body["error"]["code"]) == (422, "validation_failed")
    status, body, _ = _request(srv, "POST", "/freezes", FREEZE, token="ops-token", key="f4")
    assert status == 201
    status, body, _ = _request(srv, "POST", "/freezes", FREEZE, token="ops-token", key="f4")
    assert status == 201
    assert len([c for c in store.calls if c[0] == "create_freeze"]) == 1
    changed = dict(FREEZE, until=16)
    status, body, _ = _request(srv, "POST", "/freezes", changed, token="ops-token", key="f4")
    assert (status, body["error"]["code"]) == (409, "idempotency_key_reuse")

    store.raise_on = FakeApiError(404, "not_found")
    status1, body1, _ = _request(srv, "POST", "/freezes", dict(FREEZE, deployment_id="d2"),
                                 token="team1-token", key="f5")
    assert (status1, body1["error"]["code"]) == (404, "not_found")
    store.raise_on = None
    status2, body2, _ = _request(srv, "POST", "/freezes", dict(FREEZE, deployment_id="d2"),
                                 token="team1-token", key="f5")
    assert (status2, body2) == (status1, body1)
    assert len([c for c in store.calls if c[0] == "create_freeze"]) == 2


# -- response envelopes from store -----------------------------------------

def test_store_responses_are_passed_through(server):
    srv, _ = server
    status, body, _ = _request(srv, "POST", "/deployments/d1/scans",
                               {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]},
                               token="scanner-token", key="scan-1")
    assert status == 200
    assert body["deployment"]["deployment_id"] == "d1"
    status, body, _ = _request(srv, "GET", "/summary", token="ops-token")
    assert status == 200
    assert body["day"] == 0 and body["risk"] == 0


def test_core_api_error_becomes_error_envelope(server):
    srv, store = server
    store.raise_on = FakeApiError(409, "stale_time")
    status, body, _ = _request(srv, "POST", "/releases", RELEASE, token="feed-token", key="stale-1")
    assert status == 409
    assert body["error"]["code"] == "stale_time"


def test_an_unexpected_exception_is_a_json_500(server):
    srv, store = server
    store.raise_on = RuntimeError("boom")
    status, body, _ = _request(srv, "POST", "/releases", RELEASE, token="feed-token", key="err-1")
    assert status == 500
    assert body["error"]["code"] == "internal_error"


# -- concurrency smoke (R16 contract shape: thread-per-request) -------------

def test_fifty_concurrent_health_requests_all_return_200(server):
    srv, _ = server
    barrier = threading.Barrier(50)
    results = []
    lock = threading.Lock()

    def call():
        barrier.wait(timeout=5)
        status, _, _ = _request(srv, "GET", "/health", timeout=2.0)
        with lock:
            results.append(status)

    threads = [threading.Thread(target=call) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert results == [200] * 50


def test_refused_request_with_body_leaves_connection_usable(server):
    srv, _ = server
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=2.0)
    try:
        body = json.dumps({"day": 1, "pad": "x" * 200}).encode()
        conn.request("POST", "/releases", body=body,
                     headers={"Content-Type": "application/json"})
        first = conn.getresponse()
        first.read()
        assert first.status == 401
        conn.request("GET", "/health")
        second = conn.getresponse()
        second.read()
        assert second.status == 200
    finally:
        conn.close()


# -- R5, R8: amendments and withdrawals -------------------------------------

AMEND = {"day": 12, "ranges": [{"introduced": "1.0.0", "fixed": "1.3.0"}], "severity": 85}


def test_r5_amendment_and_withdrawal_are_feed_only_and_reach_the_store(server):
    srv, store = server
    status, body, _ = _request(srv, "POST", "/advisories/A1/amendments", AMEND,
                               token="feed-token", key="am1")
    assert (status, body["advisory"]["amended_day"]) == (200, 12)
    assert store.calls[-1] == ("amend_advisory", "A1", AMEND)

    status, body, _ = _request(srv, "POST", "/advisories/A1/withdrawal", {"day": 14},
                               token="feed-token", key="wd1")
    assert (status, body["advisory"]["withdrawn_day"]) == (200, 14)
    assert store.calls[-1] == ("withdraw_advisory", "A1", {"day": 14})

    for path, payload in (("/advisories/A1/amendments", AMEND),
                          ("/advisories/A1/withdrawal", {"day": 14})):
        for token in ("scanner-token", "ops-token", "team1-token"):
            status, body, _ = _request(srv, "POST", path, payload, token=token, key="x")
            assert (status, body["error"]["code"]) == (403, "forbidden"), (path, token)
        status, body, _ = _request(srv, "POST", path, payload, key="x")
        assert (status, body["error"]["code"]) == (401, "unauthenticated")


def test_r5_unknown_advisory_is_404_and_bad_body_is_422(server):
    srv, store = server
    for path, payload in (("/advisories/nope/amendments", AMEND),
                          ("/advisories/nope/withdrawal", {"day": 14})):
        status, body, _ = _request(srv, "POST", path, payload, token="feed-token", key="n1")
        assert (status, body["error"]["code"]) == (404, "not_found"), path
    assert not [c for c in store.calls if c[0] in ("amend_advisory", "withdraw_advisory")]

    for path, payload in (("/advisories/A1/amendments", {"day": 12}),
                          ("/advisories/A1/amendments", {"day": 12, "severity": 5, "x": 1}),
                          ("/advisories/A1/withdrawal", {"day": 14, "severity": 5}),
                          ("/advisories/A1/withdrawal", {})):
        status, body, _ = _request(srv, "POST", path, payload, token="feed-token", key="b1")
        assert (status, body["error"]["code"]) == (422, "validation_failed"), (path, payload)


def test_r8_amendment_and_withdrawal_need_and_honour_the_idempotency_key(server):
    srv, store = server
    for path, payload, call in (("/advisories/A1/amendments", AMEND, "amend_advisory"),
                                ("/advisories/A1/withdrawal", {"day": 14}, "withdraw_advisory")):
        status, body, _ = _request(srv, "POST", path, payload, token="feed-token", key=None)
        assert (status, body["error"]["code"]) == (422, "validation_failed"), path
        first = _request(srv, "POST", path, payload, token="feed-token", key="k-" + call)
        again = _request(srv, "POST", path, payload, token="feed-token", key="k-" + call)
        assert first[:2] == again[:2] and first[0] == 200
        assert len([c for c in store.calls if c[0] == call]) == 1
        other = dict(payload, day=payload["day"] + 1)
        status, body, _ = _request(srv, "POST", path, other, token="feed-token", key="k-" + call)
        assert (status, body["error"]["code"]) == (409, "idempotency_key_reuse")


def test_r8_store_refusal_such_as_withdrawn_is_returned_and_replayed(server):
    srv, store = server
    store.raise_on = FakeApiError(409, "withdrawn")
    first = _request(srv, "POST", "/advisories/A1/amendments", AMEND, token="feed-token", key="w1")
    assert (first[0], first[1]["error"]["code"]) == (409, "withdrawn")
    store.raise_on = None
    again = _request(srv, "POST", "/advisories/A1/amendments", AMEND, token="feed-token", key="w1")
    assert (again[0], again[1]) == (first[0], first[1])
    assert len([c for c in store.calls if c[0] == "amend_advisory"]) == 1


# -- R30: acceptances --------------------------------------------------------

ACCEPT = {"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 12}


def test_r30_acceptance_allows_ops_and_team_and_passes_caller(server):
    srv, store = server
    status, body, _ = _request(srv, "POST", "/acceptances", ACCEPT, token="ops-token", key="a1")
    assert status == 201
    assert body["acceptance"] == {"deployment_id": "d1", "advisory_id": "A1",
                                  "from": 12, "until": 40}
    assert store.calls[-1] == ("create_acceptance", ACCEPT, {"kind": "ops"})

    status, _, _ = _request(srv, "POST", "/acceptances", ACCEPT, token="team1-token", key="a2")
    assert status == 201
    assert store.calls[-1] == ("create_acceptance", ACCEPT, {"kind": "team", "team_id": "t1"})

    for token in ("feed-token", "scanner-token"):
        status, body, _ = _request(srv, "POST", "/acceptances", ACCEPT, token=token, key="a3")
        assert (status, body["error"]["code"]) == (403, "forbidden"), token
    status, body, _ = _request(srv, "POST", "/acceptances", ACCEPT, key="a3")
    assert (status, body["error"]["code"]) == (401, "unauthenticated")


def test_r30_acceptance_validation_key_and_replay(server):
    srv, store = server
    status, body, _ = _request(srv, "POST", "/acceptances", ACCEPT, token="ops-token", key=None)
    assert (status, body["error"]["code"]) == (422, "validation_failed")
    status, body, _ = _request(srv, "POST", "/acceptances", dict(ACCEPT, until=11),
                               token="ops-token", key="v1")
    assert (status, body["error"]["code"]) == (422, "validation_failed")

    first = _request(srv, "POST", "/acceptances", ACCEPT, token="ops-token", key="r1")
    again = _request(srv, "POST", "/acceptances", ACCEPT, token="ops-token", key="r1")
    assert first[:2] == again[:2] and first[0] == 201
    assert len([c for c in store.calls if c[0] == "create_acceptance"]) == 1
    status, body, _ = _request(srv, "POST", "/acceptances", dict(ACCEPT, until=41),
                               token="ops-token", key="r1")
    assert (status, body["error"]["code"]) == (409, "idempotency_key_reuse")


def test_r30_store_refusals_not_found_and_not_exposed_are_passed_on(server):
    srv, store = server
    for status_code, code in ((404, "not_found"), (409, "not_exposed"), (409, "stale_time")):
        store.raise_on = FakeApiError(status_code, code)
        status, body, _ = _request(srv, "POST", "/acceptances", ACCEPT, token="team1-token",
                                   key="s-" + code)
        assert (status, body["error"]["code"]) == (status_code, code)
    store.raise_on = None


# -- R28: known --------------------------------------------------------------

def test_r28_known_is_passed_to_exposures_and_summary_with_as_of(server):
    srv, store = server
    store.highest_day = 20
    status, _, _ = _request(srv, "GET", "/exposures?as_of=4&known=9&limit=5", token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("list_exposures", {"kind": "ops"}, None, None, 5, None, 4, 9)

    status, _, _ = _request(srv, "GET", "/exposures?as_of=4&known=4&ecosystem=heron",
                            token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("list_exposures", {"kind": "ops"}, None, "heron", 100, None, 4, 4)

    status, body, _ = _request(srv, "GET", "/summary?as_of=3&known=7", token="ops-token")
    assert (status, body["day"]) == (200, 3)
    assert store.calls[-1] == ("summary", 3, 7)


def test_r28_known_without_as_of_or_malformed_is_422_on_both_endpoints(server):
    srv, store = server
    store.highest_day = 20
    queries = ("known=5", "as_of=1&known=", "as_of=1&known=-1", "as_of=1&known=%2B2",
               "as_of=1&known=1.5", "as_of=1&known=abc", "as_of=1&known=1000000000",
               "as_of=1&known=2&known=3", "as_of=1&known=1%20")
    for path in ("/exposures", "/summary"):
        for query in queries:
            status, body, _ = _request(srv, "GET", path + "?" + query, token="ops-token")
            assert (status, body["error"]["code"]) == (422, "validation_failed"), (path, query)
    assert not [c for c in store.calls if c[0] in ("list_exposures", "summary")]


def test_r28_known_is_checked_after_as_of_and_limit(server):
    srv, store = server
    status, body, _ = _request(srv, "GET", "/exposures?limit=0&as_of=abc&known=abc",
                               token="ops-token")
    assert (status, body["error"]["message"]) == (422, "invalid limit")
    status, body, _ = _request(srv, "GET", "/exposures?as_of=abc&known=abc", token="ops-token")
    assert (status, body["error"]["message"]) == (422, "invalid as_of")
    status, body, _ = _request(srv, "GET", "/exposures?known=abc", token="ops-token")
    assert (status, body["error"]["code"]) == (422, "validation_failed")


def test_r28_unknown_deployment_is_404_only_after_query_checks(server):
    srv, store = server
    store.highest_day = 20
    status, body, _ = _request(srv, "GET", "/exposures?deployment_id=nope&as_of=1&known=2",
                               token="ops-token")
    assert (status, body["error"]["code"]) == (404, "not_found")
    status, body, _ = _request(srv, "GET", "/exposures?deployment_id=nope&known=2",
                               token="ops-token")
    assert (status, body["error"]["code"]) == (422, "validation_failed")


def test_r28_deployment_get_ignores_known(server):
    srv, store = server
    store.highest_day = 20
    store.raise_on = None
    status, body, _ = _request(srv, "GET", "/deployments/d1?as_of=5&known=zzz", token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("get_deployment", "d1", 5)
    status, _, _ = _request(srv, "GET", "/deployments/d1?known=zzz", token="ops-token")
    assert status == 200
    assert store.calls[-1] == ("get_deployment", "d1", None)
