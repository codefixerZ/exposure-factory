"""Shared support for the verifier's spec-derived Stage 2 tests.

The tests talk only HTTP (and Playwright for /dashboard) to the service described by the
Stage 1 and Stage 2 specs. When EXPOSURE_BASE_URL is set they use that already-running
service. Otherwise they build and start the stage-2 Dockerfile themselves (the spec
delivery contract: build the Dockerfile, run the image with -e PORT=<port> and a port
mapping, and exercise only its HTTP behaviour).
"""
from __future__ import annotations

import atexit
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
import uuid
from pathlib import Path
from urllib.parse import urlsplit


class Response:
    def __init__(self, status: int, body: bytes, headers: dict[str, str]):
        self.status = status
        self.body = body
        self.headers = headers

    def json(self):
        return json.loads(self.body.decode("utf-8"))

    def text(self) -> str:
        try:
            return self.body.decode("utf-8")
        except Exception:
            return repr(self.body)

    def __repr__(self) -> str:
        return f"<Response {self.status} {self.text()[:240]}>"


class Service:
    def __init__(self, stage_dir: Path | None = None, base_url_override: str | None = None) -> None:
        self.base_url = (base_url_override if base_url_override is not None
                         else os.environ.get("EXPOSURE_BASE_URL", "")).rstrip("/")
        self.managed = not bool(self.base_url)
        self.stage_dir = stage_dir
        self.container: str | None = None
        self.image: str | None = None
        self.host = "127.0.0.1"
        self.port: int | None = None
        self.startup_seconds: float | None = None
        self._cleaned = False
        if self.managed:
            self._start_container()
            self.base_url = f"http://{self.host}:{self.port}"
        else:
            parts = urlsplit(self.base_url)
            self.host = parts.hostname or "127.0.0.1"
            self.port = parts.port or (443 if parts.scheme == "https" else 80)

    def _start_container(self) -> None:
        stage_dir = self.stage_dir or Path(__file__).resolve().parents[2]
        dockerfile = stage_dir / "Dockerfile"
        if not dockerfile.exists():
            raise RuntimeError(f"no Dockerfile at {dockerfile}")
        suffix = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
        tag = f"exposure-spec-{suffix}"
        self.image = tag
        self.container = f"exposure-spec-{suffix}"
        build = subprocess.run(
            ["docker", "build", "-q", "-t", tag, str(stage_dir)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        if build.returncode != 0:
            raise RuntimeError(f"docker build failed:\n{build.stdout[-3000:]}")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        started = time.time()
        run = subprocess.run(
            ["docker", "run", "-d", "--name", self.container,
             "-e", f"PORT={self.port}", "-p", f"{self.port}:{self.port}", tag],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        if run.returncode != 0:
            raise RuntimeError(f"docker run failed:\n{run.stdout[-3000:]}")
        atexit.register(self._cleanup)
        self.wait_healthy(60)
        self.startup_seconds = time.time() - started

    def _cleanup(self) -> None:
        if not self.managed or self._cleaned:
            return
        self._cleaned = True
        if self.container:
            subprocess.run(["docker", "rm", "-f", self.container],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if self.image:
            subprocess.run(["docker", "rmi", "-f", self.image],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def wait_healthy(self, timeout: float = 60.0) -> None:
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            if self.managed and self.container:
                insp = subprocess.run(
                    ["docker", "inspect", "-f", "{{.State.Running}}", self.container],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                )
                if insp.returncode == 0 and insp.stdout.strip() == "false":
                    raise RuntimeError("container exited before becoming healthy")
            try:
                resp = self.request("GET", "/health", timeout=1.0)
                if resp.status == 200:
                    return
                last = f"status {resp.status}"
            except Exception as exc:
                last = repr(exc)
            time.sleep(0.1)
        raise RuntimeError(f"service not healthy within {timeout}s: {last}")

    def kill_restart(self) -> None:
        """Kill the service without a graceful shutdown, then start it again."""
        if not self.managed:
            raise RuntimeError("restart tests require run_spec.py to manage the container")
        subprocess.run(["docker", "kill", self.container],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(200):
            insp = subprocess.run(
                ["docker", "inspect", "-f", "{{.State.Running}}", self.container],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            )
            if insp.returncode == 0 and insp.stdout.strip() == "false":
                break
            time.sleep(0.05)
        else:
            raise RuntimeError("container did not stop after docker kill")
        started = subprocess.run(
            ["docker", "start", self.container],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        if started.returncode != 0:
            raise RuntimeError(f"docker start failed: {started.stdout}")
        self.wait_healthy(60)

    def request(self, method: str, path: str, body=None, token: str | None = None,
                headers: dict[str, str] | None = None, raw_body: bytes | None = None,
                timeout: float | None = None) -> Response:
        if timeout is None:
            timeout = 10.0 if (path.startswith("/_test/reset")
                             or path.startswith("/_test/import")) else 1.0
        hdrs: dict[str, str] = {}
        if token is not None:
            hdrs["Authorization"] = f"Bearer {token}"
        data: bytes | None = None
        if raw_body is not None:
            data = raw_body
            hdrs.setdefault("Content-Type", "application/json")
        elif body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        if headers:
            hdrs.update(headers)
        local = self.__dict__.setdefault("_local", threading.local())
        for attempt in (0, 1):
            conn = getattr(local, "conn", None)
            fresh = conn is None
            if fresh:
                conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
                local.conn = conn
            else:
                conn.timeout = timeout
                if conn.sock is not None:
                    conn.sock.settimeout(timeout)
            try:
                conn.request(method, path, body=data, headers=hdrs)
                resp = conn.getresponse()
                payload = resp.read()
                if resp.will_close or (data is not None and resp.status >= 400):
                    conn.close()
                    local.conn = None
                return Response(resp.status, payload, dict(resp.getheaders()))
            except (BrokenPipeError, ConnectionResetError, http.client.RemoteDisconnected,
                    http.client.CannotSendRequest):
                conn.close()
                local.conn = None
                if fresh or attempt:
                    raise
            except BaseException:
                conn.close()
                local.conn = None
                raise

    def get(self, path: str, token: str | None = None, timeout: float | None = None) -> Response:
        return self.request("GET", path, token=token, timeout=timeout)

    def post(self, path: str, body=None, token: str | None = None, key="auto",
             timeout: float | None = None, headers: dict[str, str] | None = None,
             raw_body: bytes | None = None) -> Response:
        hdrs = dict(headers or {})
        if key == "auto":
            key = uuid.uuid4().hex
        if key is not None:
            hdrs["Idempotency-Key"] = key
        return self.request("POST", path, body=body, token=token, headers=hdrs,
                            raw_body=raw_body, timeout=timeout)

    def reset(self, body) -> Response:
        if isinstance(body, (bytes, bytearray)):
            return self.request("POST", "/_test/reset", raw_body=bytes(body), timeout=10.0)
        return self.request("POST", "/_test/reset", body=body, timeout=10.0)

    def export(self) -> Response:
        return self.request("GET", "/_test/export", timeout=1.0)

    def import_doc(self, doc) -> Response:
        if isinstance(doc, (bytes, bytearray, str)):
            payload = doc.encode("utf-8") if isinstance(doc, str) else bytes(doc)
            return self.request("POST", "/_test/import", raw_body=payload, timeout=10.0)
        return self.request("POST", "/_test/import", body=doc, timeout=10.0)


FEED = "feed-token-base"
SCANNER = "scanner-token-base"
OPS = "ops-token-base"
TEAM1 = "team1-token-base"
TEAM2 = "team2-token-base"


def standard_reset_body() -> dict:
    return {
        "teams": [
            {"team_id": "t1", "token": TEAM1},
            {"team_id": "t2", "token": TEAM2},
        ],
        "deployments": [
            {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
            {"deployment_id": "d2", "team_id": "t2", "criticality": 2, "windows": [1, 4]},
        ],
        "feed_token": FEED,
        "scanner_token": SCANNER,
        "ops_token": OPS,
    }


_SERVICE: Service | None = None
_STAGE1_SERVICE: Service | None = None


def svc() -> Service:
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = Service()
    return _SERVICE


def stage1_svc() -> Service:
    """Start (once) the frozen stage-1 service container for stage-1 -> stage-2 upgrade tests."""
    global _STAGE1_SERVICE
    if _STAGE1_SERVICE is None:
        prev_url = os.environ.get("EXPOSURE_STAGE1_BASE_URL", "").strip()
        if prev_url:
            _STAGE1_SERVICE = Service(base_url_override=prev_url)
        else:
            repo_root = Path(__file__).resolve().parents[3]
            _STAGE1_SERVICE = Service(stage_dir=repo_root / "stage-1", base_url_override="")
    return _STAGE1_SERVICE


def reset_standard() -> Service:
    service = svc()
    resp = service.reset(standard_reset_body())
    if resp.status != 204:
        raise AssertionError(f"standard reset failed: {resp.status} {resp.text()[:400]}")
    return service


def new_key() -> str:
    return uuid.uuid4().hex


def assert_error(tc: unittest.TestCase, resp: Response, status: int, code: str) -> dict:
    tc.assertEqual(resp.status, status,
                   f"expected status {status}, got {resp.status}: {resp.text()[:500]}")
    try:
        body = resp.json()
    except Exception:
        tc.fail(f"error response is not JSON: {resp.text()[:500]}")
    tc.assertIsInstance(body, dict)
    error = body.get("error")
    tc.assertIsInstance(error, dict, f"error envelope missing: {body!r}")
    tc.assertEqual(error.get("code"), code, f"wrong error code: {body!r}")
    tc.assertIsInstance(error.get("message"), str)
    return body


class SpecTest(unittest.TestCase):
    """Base class: every test starts from the standard reset state."""

    def setUp(self) -> None:
        self.s = reset_standard()

    # -- assertions ---------------------------------------------------------
    def err(self, resp: Response, status: int, code: str) -> dict:
        return assert_error(self, resp, status, code)

    def assert_shape(self, got, want, where: str = "$") -> None:
        if isinstance(want, dict):
            self.assertIsInstance(got, dict, f"{where}: expected dict, got {got!r}")
            for key, value in want.items():
                self.assertIn(key, got, f"{where}: missing key {key!r} in {got!r}")
                self.assert_shape(got[key], value, f"{where}.{key}")
        elif isinstance(want, list):
            self.assertIsInstance(got, list, f"{where}: expected list, got {got!r}")
            self.assertEqual(len(got), len(want), f"{where}: length mismatch {got!r}")
            for index, (actual, expected) in enumerate(zip(got, want)):
                self.assert_shape(actual, expected, f"{where}[{index}]")
        else:
            self.assertEqual(got, want, f"{where}: expected {want!r}, got {got!r}")

    def assert_no_token(self, resp: Response, token: str) -> None:
        self.assertNotIn(token, resp.text(), "response must not repeat the token")

    # -- HTTP shortcuts -----------------------------------------------------
    def release(self, package: str = "libz", version: str = "1.0.0", day: int = 0,
                token: str = FEED, key="auto", expect: int = 201,
                ecosystem: str | None = None) -> Response:
        body = {"package": package, "version": version, "day": day}
        if ecosystem is not None:
            body["ecosystem"] = ecosystem
        resp = self.s.post("/releases", body, token=token, key=key)
        self.assertEqual(resp.status, expect,
                         f"release {ecosystem or 'plain'} {package} {version} day {day}: "
                         f"{resp.status} {resp.text()[:400]}")
        return resp

    def advisory(self, advisory_id: str = "A1", package: str = "libz", ranges=None,
                 severity: int = 50, likelihood: int = 0, day: int = 0,
                 token: str = FEED, key="auto", expect: int = 201,
                 ecosystem: str | None = None) -> Response:
        if ranges is None:
            ranges = [{"introduced": "1.0.0", "fixed": "1.2.0"}]
        body = {
            "advisory_id": advisory_id, "package": package, "ranges": ranges,
            "severity": severity, "likelihood": likelihood, "day": day,
        }
        if ecosystem is not None:
            body["ecosystem"] = ecosystem
        resp = self.s.post("/advisories", body, token=token, key=key)
        self.assertEqual(resp.status, expect,
                         f"advisory {advisory_id}: {resp.status} {resp.text()[:400]}")
        return resp

    def yank(self, package: str = "libz", version: str = "1.0.0", day: int = 0,
             ecosystem: str | None = None, token: str = FEED, key="auto",
             expect: int = 200) -> Response:
        body = {"package": package, "version": version, "day": day}
        if ecosystem is not None:
            body["ecosystem"] = ecosystem
        resp = self.s.post("/yanks", body, token=token, key=key)
        self.assertEqual(resp.status, expect,
                         f"yank {ecosystem or 'plain'} {package} {version} day {day}: "
                         f"{resp.status} {resp.text()[:400]}")
        return resp

    def freeze(self, deployment_id: str = "d1", from_day: int = 0, until_day: int = 0,
               day: int = 0, token: str = OPS, key="auto", expect: int = 201) -> Response:
        body = {"deployment_id": deployment_id, "from": from_day, "until": until_day, "day": day}
        resp = self.s.post("/freezes", body, token=token, key=key)
        self.assertEqual(resp.status, expect,
                         f"freeze {deployment_id} [{from_day},{until_day}] day {day}: "
                         f"{resp.status} {resp.text()[:400]}")
        return resp

    def flag(self, advisory_id: str = "A1", day: int = 0, token: str = FEED,
             key="auto", expect: int = 200) -> Response:
        resp = self.s.post(f"/advisories/{advisory_id}/exploited", {"day": day},
                           token=token, key=key)
        self.assertEqual(resp.status, expect,
                         f"flag {advisory_id}: {resp.status} {resp.text()[:400]}")
        return resp

    def scan(self, deployment_id: str = "d1", packages=None, day: int = 0,
             token: str = SCANNER, key="auto", expect: int = 200) -> Response:
        if packages is None:
            packages = [{"package": "libz", "version": "1.0.0"}]
        resp = self.s.post(f"/deployments/{deployment_id}/scans",
                           {"day": day, "packages": packages}, token=token, key=key)
        self.assertEqual(resp.status, expect,
                         f"scan {deployment_id} day {day}: {resp.status} {resp.text()[:400]}")
        return resp

    def change(self, deployment_id: str = "d1", day: int = 0, criticality=None,
               windows=None, token: str = OPS, key="auto", expect: int = 200) -> Response:
        body = {"day": day}
        if criticality is not None:
            body["criticality"] = criticality
        if windows is not None:
            body["windows"] = windows
        resp = self.s.post(f"/deployments/{deployment_id}/changes", body,
                           token=token, key=key)
        self.assertEqual(resp.status, expect,
                         f"change {deployment_id}: {resp.status} {resp.text()[:400]}")
        return resp

    def plan(self, day: int = 0, slots: int = 1, token: str = OPS,
             key="auto", expect: int = 201) -> Response:
        resp = self.s.post("/plans", {"day": day, "slots": slots}, token=token, key=key)
        self.assertEqual(resp.status, expect,
                         f"plan day {day} slots {slots}: {resp.status} {resp.text()[:400]}")
        return resp

    def rotate(self, body: dict, token: str = OPS, key="auto", expect: int = 200) -> Response:
        resp = self.s.post("/tokens", body, token=token, key=key)
        self.assertEqual(resp.status, expect,
                         f"tokens {body}: {resp.status} {resp.text()[:400]}")
        return resp

    def deployment(self, deployment_id: str = "d1", token: str = OPS) -> dict:
        resp = self.s.get(f"/deployments/{deployment_id}", token=token)
        self.assertEqual(resp.status, 200,
                         f"GET deployment {deployment_id}: {resp.status} {resp.text()[:400]}")
        body = resp.json()
        self.assertIn("deployment", body)
        return body["deployment"]

    def advisory_get(self, advisory_id: str = "A1", token: str = OPS) -> dict:
        resp = self.s.get(f"/advisories/{advisory_id}", token=token)
        self.assertEqual(resp.status, 200,
                         f"GET advisory {advisory_id}: {resp.status} {resp.text()[:400]}")
        body = resp.json()
        self.assertIn("advisory", body)
        return body["advisory"]

    def exposures(self, token: str = OPS, query: str = "") -> Response:
        path = "/exposures" + (("?" + query) if query else "")
        return self.s.get(path, token=token)

    def exposure_list(self, token: str = OPS, query: str = "") -> list[dict]:
        resp = self.exposures(token, query)
        self.assertEqual(resp.status, 200,
                         f"GET /exposures {query}: {resp.status} {resp.text()[:400]}")
        body = resp.json()
        self.assertIsInstance(body, dict)
        self.assertIn("exposures", body)
        self.assertIn("has_more", body)
        self.assertIsInstance(body["has_more"], bool)
        self.assertIsInstance(body["exposures"], list)
        return body["exposures"]

    def exposures_page(self, token: str = OPS, **params) -> dict:
        query = "&".join(f"{key}={value}" for key, value in params.items())
        resp = self.exposures(token, query)
        self.assertEqual(resp.status, 200,
                         f"GET /exposures?{query}: {resp.status} {resp.text()[:400]}")
        body = resp.json()
        return body

    def summary(self, token: str = OPS) -> dict:
        resp = self.s.get("/summary", token=token)
        self.assertEqual(resp.status, 200,
                         f"GET /summary: {resp.status} {resp.text()[:400]}")
        body = resp.json()
        self.assertIsInstance(body, dict)
        return body

    def raise_day(self, day: int) -> None:
        """Raise the highest accepted day with a harmless new release."""
        self.release("clock-" + uuid.uuid4().hex[:12], "0.0.0", day=day)

    def open_exposure(self, did: str = "d1", day: int = 4, severity: int = 50,
                      version: str = "1.0.0", advisory_id: str = "A1") -> None:
        self.release("libz", version, day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory(advisory_id, "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=severity, day=0)
        self.scan(did, [{"package": "libz", "version": version}], day=day)
