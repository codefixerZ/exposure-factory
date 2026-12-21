"""Unit tests for the stage-3 operations dashboard (item 3-http).

Static checks verify the self-contained page (no external hosts) and the required
`data-testid` contract. Browser checks run the real page in headless Chromium
against a tiny local stub of `/summary` and `/exposures` so every state is
exercised: first visit (nothing shown), loading/success, empty list, ecosystem
filter, refresh, and error (bad token hides the whole fleet).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

STAGE_DIR = pathlib.Path(__file__).resolve().parents[2]
DASHBOARD = STAGE_DIR / "dashboard.html"
REPO = STAGE_DIR.parent

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(REPO / "factory/.venv/ms-playwright"))


# -- static contract -------------------------------------------------------

def test_dashboard_is_self_contained_and_loads_nothing_external():
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "http://" not in html and "https://" not in html
    assert "//cdn" not in html.lower()
    assert "@import" not in html
    assert not re.search(r"<link[^>]+href=", html, re.IGNORECASE)
    assert not re.search(r"<script[^>]+src=", html, re.IGNORECASE)
    assert not re.search(r"<img[^>]+src=", html, re.IGNORECASE)
    assert "<style>" in html and "<script>" in html


def test_dashboard_defines_every_required_testid():
    html = DASHBOARD.read_text(encoding="utf-8")
    fixed = [
        "dashboard-token", "dashboard-open", "dashboard-refresh", "dashboard-error",
        "summary-day", "summary-open-exposures", "summary-overdue",
        "summary-exploited-open", "summary-risk", "exposures-ecosystem", "exposures",
    ]
    for name in fixed:
        # fixed controls are static attributes; summary cells may be assigned in JS
        assert (f'data-testid="{name}"' in html or f'"{name}"' in html), \
            f"missing data-testid={name}"
    # dynamic exposure testids are built from the prefix + suffixes
    for suffix in ("-package", "-version", "-due", "-state"):
        assert f'"{suffix}"' in html, f"missing exposure suffix {suffix}"
    assert '"exposure-"' in html


def test_ecosystem_select_has_exactly_five_options_in_order():
    html = DASHBOARD.read_text(encoding="utf-8")
    select = re.search(r'<select[^>]*data-testid="exposures-ecosystem".*?</select>',
                       html, re.DOTALL)
    assert select, "ecosystems select not found"
    values = re.findall(r'<option value="([^"]*)"', select.group(0))
    assert values == ["", "plain", "wren", "heron", "crane"]


def test_page_starts_hidden_before_open():
    html = DASHBOARD.read_text(encoding="utf-8")
    # results panel starts hidden; rows and summary cards are built only after a fetch
    assert 'id="results" hidden' in html
    assert 'data-testid="dashboard-error" role="alert" hidden' in html


# -- browser harness -------------------------------------------------------

SUMMARY = {"day": 41, "open_exposures": 212, "overdue": 9, "exploited_open": 14,
           "risk": 187400}

EXPOSURES = [
    {"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "wren", "package": "libz",
     "version": "1.0.0", "via": ["api"], "opened_day": 4, "fix_by": 34,
     "exploited": False, "overdue": False},
    {"deployment_id": "d1", "advisory_id": "A2", "ecosystem": "heron", "package": "libq",
     "version": "2.0", "via": ["api", "worker"], "opened_day": 5, "fix_by": 35,
     "exploited": True, "overdue": True},
    {"deployment_id": "d2", "advisory_id": "A3", "ecosystem": "crane", "package": "libp",
     "version": "1.0-1", "via": [], "opened_day": 6, "fix_by": 96,
     "exploited": False, "overdue": True},
    {"deployment_id": "d2", "advisory_id": "A4", "ecosystem": "plain", "package": "libz",
     "version": "3.0.0", "via": ["root"], "opened_day": 7, "fix_by": 37,
     "exploited": False, "overdue": False},
]


class StubState:
    def __init__(self):
        self.ops_token = "ops-token"
        self.requests = []
        self.summary = dict(SUMMARY)
        self.exposures = [dict(row) for row in EXPOSURES]


class StubHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    state: StubState = None  # type: ignore[assignment]

    def log_message(self, *args):
        return

    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        raw = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        from urllib.parse import parse_qs, urlsplit
        split = urlsplit(self.path)
        if split.path == "/dashboard":
            self._send(200, DASHBOARD.read_bytes(), "text/html; charset=utf-8")
            return
        auth = self.headers.get("Authorization") or ""
        token = auth[7:] if auth.startswith("Bearer ") else ""
        self.state.requests.append((split.path, split.query, token))
        if token != self.state.ops_token:
            payload = {"error": {"code": "forbidden", "message": "forbidden"}}
            self._send(403 if token else 401, json.dumps(payload))
            return
        if split.path == "/summary":
            self._send(200, json.dumps(self.state.summary))
            return
        if split.path == "/exposures":
            query = parse_qs(split.query, keep_blank_values=True)
            eco = query.get("ecosystem", [""])[0]
            rows = self.state.exposures
            if eco:
                rows = [row for row in rows if row["ecosystem"] == eco]
            limit = int(query.get("limit", ["100"])[0])
            payload = {"exposures": rows[:limit], "has_more": len(rows) > limit}
            self._send(200, json.dumps(payload))
            return
        self._send(404, json.dumps({"error": {"code": "not_found", "message": "not found"}}))


@pytest.fixture()
def stub():
    state = StubState()
    handler = type("BoundStub", (StubHandler,), {"state": state})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    yield srv, state
    srv.shutdown()
    srv.server_close()
    thread.join(timeout=2)


@pytest.fixture(scope="module")
def browser():
    from playwright import sync_api
    with sync_api.sync_playwright() as driver:
        instance = driver.chromium.launch(channel="chromium")
        yield instance
        instance.close()


@pytest.fixture()
def page(browser, stub):
    srv, _ = stub
    context = browser.new_context(base_url=f"http://127.0.0.1:{srv.server_address[1]}")
    context.set_default_timeout(15_000)
    tab = context.new_page()
    yield tab
    context.close()


def tid(name):
    return f"[data-testid='{name}']"


def visible(page, name):
    return page.locator(tid(name)).is_visible()


# -- browser behaviour -----------------------------------------------------

def test_first_visit_shows_no_fleet_and_no_error(page):
    page.goto("/dashboard")
    assert page.locator(tid("dashboard-token")).is_visible()
    assert page.locator(tid("dashboard-open")).is_visible()
    assert page.locator(tid("exposures-ecosystem")).is_visible()
    for name in ("summary-day", "summary-open-exposures", "summary-overdue",
                 "summary-exploited-open", "summary-risk", "exposures"):
        assert not visible(page, name), f"{name} must be hidden before open"
    assert page.locator(tid("dashboard-error")).is_hidden()


def test_open_renders_summary_and_rows_in_order(page, stub):
    srv, state = stub
    page.goto("/dashboard")
    page.fill(tid("dashboard-token"), state.ops_token)
    page.click(tid("dashboard-open"))
    page.locator(tid("summary-day")).wait_for(state="visible")

    for key, testid in (("day", "summary-day"), ("open_exposures", "summary-open-exposures"),
                        ("overdue", "summary-overdue"),
                        ("exploited_open", "summary-exploited-open"),
                        ("risk", "summary-risk")):
        assert page.locator(tid(testid)).inner_text().strip() == str(SUMMARY[key])

    rows = page.locator(f"{tid('exposures')} > *")
    assert rows.count() == len(EXPOSURES)
    ids = [rows.nth(i).get_attribute("data-testid") for i in range(rows.count())]
    assert ids == ["exposure-d1/A1", "exposure-d1/A2", "exposure-d2/A3", "exposure-d2/A4"]

    # per-row children
    assert page.locator(tid("exposure-d1/A1-package")).inner_text().strip() == "wren libz"
    assert page.locator(tid("exposure-d1/A1-version")).inner_text().strip() == "1.0.0"
    assert page.locator(tid("exposure-d1/A1-due")).inner_text().strip() == "34"
    assert page.locator(tid("exposure-d1/A1-state")).inner_text().strip() == "open"
    assert page.locator(tid("exposure-d1/A2-state")).inner_text().strip() == "exploited"
    assert page.locator(tid("exposure-d2/A3-state")).inner_text().strip() == "overdue"
    assert page.locator(tid("exposure-d2/A3-due")).inner_text().strip() == "96"
    assert page.locator(tid("dashboard-error")).is_hidden()

    # the page asked for limit=50 and used the bearer token
    assert any(p == "/summary" for p, _, _ in state.requests)
    exp_reqs = [(q, t) for p, q, t in state.requests if p == "/exposures"]
    assert exp_reqs and "limit=50" in exp_reqs[0][0]
    assert exp_reqs[0][1] == state.ops_token


def test_bad_token_shows_error_and_hides_every_fleet_field(page, stub):
    srv, state = stub
    page.goto("/dashboard")
    page.fill(tid("dashboard-token"), "not-ops")
    page.click(tid("dashboard-open"))
    page.locator(tid("dashboard-error")).wait_for(state="visible")
    assert page.locator(tid("dashboard-error")).inner_text().strip()
    for name in ("summary-day", "summary-open-exposures", "summary-overdue",
                 "summary-exploited-open", "summary-risk", "exposures"):
        assert not visible(page, name), f"{name} must be hidden on error"
    assert page.locator(f"{tid('exposures')} > *").count() == 0

    # then a good token recovers and the error is hidden again
    page.fill(tid("dashboard-token"), state.ops_token)
    page.click(tid("dashboard-open"))
    page.locator(tid("summary-day")).wait_for(state="visible")
    assert page.locator(tid("dashboard-error")).is_hidden()


def test_ecosystem_change_refilters_exposures(page, stub):
    srv, state = stub
    page.goto("/dashboard")
    page.fill(tid("dashboard-token"), state.ops_token)
    page.click(tid("dashboard-open"))
    page.locator(tid("summary-day")).wait_for(state="visible")

    page.select_option(tid("exposures-ecosystem"), "wren")
    page.locator(tid("exposure-d1/A1")).wait_for(state="visible")
    rows = page.locator(f"{tid('exposures')} > *")
    assert rows.count() == 1
    assert rows.nth(0).get_attribute("data-testid") == "exposure-d1/A1"

    exp_reqs = [q for p, q, _ in state.requests if p == "/exposures"]
    assert any("ecosystem=wren" in q for q in exp_reqs)

    page.select_option(tid("exposures-ecosystem"), "crane")
    page.locator(tid("exposure-d2/A3")).wait_for(state="visible")
    assert page.locator(f"{tid('exposures')} > *").count() == 1


def test_refresh_keeps_token_and_ecosystem_filter_and_picks_up_new_data(page, stub):
    srv, state = stub
    page.goto("/dashboard")
    page.fill(tid("dashboard-token"), state.ops_token)
    page.select_option(tid("exposures-ecosystem"), "heron")
    page.click(tid("dashboard-open"))
    page.locator(tid("exposure-d1/A2")).wait_for(state="visible")

    state.summary = {"day": 50, "open_exposures": 1, "overdue": 0, "exploited_open": 0,
                     "risk": 10}
    state.exposures = [
        {"deployment_id": "d3", "advisory_id": "A9", "ecosystem": "heron", "package": "new",
         "version": "1.0", "opened_day": 50, "fix_by": 80, "exploited": False,
         "overdue": False},
    ]
    page.click(tid("dashboard-refresh"))
    page.locator(tid("summary-day")).wait_for(state="visible")
    # wait until day updates
    page.wait_for_function(
        "() => document.querySelector(\"[data-testid='summary-day']\").textContent.trim() === '50'"
    )
    assert page.locator(tid("summary-open-exposures")).inner_text().strip() == "1"
    rows = page.locator(f"{tid('exposures')} > *")
    assert rows.count() == 1
    assert rows.nth(0).get_attribute("data-testid") == "exposure-d3/A9"
    assert page.locator(tid("exposure-d3/A9-package")).inner_text().strip() == "heron new"
    # refresh kept the ecosystem filter
    exp_reqs = [q for p, q, _ in state.requests if p == "/exposures"]
    assert "ecosystem=heron" in exp_reqs[-1]


def test_empty_ecosystem_state_is_explained(page, stub):
    srv, state = stub
    page.goto("/dashboard")
    page.fill(tid("dashboard-token"), state.ops_token)
    page.select_option(tid("exposures-ecosystem"), "plain")
    page.click(tid("dashboard-open"))
    page.locator(tid("summary-day")).wait_for(state="visible")
    # plain has one row in the fixture; use a stub with no rows to test the empty state
    state.exposures = []
    page.click(tid("dashboard-refresh"))
    page.locator("#empty-state").wait_for(state="visible")
    assert page.locator(f"{tid('exposures')} > *").count() == 0
    # summary is still visible: an empty list is data, not an error
    assert visible(page, "summary-day")
    assert page.locator(tid("dashboard-error")).is_hidden()


def test_exposures_container_never_shows_more_than_fifty_rows(page, stub):
    srv, state = stub
    state.exposures = [
        {"deployment_id": f"d{i:03d}", "advisory_id": f"A{i:03d}", "ecosystem": "heron",
         "package": "libz", "version": "1.0", "opened_day": 0, "fix_by": 30,
         "exploited": False, "overdue": False}
        for i in range(80)
    ]
    page.goto("/dashboard")
    page.fill(tid("dashboard-token"), state.ops_token)
    page.click(tid("dashboard-open"))
    page.locator(tid("summary-day")).wait_for(state="visible")
    assert page.locator(f"{tid('exposures')} > *").count() == 50
    # the request itself asked for 50
    exp_reqs = [q for p, q, _ in state.requests if p == "/exposures"]
    assert any("limit=50" in q for q in exp_reqs)


def test_dashboard_is_readable_at_375_768_1280_without_sideways_scroll(page, stub):
    srv, state = stub
    page.goto("/dashboard")
    page.fill(tid("dashboard-token"), state.ops_token)
    page.click(tid("dashboard-open"))
    page.locator(tid("summary-day")).wait_for(state="visible")
    for width in (375, 768, 1280):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(100)
        overflow = page.evaluate(
            "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
        )
        assert overflow <= 1, f"sideways scroll at {width}px: {overflow}px"


def test_accepted_exposure_shows_acceptance_note_and_keeps_its_state_word(page, stub):
    srv, state = stub
    state.exposures[0]["accepted_until"] = 40
    state.exposures[1]["accepted_until"] = None
    page.goto("/dashboard")
    page.fill(tid("dashboard-token"), state.ops_token)
    page.click(tid("dashboard-open"))
    page.locator(tid("exposure-d1/A1")).wait_for(state="visible")

    note = page.locator(tid("exposure-d1/A1-accepted"))
    assert note.inner_text().strip() == "Risk accepted until day 40"
    assert page.locator(tid("exposure-d1/A1-state")).inner_text().strip() == "open"
    assert page.locator(tid("exposure-d1/A2-accepted")).count() == 0
    assert page.locator(tid("exposure-d2/A3-accepted")).count() == 0
