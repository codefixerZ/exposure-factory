"""Spec-derived Stage 2 tests: Browser Dashboard via Playwright (R68-R83, R90)."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

import spec_support as sp


def _tid(name: str) -> str:
    return f'[data-testid="{name}"]'


class DashboardSpecTest(sp.SpecTest):
    _pw = None
    _browser = None

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
            pw_dir = Path(__file__).resolve().parents[3] / "factory" / ".venv" / "ms-playwright"
            if pw_dir.is_dir():
                os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(pw_dir)
        cls._pw = sync_playwright().start()
        cls._browser = cls._pw.chromium.launch()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._browser is not None:
            cls._browser.close()
            cls._browser = None
        if cls._pw is not None:
            cls._pw.stop()
            cls._pw = None
        super().tearDownClass()

    def _new_page(self):
        ctx = self._browser.new_context(base_url=self.s.base_url)
        page = ctx.new_page()
        self.addCleanup(ctx.close)
        return page

    def _open_dashboard(self, page, token: str) -> None:
        page.goto("/dashboard")
        page.fill(_tid("dashboard-token"), token)
        page.click(_tid("dashboard-open"))
        either = f"{_tid('summary-day')}:visible, {_tid('dashboard-error')}:visible"
        page.locator(either).first.wait_for(timeout=5000)

    def test_s2_r68_r90_dashboard_public_html_no_external_hosts(self):
        """GET /dashboard needs no token, returns HTML, and loads nothing from any other host."""
        resp = self.s.get("/dashboard", token=None)
        self.assertEqual(resp.status, 200)
        ctype = next((v for k, v in resp.headers.items() if k.lower() == "content-type"), "")
        self.assertIn("text/html", ctype.lower())

        self.release("libz", "1.0.0", day=0, ecosystem="wren")
        self.release("libz", "1.1.0", day=0, ecosystem="wren")
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}],
                      severity=80, day=0, ecosystem="wren")
        self.scan("d1", [{"ecosystem": "wren", "package": "libz", "version": "1.0.0"}], day=0)

        page = self._new_page()
        origin = urlsplit(self.s.base_url)
        external = []

        def on_request(req):
            parts = urlsplit(req.url)
            if parts.scheme in ("http", "https"):
                if (parts.hostname, parts.port) != (origin.hostname, origin.port):
                    external.append(req.url)

        page.on("request", on_request)
        self._open_dashboard(page, sp.OPS)
        page.select_option(_tid("exposures-ecosystem"), "wren")
        page.click(_tid("dashboard-refresh"))
        page.locator(_tid("summary-day")).wait_for(state="visible", timeout=5000)
        self.assertEqual(external, [], f"dashboard loaded external resources: {external}")

    def test_s2_r69_r70_r71_r83_before_open_no_fleet_visible(self):
        """Before dashboard-open succeeds, no summary-* or exposure-* element is visible, and error is hidden."""
        self.release("libz", "1.0.0", day=0, ecosystem="wren")
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "2.0.0"}],
                      severity=80, day=0, ecosystem="wren")
        self.scan("d1", [{"ecosystem": "wren", "package": "libz", "version": "1.0.0"}], day=0)

        page = self._new_page()
        page.goto("/dashboard")
        self.assertTrue(page.locator(_tid("dashboard-token")).is_visible())
        self.assertTrue(page.locator(_tid("dashboard-open")).is_visible())
        for name in ("summary-day", "summary-open-exposures", "summary-overdue",
                     "summary-exploited-open", "summary-risk"):
            self.assertFalse(page.locator(_tid(name)).is_visible(), f"{name} visible before open")
        self.assertEqual(page.locator('[data-testid^="exposure-"]:visible').count(), 0)
        err_loc = page.locator(_tid("dashboard-error"))
        self.assertTrue(err_loc.count() == 0 or not err_loc.is_visible())

    def test_s2_r72_r75_open_shows_summary_integers(self):
        """dashboard-open reads the fleet with the ops token and shows all five summary fields as plain integers."""
        self.release("libz", "1.0", day=0, ecosystem="heron")
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "2.0"}],
                      severity=95, day=0, ecosystem="heron")
        self.scan("d1", [{"ecosystem": "heron", "package": "libz", "version": "1.0"}], day=0)
        self.flag("A1", day=1)
        self.raise_day(10)  # A1 fix_by = 7, so day 10 is overdue AND exploited

        want = self.summary()
        page = self._new_page()
        self._open_dashboard(page, sp.OPS)

        err_loc = page.locator(_tid("dashboard-error"))
        self.assertTrue(err_loc.count() == 0 or not err_loc.is_visible())

        for field, tid_name in [
            ("day", "summary-day"),
            ("open_exposures", "summary-open-exposures"),
            ("overdue", "summary-overdue"),
            ("exploited_open", "summary-exploited-open"),
            ("risk", "summary-risk"),
        ]:
            text = page.locator(_tid(tid_name)).inner_text().strip()
            self.assertTrue(text.isdigit(), f"{tid_name} must be plain decimal integer, got {text!r}")
            self.assertEqual(text, str(want[field]), f"{tid_name} mismatch")

    def test_s2_r74_invalid_or_non_ops_token_shows_error_hides_fleet(self):
        """Non-ops or invalid token shows dashboard-error with a message and hides all fleet data."""
        self.release("libz", "1.0.0", day=0, ecosystem="wren")
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "2.0.0"}],
                      severity=80, day=0, ecosystem="wren")
        self.scan("d1", [{"ecosystem": "wren", "package": "libz", "version": "1.0.0"}], day=0)

        page = self._new_page()
        # Try wrong token and non-ops valid tokens
        for bad_tok in ("wrong-token", sp.TEAM1, sp.FEED, sp.SCANNER):
            self._open_dashboard(page, bad_tok)
            err_loc = page.locator(_tid("dashboard-error"))
            self.assertTrue(err_loc.is_visible(), f"error not visible for token {bad_tok!r}")
            self.assertTrue(bool(err_loc.inner_text().strip()), "error message must be non-empty")
            for name in ("summary-day", "summary-open-exposures", "summary-overdue",
                         "summary-exploited-open", "summary-risk"):
                self.assertFalse(page.locator(_tid(name)).is_visible(), f"{name} visible on error")
            self.assertEqual(page.locator('[data-testid^="exposure-"]:visible').count(), 0)

        # Succeed with ops token, then fail with bad token -> fleet must disappear again
        self._open_dashboard(page, sp.OPS)
        self.assertTrue(page.locator(_tid("summary-day")).is_visible())
        page.fill(_tid("dashboard-token"), "not-ops")
        page.click(_tid("dashboard-open"))
        page.locator(_tid("dashboard-error")).wait_for(state="visible", timeout=5000)
        self.assertFalse(page.locator(_tid("summary-day")).is_visible())
        self.assertEqual(page.locator('[data-testid^="exposure-"]:visible').count(), 0)

    def test_s2_r76_r77_ecosystem_filter_and_first_50_order(self):
        """exposures-ecosystem has 5 options; exposures shows first 50 of GET /exposures in order."""
        ecos = ("plain", "wren", "heron", "crane")
        for eco in ecos:
            self.release("libz", "1.0.0" if eco in ("plain", "wren") else "1.0", day=0, ecosystem=eco)
        # Create 56 advisories across the 4 ecosystems (14 each) so total exposures > 50
        for i in range(56):
            eco = ecos[i % 4]
            self.advisory(
                f"A{i:02d}", "libz",
                [{"introduced": None, "fixed": "2.0.0" if eco in ("plain", "wren") else "2.0"}],
                severity=50, day=0, ecosystem=eco,
            )
        self.scan("d1", [
            {"ecosystem": eco, "package": "libz", "version": "1.0.0" if eco in ("plain", "wren") else "1.0"}
            for eco in ecos
        ], day=0)

        page = self._new_page()
        self._open_dashboard(page, sp.OPS)

        sel = page.locator(_tid("exposures-ecosystem"))
        self.assertEqual(sel.evaluate("el => el.tagName.toLowerCase()"), "select")
        opt_vals = sel.evaluate("el => Array.from(el.options).map(o => o.value)")
        self.assertEqual(len(opt_vals), 5)
        self.assertEqual(set(opt_vals), {"", "plain", "wren", "heron", "crane"})

        # Default "": first 50 exposures in exact GET /exposures order
        want_all = self.exposure_list(query="limit=50")
        self.assertEqual(len(want_all), 50)
        child_tids = page.locator(_tid("exposures")).evaluate(
            "el => Array.from(el.children).map(c => c.getAttribute('data-testid'))"
        )
        self.assertEqual(
            child_tids,
            [f"exposure-{e['deployment_id']}/{e['advisory_id']}" for e in want_all],
        )

        # Selecting each ecosystem filters rows to that ecosystem in order
        for eco in ecos:
            want_eco = self.exposure_list(query=f"limit=50&ecosystem={eco}")
            page.select_option(_tid("exposures-ecosystem"), eco)
            first_tid = f"exposure-{want_eco[0]['deployment_id']}/{want_eco[0]['advisory_id']}"
            page.locator(_tid(first_tid)).wait_for(state="visible", timeout=5000)
            # Wait until row count matches expected filtered count
            page.wait_for_function(
                """([sel, n]) => {
                    const el = document.querySelector(sel);
                    return el && el.children.length === n;
                }""",
                arg=[_tid("exposures"), len(want_eco)],
                timeout=5000,
            )
            got_tids = page.locator(_tid("exposures")).evaluate(
                "el => Array.from(el.children).map(c => c.getAttribute('data-testid'))"
            )
            self.assertEqual(
                got_tids,
                [f"exposure-{e['deployment_id']}/{e['advisory_id']}" for e in want_eco],
            )

    def test_s2_r78_r79_r80_r81_r82_exposure_row_fields_and_states(self):
        """Each exposure row shows package ('eco pkg'), version, integer fix_by, and state (exploited > overdue > open)."""
        self.release("libh", "2.0", day=0, ecosystem="heron")
        self.release("libw", "1.0.0", day=0, ecosystem="wren")
        self.release("libc", "1.0-1", day=0, ecosystem="crane")

        # A-EXP: sev 95 (fix_by = 7), exploited -> state "exploited" (even when overdue on day 10)
        self.advisory("A-EXP", "libh", [{"introduced": None, "fixed": "3.0"}],
                      severity=95, day=0, ecosystem="heron")
        # A-OVR: sev 90 (fix_by = 7), not exploited -> state "overdue" on day 10
        self.advisory("A-OVR", "libw", [{"introduced": None, "fixed": "2.0.0"}],
                      severity=90, day=0, ecosystem="wren")
        # A-OPN: sev 50 (fix_by = 90), not exploited -> state "open" on day 10
        self.advisory("A-OPN", "libc", [{"introduced": None, "fixed": "2.0-1"}],
                      severity=50, day=0, ecosystem="crane")

        self.scan("d1", [
            {"ecosystem": "heron", "package": "libh", "version": "2.0.0"},
            {"ecosystem": "wren", "package": "libw", "version": "1.0.0"},
            {"ecosystem": "crane", "package": "libc", "version": "1.0-1"},
        ], day=0)
        self.flag("A-EXP", day=1)
        self.raise_day(10)

        page = self._new_page()
        self._open_dashboard(page, sp.OPS)

        checks = [
            ("d1/A-EXP", "heron libh", "2.0.0", "7", "exploited"),
            ("d1/A-OVR", "wren libw", "1.0.0", "7", "overdue"),
            ("d1/A-OPN", "crane libc", "1.0-1", "90", "open"),
        ]
        for key, pkg_txt, ver_txt, due_txt, state_txt in checks:
            row = f"exposure-{key}"
            self.assertTrue(page.locator(_tid(row)).is_visible(), f"row {row} not visible")
            self.assertEqual(page.locator(_tid(f"{row}-package")).inner_text().strip(), pkg_txt)
            self.assertEqual(page.locator(_tid(f"{row}-version")).inner_text().strip(), ver_txt)
            self.assertEqual(page.locator(_tid(f"{row}-due")).inner_text().strip(), due_txt)
            self.assertEqual(page.locator(_tid(f"{row}-state")).inner_text().strip(), state_txt)

    def test_s2_r73_refresh_keeps_token_and_ecosystem_filter(self):
        """dashboard-refresh re-reads the fleet while keeping the token and chosen ecosystem filter."""
        self.release("libh", "1.0", day=0, ecosystem="heron")
        self.release("libw", "1.0.0", day=0, ecosystem="wren")
        self.advisory("A1", "libh", [{"introduced": None, "fixed": "2.0"}],
                      severity=70, day=0, ecosystem="heron")
        self.advisory("A2", "libw", [{"introduced": None, "fixed": "2.0.0"}],
                      severity=70, day=0, ecosystem="wren")
        self.scan("d1", [
            {"ecosystem": "heron", "package": "libh", "version": "1.0"},
            {"ecosystem": "wren", "package": "libw", "version": "1.0.0"},
        ], day=0)

        page = self._new_page()
        self._open_dashboard(page, sp.OPS)
        page.select_option(_tid("exposures-ecosystem"), "heron")
        page.wait_for_function(
            "sel => document.querySelector(sel).children.length === 1",
            arg=_tid("exposures"),
            timeout=5000,
        )

        # Mutate fleet on day 5: add another heron exposure on d2 and flag A1 exploited
        self.scan("d2", [{"ecosystem": "heron", "package": "libh", "version": "1.0"}], day=5)
        self.flag("A1", day=5)

        page.click(_tid("dashboard-refresh"))
        page.wait_for_function(
            """([daySel, expSel]) => {
                const d = document.querySelector(daySel);
                const e = document.querySelector(expSel);
                return d && d.textContent.trim() === '5' && e && e.children.length === 2;
            }""",
            arg=[_tid("summary-day"), _tid("exposures")],
            timeout=5000,
        )
        # Ecosystem filter stayed "heron"
        self.assertEqual(page.locator(_tid("exposures-ecosystem")).input_value(), "heron")
        self.assertEqual(page.locator(_tid("exposure-d1/A1-state")).inner_text().strip(), "exploited")
        self.assertTrue(page.locator(_tid("exposure-d2/A1")).is_visible())
        self.assertEqual(page.locator(_tid("exposure-d1/A2")).count(), 0)
