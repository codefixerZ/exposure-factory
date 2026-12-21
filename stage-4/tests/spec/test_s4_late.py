"""Spec-derived Stage 4 tests: late scans and the day rule (R22-R26)."""
from __future__ import annotations

import spec_support as sp
from s4_support import S4Test


def libz(version):
    return [{"package": "libz", "version": version}]


class LateScanSpecTest(S4Test):

    def start(self):
        self.setup_libz(severity=50, scan_day=None)
        self.raise_day(20)

    def stale_scan(self, day, expect):
        resp = self.s.post("/deployments/d1/scans", {"day": day, "packages": libz("1.0.0")}, token=sp.SCANNER)
        if expect == 200:
            self.assertEqual(resp.status, 200, f"scan day {day}: {resp.status} {resp.text()[:300]}")
        else:
            self.err(resp, 409, "stale_time")
        return resp

    def test_s4_r22_r23_a_scan_may_be_fourteen_days_late_and_not_fifteen(self):
        """With 20 the highest accepted day: day 6 is accepted, day 5 is `409 stale_time`."""
        self.start()
        self.stale_scan(5, 409)
        self.assertIsNone(self.deployment("d1")["last_scan_day"])
        self.stale_scan(6, 200)
        self.assertEqual(self.deployment("d1")["last_scan_day"], 6)
        self.stale_scan(5, 409)
        self.assertEqual(self.deployment("d1")["last_scan_day"], 6)

    def test_s4_r22_the_limit_moves_with_the_highest_day_and_a_late_scan_does_not_lower_it(self):
        """A scan of day 25 raises the highest day: 11 is accepted, 10 is not; a late scan never lowers it."""
        self.start()
        self.stale_scan(25, 200)
        self.stale_scan(10, 409)
        self.stale_scan(11, 200)
        self.err(self.s.post("/releases", {"package": "late", "version": "1.0.0", "day": 24}, token=sp.FEED),
                 409, "stale_time")
        self.release("late", "1.0.0", day=25)
        self.stale_scan(10, 409)

    def test_s4_r22_a_scan_on_the_highest_day_and_above_is_accepted(self):
        """Equal and higher days are as in stage 1."""
        self.start()
        self.stale_scan(20, 200)
        self.stale_scan(21, 200)
        self.stale_scan(21, 200)
        self.stale_scan(7, 200)
        self.stale_scan(6, 409)

    def test_s4_r22_early_in_the_quarter_every_day_from_zero_is_late_enough(self):
        """With the highest day 10, day 0 is 10 below it: accepted."""
        self.setup_libz(severity=50, scan_day=None)
        self.raise_day(10)
        self.stale_scan(0, 200)
        self.raise_day(14)
        self.stale_scan(0, 200)
        self.raise_day(15)
        self.stale_scan(0, 409)
        self.stale_scan(1, 200)

    def test_s4_r23_r24_every_other_request_keeps_the_day_rule(self):
        """Day 19 with highest 20 is `409 stale_time` for everything that is not a scan; day 20 is accepted."""
        self.setup_libz(severity=50, scan_day=4)
        self.raise_day(20)
        post = lambda path, body, token: self.s.post(path, body, token=token)  # noqa: E731
        stale = [
            ("/releases", {"package": "x", "version": "1.0.0", "day": 19}, sp.FEED),
            ("/advisories", {"advisory_id": "A9", "package": "libz", "ranges": [{"introduced": None, "fixed": "1.0.0"}],
                             "severity": 5, "likelihood": 5, "day": 19}, sp.FEED),
            ("/advisories/A1/exploited", {"day": 19}, sp.FEED),
            ("/advisories/A1/exploited", {"day": 19, "since": 4}, sp.FEED),
            ("/advisories/A1/amendments", {"day": 19, "severity": 10}, sp.FEED),
            ("/advisories/A1/withdrawal", {"day": 19}, sp.FEED),
            ("/deployments/d1/changes", {"day": 19, "criticality": 4}, sp.OPS),
            ("/freezes", {"deployment_id": "d1", "from": 20, "until": 21, "day": 19}, sp.OPS),
            ("/yanks", {"package": "libz", "version": "1.3.0", "day": 19}, sp.FEED),
            ("/plans", {"day": 19, "slots": 1}, sp.OPS),
            ("/tokens", {"team_id": "t1", "token": "fresh", "day": 19}, sp.OPS),
            ("/acceptances", {"deployment_id": "d1", "advisory_id": "A1", "until": 30, "day": 19}, sp.OPS),
        ]
        for path, body, token in stale:
            self.err(post(path, body, token), 409, "stale_time")
        self.assertEqual(self.advisory_get("A1")["amended_day"], None)
        self.change("d1", day=20, criticality=4)
        self.amend("A1", day=20, severity=10)

    def test_s4_r23_a_refused_late_scan_changes_nothing(self):
        """Stale scans and scans refused for another reason leave the deployment as it was."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.0.0"), day=8)
        self.raise_day(30)
        self.stale_scan(15, 409)
        self.assertEqual((self.deployment("d1")["last_scan_day"], len(self.expo())), (8, 1))
        self.err(self.s.post("/deployments/d1/scans", {"day": 20, "packages": libz("9.9.9")}, token=sp.SCANNER),
                 409, "unknown_release")
        self.err(self.s.post("/deployments/d1/scans", {"day": 20, "packages": libz("1.0.0") * 2}, token=sp.SCANNER),
                 422, "validation_failed")
        self.assertEqual(self.deployment("d1")["last_scan_day"], 8)

    def test_s4_r22_the_highest_day_rises_only_with_an_accepted_request(self):
        """A refused scan with day 40 does not move the limit: day 6 is still accepted."""
        self.start()
        self.err(self.s.post("/deployments/d1/scans", {"day": 40, "packages": libz("9.9.9")}, token=sp.SCANNER),
                 409, "unknown_release")
        self.err(self.s.post("/deployments/d1/scans", {"day": 40, "packages": libz("1.0.0") * 2}, token=sp.SCANNER),
                 422, "validation_failed")
        self.err(self.s.post("/deployments/d1/scans", {"day": 40, "packages": libz("1.0.0")}, token=sp.FEED),
                 403, "forbidden")
        self.stale_scan(6, 200)
        self.release("late", "1.0.0", day=20)

    def test_s4_r22_a_repeat_of_an_accepted_late_scan_is_recognised_before_stale_time(self):
        """After the highest day moved on, the same key and body still return the first answer."""
        self.start()
        first = self.s.post("/deployments/d1/scans", {"day": 6, "packages": libz("1.0.0")}, token=sp.SCANNER,
                            key="K-late")
        self.assertEqual(first.status, 200)
        self.raise_day(60)
        again = self.s.post("/deployments/d1/scans", {"day": 6, "packages": libz("1.0.0")}, token=sp.SCANNER,
                            key="K-late")
        self.assertEqual((again.status, again.json()), (200, first.json()))
        self.err(self.s.post("/deployments/d1/scans", {"day": 7, "packages": libz("1.0.0")}, token=sp.SCANNER,
                             key="K-late"), 409, "idempotency_key_reuse")
        self.assertEqual(self.deployment("d1")["last_scan_day"], 6)

    def test_s4_r25_r26_the_answer_to_a_late_scan_shows_the_deployment_as_it_is_now(self):
        """The scan of day 12 stays what the deployment runs; `last_scan_day` is 12."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.2.0"), day=12)
        resp = self.scan("d1", libz("1.0.0"), day=10)
        shown = resp.json()["deployment"]
        self.assertEqual(shown["deployment_id"], "d1")
        self.assertEqual(shown["last_scan_day"], 12)
        self.assertEqual(shown["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.2.0"}])
        self.assertEqual(self.expo(), {})
        self.assertEqual(sorted(self.expo(as_of=11)), [("d1", "A1")])

    def test_s4_r25_late_scans_of_other_deployments_are_independent(self):
        """A scan of d2 on day 3 is not late for d2 because d1 was scanned on day 12."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.2.0"), day=12)
        self.scan("d2", libz("1.0.0"), day=3)
        self.assertEqual(self.deployment("d2")["last_scan_day"], 3)
        self.assertEqual(sorted(self.expo()), [("d2", "A1")])
        self.assertEqual(self.expo()[("d2", "A1")]["opened_day"], 3)
