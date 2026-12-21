"""HTTP layer for the stage-4 Exposure service.

Owns routing, JSON parsing, authentication and permissions, path-id existence
checks, body validation via ``core.validate_*``, query validation, the
idempotency wrapper and the strict error envelope.  Domain state lives in
``core.Store``; the planner is called by the store.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qsl, unquote, urlsplit

try:  # imported as a package (tests) or as top-level modules (container)
    from . import core
except ImportError:  # pragma: no cover - exercised by the container entry
    import core


_ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_DIGITS_RE = re.compile(r"[0-9]+")
_IDEMPOTENCY_HEADER = "Idempotency-Key"


class _HttpError(Exception):
    """An error decided by the HTTP layer, carrying the response status and code."""

    def __init__(self, status: int, code: str, message: str | None = None):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message or code


class _HtmlPayload:
    """Raw HTML response body for the dashboard route."""

    __slots__ = ("body",)

    def __init__(self, body: bytes):
        self.body = body


def _error_body(code: str, message: str | None = None) -> dict:
    return {"error": {"code": code, "message": message or code}}


def _api_error_parts(exc: Exception) -> tuple[int, dict]:
    status = int(getattr(exc, "status", 500))
    code = getattr(exc, "code", "error") or "error"
    message = getattr(exc, "message", None) or code
    return status, _error_body(code, message)


def _canonical_hash(body) -> str:
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


# (method, pattern, allowed caller kinds or None for public routes, route name)
_ROUTES = (
    ("GET", ("health",), None, "health"),
    ("GET", ("dashboard",), None, "dashboard"),
    ("GET", ("_test", "export"), None, "export"),
    ("POST", ("_test", "reset"), None, "reset"),
    ("POST", ("_test", "import"), None, "import"),
    ("POST", ("releases",), ("feed",), "release_create"),
    ("POST", ("advisories",), ("feed",), "advisory_create"),
    ("POST", ("advisories", "*advisory_id", "exploited"), ("feed",), "advisory_exploited"),
    ("POST", ("advisories", "*advisory_id", "amendments"), ("feed",), "advisory_amend"),
    ("POST", ("advisories", "*advisory_id", "withdrawal"), ("feed",), "advisory_withdraw"),
    ("GET", ("advisories", "*advisory_id"), ("ops",), "advisory_get"),
    ("POST", ("deployments", "*deployment_id", "scans"), ("scanner",), "deployment_scan"),
    ("POST", ("deployments", "*deployment_id", "changes"), ("ops",), "deployment_change"),
    ("GET", ("deployments", "*deployment_id"), ("ops", "team"), "deployment_get"),
    ("GET", ("exposures",), ("ops", "team"), "exposures_list"),
    ("POST", ("tokens",), ("ops",), "token_create"),
    ("POST", ("plans",), ("ops",), "plan_create"),
    ("POST", ("yanks",), ("feed",), "yank_create"),
    ("POST", ("freezes",), ("ops", "team"), "freeze_create"),
    ("POST", ("acceptances",), ("ops", "team"), "acceptance_create"),
    ("GET", ("summary",), ("ops",), "summary_get"),
)


def _match_route(method: str, segments: list[str]):
    """Return (route_name, allowed, params) for the first matching route, else None."""
    for route_method, pattern, allowed, name in _ROUTES:
        if route_method != method or len(pattern) != len(segments):
            continue
        params: dict[str, str] = {}
        matched = True
        for expected, actual in zip(pattern, segments):
            if expected.startswith("*"):
                if actual == "":
                    matched = False
                    break
                params[expected[1:]] = actual
            elif expected != actual:
                matched = False
                break
        if matched:
            return name, allowed, params
    return None


def _wrap_record(key: str, value):
    """Wrap a store record in its response envelope unless the store already did."""
    if isinstance(value, dict) and set(value.keys()) == {key}:
        return value
    return {key: value}


def _reject_json_constant(token: str):
    raise ValueError(f"invalid JSON constant: {token}")


def make_handler(store):
    """Build a BaseHTTPRequestHandler subclass bound to ``store``."""
    write_lock = threading.RLock()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 60

        def log_message(self, fmt, *args):  # noqa: D401 - silence stdlib access log
            return

        # -- HTTP method entry points -------------------------------------
        def do_GET(self):  # noqa: N802
            self._dispatch("GET")

        def do_POST(self):  # noqa: N802
            self._dispatch("POST")

        def do_PUT(self):  # noqa: N802
            self._dispatch("PUT")

        def do_PATCH(self):  # noqa: N802
            self._dispatch("PATCH")

        def do_DELETE(self):  # noqa: N802
            self._dispatch("DELETE")

        def do_HEAD(self):  # noqa: N802
            self._dispatch("HEAD")

        def do_OPTIONS(self):  # noqa: N802
            self._dispatch("OPTIONS")

        # -- plumbing ------------------------------------------------------
        def _dispatch(self, method: str) -> None:
            self._body_consumed = False
            try:
                status, payload = self._handle(method)
            except _HttpError as exc:
                status, payload = exc.status, _error_body(exc.code, exc.message)
            except core.ApiError as exc:
                status, payload = _api_error_parts(exc)
            except Exception as exc:  # pragma: no cover - defensive 500 envelope
                traceback.print_exc(file=sys.stderr)
                status, payload = 500, _error_body("internal_error", str(exc))
            self._discard_unread_body()
            self._send(status, payload)

        def _discard_unread_body(self) -> None:
            if self._body_consumed:
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length == 0:
                return
            if 0 < length <= 1 << 20:
                try:
                    self.rfile.read(length)
                    return
                except OSError:
                    pass
            self.close_connection = True

        def _send(self, status: int, payload) -> None:
            if status == 204 or payload is None:
                body = b""
                content_type = None
            elif isinstance(payload, _HtmlPayload):
                body = payload.body
                content_type = "text/html; charset=utf-8"
            else:
                body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
                content_type = "application/json; charset=utf-8"
            try:
                self.send_response(status)
                if status != 204:
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if body and self.command != "HEAD":
                    self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        # -- request parsing ----------------------------------------------
        def _read_json(self):
            header = self.headers.get("Content-Length")
            if header is None:
                raw = b""
            else:
                try:
                    length = int(header)
                except (TypeError, ValueError):
                    raise _HttpError(422, "validation_failed", "invalid Content-Length") from None
                if length < 0:
                    raise _HttpError(422, "validation_failed", "invalid Content-Length")
                raw = self.rfile.read(length) if length else b""
                self._body_consumed = True
            if not raw:
                raise _HttpError(422, "validation_failed", "malformed body")
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                raise _HttpError(422, "validation_failed", "malformed body") from None
            try:
                return json.loads(text, parse_constant=_reject_json_constant)
            except (ValueError, RecursionError):
                raise _HttpError(422, "validation_failed", "malformed body") from None

        def _json_object(self) -> dict:
            body = self._read_json()
            if not isinstance(body, dict):
                raise _HttpError(422, "validation_failed", "body must be a JSON object")
            return body

        def _authenticate(self) -> dict:
            header = self.headers.get("Authorization")
            if not header:
                raise _HttpError(401, "unauthenticated", "missing token")
            parts = header.split(None, 1)
            token = parts[1].strip() if len(parts) == 2 else ""
            if len(parts) != 2 or parts[0].lower() != "bearer" or not token:
                raise _HttpError(401, "unauthenticated", "invalid token")
            caller = store.caller_for_token(token)
            if caller is None:
                raise _HttpError(401, "unauthenticated", "unknown token")
            return caller

        def _idempotency_key(self) -> str:
            key = self.headers.get(_IDEMPOTENCY_HEADER)
            if key is None or len(key) < 1 or len(key) > 200:
                raise _HttpError(422, "validation_failed", "invalid or missing Idempotency-Key")
            return key

        # -- shared validation/operations ---------------------------------
        def _require_advisory(self, advisory_id: str):
            record = store.get_advisory(advisory_id)
            return _wrap_record("advisory", record)

        def _require_deployment(self, deployment_id: str, caller: dict):
            record = store.get_deployment(deployment_id, caller)
            return _wrap_record("deployment", record)

        def _require_deployment_as_of(self, deployment_id: str, caller: dict, as_of: int):
            record = store.get_deployment(deployment_id, caller, as_of=as_of)
            return _wrap_record("deployment", record)

        def _as_of_query(self, query: str, with_known: bool = False):
            names = ("as_of", "known") if with_known else ("as_of",)
            params: dict[str, str] = {}
            for name, value in parse_qsl(query, keep_blank_values=True):
                if name not in names:
                    continue
                if name in params:
                    raise _HttpError(422, "validation_failed", "duplicate query parameter")
                params[name] = value
            return self._day_params(params)

        @staticmethod
        def _day_params(params: dict):
            as_of = known = None
            if "as_of" in params:
                text = params["as_of"]
                if not _DIGITS_RE.fullmatch(text) or len(text) > 9:
                    raise _HttpError(422, "validation_failed", "invalid as_of")
                as_of = int(text)
            if "known" in params:
                text = params["known"]
                if not _DIGITS_RE.fullmatch(text) or len(text) > 9:
                    raise _HttpError(422, "validation_failed", "invalid known")
                if as_of is None:
                    raise _HttpError(422, "validation_failed", "known needs as_of")
                known = int(text)
            return as_of, known

        def _exposure_query(self, query: str):
            params: dict[str, str] = {}
            for name, value in parse_qsl(query, keep_blank_values=True):
                if name not in ("deployment_id", "limit", "after", "ecosystem", "as_of", "known"):
                    raise _HttpError(422, "validation_failed", "unknown query parameter")
                if name in params:
                    raise _HttpError(422, "validation_failed", "duplicate query parameter")
                params[name] = value
            deployment_id = None
            if "deployment_id" in params:
                deployment_id = params["deployment_id"]
                if not _ID_RE.fullmatch(deployment_id):
                    raise _HttpError(422, "validation_failed", "invalid deployment_id")
            limit = 100
            if "limit" in params:
                text = params["limit"]
                if not _DIGITS_RE.fullmatch(text):
                    raise _HttpError(422, "validation_failed", "invalid limit")
                limit = int(text)
                if limit < 1 or limit > 500:
                    raise _HttpError(422, "validation_failed", "invalid limit")
            after = None
            if "after" in params:
                text = params["after"]
                pieces = text.split("/")
                if len(pieces) != 2 or not all(_ID_RE.fullmatch(piece) for piece in pieces):
                    raise _HttpError(422, "validation_failed", "invalid after")
                after = text
            as_of, known = self._day_params(params)
            ecosystem = None
            if "ecosystem" in params:
                ecosystem = params["ecosystem"]
                if ecosystem not in ("plain", "wren", "heron", "crane"):
                    raise _HttpError(422, "validation_failed", "invalid ecosystem")
            return deployment_id, limit, after, ecosystem, as_of, known

        def _mutating(self, caller: dict, path: str, validate_fn, operation, success_status: int):
            body = self._json_object()
            data = validate_fn(body)
            key = self._idempotency_key()
            body_hash = _canonical_hash(body)
            caller_key = store.caller_key(caller)
            with write_lock:
                record = store.get_idem(caller_key, key)
                if record is not None:
                    if record.get("path") != path or record.get("body_hash") != body_hash:
                        raise _HttpError(409, "idempotency_key_reuse", "idempotency key reuse")
                    return record["status"], record.get("body")
                try:
                    payload = operation(data)
                    status = success_status
                except _HttpError as exc:
                    status, payload = exc.status, _error_body(exc.code, exc.message)
                except core.ApiError as exc:
                    status, payload = _api_error_parts(exc)
                store.put_idem(caller_key, key, {
                    "path": path,
                    "body_hash": body_hash,
                    "status": status,
                    "body": payload,
                })
                return status, payload

        # -- request dispatch ---------------------------------------------
        def _handle(self, method: str):
            split = urlsplit(self.path)
            path = split.path.rstrip("/") or "/"
            segments = [unquote(segment) for segment in path.split("/")[1:]] if path != "/" else []
            matched = _match_route(method, segments)
            if matched is None:
                raise _HttpError(404, "not_found", "not found")
            route, allowed, params = matched

            caller = None
            if allowed is not None:
                caller = self._authenticate()
                if caller.get("kind") not in allowed:
                    raise _HttpError(403, "forbidden", "forbidden")

            if route == "health":
                return 200, {"status": "ok"}

            if route == "dashboard":
                page = pathlib.Path(__file__).resolve().parent / "dashboard.html"
                return 200, _HtmlPayload(page.read_bytes())

            if route == "export":
                return 200, store.export_state()

            if route == "reset":
                body = self._json_object()
                core.validate_reset_body(body)
                with write_lock:
                    store.reset(body)
                return 204, None

            if route == "import":
                doc = self._read_json()
                if not isinstance(doc, dict):
                    raise _HttpError(422, "validation_failed", "invalid import document")
                with write_lock:
                    store.import_state(doc)
                return 204, None

            if route == "release_create":
                return self._mutating(caller, path, core.validate_release_body,
                                      store.add_release, 201)

            if route == "advisory_create":
                return self._mutating(caller, path, core.validate_advisory_body,
                                      store.add_advisory, 201)

            if route == "advisory_exploited":
                advisory_id = params["advisory_id"]
                self._require_advisory(advisory_id)
                return self._mutating(
                    caller, path, core.validate_exploited_body,
                    lambda data: store.flag_exploited(advisory_id, data), 200)

            if route == "advisory_amend":
                advisory_id = params["advisory_id"]
                self._require_advisory(advisory_id)
                return self._mutating(
                    caller, path, core.validate_amendment_body,
                    lambda data: store.amend_advisory(advisory_id, data), 200)

            if route == "advisory_withdraw":
                advisory_id = params["advisory_id"]
                self._require_advisory(advisory_id)
                return self._mutating(
                    caller, path, core.validate_withdrawal_body,
                    lambda data: store.withdraw_advisory(advisory_id, data), 200)

            if route == "advisory_get":
                return 200, self._require_advisory(params["advisory_id"])

            if route == "deployment_scan":
                deployment_id = params["deployment_id"]
                self._require_deployment(deployment_id, caller)
                return self._mutating(
                    caller, path, core.validate_scan_body,
                    lambda data: store.scan(deployment_id, data), 200)

            if route == "deployment_change":
                deployment_id = params["deployment_id"]
                self._require_deployment(deployment_id, caller)
                return self._mutating(
                    caller, path, core.validate_change_body,
                    lambda data: store.change_deployment(deployment_id, data), 200)

            if route == "deployment_get":
                base = self._require_deployment(params["deployment_id"], caller)
                as_of, _ = self._as_of_query(split.query)
                if as_of is None:
                    return 200, base
                return 200, self._require_deployment_as_of(
                    params["deployment_id"], caller, as_of)

            if route == "exposures_list":
                deployment_id, limit, after, ecosystem, as_of, known = self._exposure_query(split.query)
                if deployment_id is not None:
                    self._require_deployment(deployment_id, caller)
                kwargs = {"deployment_id": deployment_id, "ecosystem": ecosystem,
                          "limit": limit, "after": after}
                if as_of is not None:
                    kwargs["as_of"] = as_of
                if known is not None:
                    kwargs["known"] = known
                result = store.list_exposures(caller, **kwargs)
                return 200, result

            if route == "token_create":
                return self._mutating(caller, path, core.validate_token_body,
                                      store.create_token, 200)

            if route == "plan_create":
                def _plan(data):
                    if isinstance(data, dict):
                        return store.create_plan(data["day"], data["slots"])
                    day, slots = data
                    return store.create_plan(day, slots)

                return self._mutating(caller, path, core.validate_plan_body,
                                      _plan, 201)

            if route == "yank_create":
                return self._mutating(caller, path, core.validate_yank_body,
                                      store.create_yank, 200)

            if route == "freeze_create":
                return self._mutating(
                    caller, path, core.validate_freeze_body,
                    lambda data: store.create_freeze(data, caller), 201)

            if route == "acceptance_create":
                return self._mutating(
                    caller, path, core.validate_acceptance_body,
                    lambda data: store.create_acceptance(data, caller), 201)

            if route == "summary_get":
                as_of, known = self._as_of_query(split.query, with_known=True)
                if as_of is None:
                    return 200, store.summary()
                if known is None:
                    return 200, store.summary(as_of=as_of)
                return 200, store.summary(as_of=as_of, known=known)

            raise _HttpError(404, "not_found", "not found")

    return Handler
