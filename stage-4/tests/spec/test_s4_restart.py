"""Spec-derived Stage 4 tests: what must survive a kill and restart (amendments, acceptances, journal)."""
from __future__ import annotations

import uuid

import spec_support as sp
from s4_support import S4Test


def libz(version):
    return [{"package": "libz", "version": version}]


class RestartSpecTest(S4Test):

    def test_s4_r46_r47_r36_r29_the_history_and_known_views_survive_a_kill(self):
        """Late scan, amendment, withdrawal, flag with since and acceptance are all there after a restart."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.2.0"), day=10)
        self.scan("d1", libz("1.0.0"), day=6)
        self.advisory("A2", "libz", [{"introduced": None, "fixed": "1.1.0"}], severity=20, day=10)
        self.scan("d2", libz("1.0.0"), day=10)
        self.amend("A1", day=11, severity=95)
        self.accept("d2", "A1", until=12, day=11)
        self.withdraw("A2", day=12)
        self.flag_since("A1", day=12, since=8)
        views = [(a, k) for a in (6, 8, 10, 11, 12) for k in (None, 12)]
        before = {v: (self.expo(as_of=v[0], known=v[1]), self.summ(as_of=v[0], known=v[1])) for v in views}
        before_known = (self.expo(as_of=6, known=9), self.expo(as_of=6, known=10), self.expo(as_of=8, known=11))
        advisories = [self.advisory_get("A1"), self.advisory_get("A2")]
        deployments = [self.deployment("d1"), self.deployment("d2")]
        self.s.kill_restart()
        after = {v: (self.expo(as_of=v[0], known=v[1]), self.summ(as_of=v[0], known=v[1])) for v in views}
        self.assertEqual(after, before)
        self.assertEqual((self.expo(as_of=6, known=9), self.expo(as_of=6, known=10),
                          self.expo(as_of=8, known=11)), before_known)
        self.assertEqual([self.advisory_get("A1"), self.advisory_get("A2")], advisories)
        self.assertEqual([self.deployment("d1"), self.deployment("d2")], deployments)
        self.assertEqual(advisories[1]["withdrawn_day"], 12)
        self.assertEqual(advisories[0]["amended_day"], 11)
        self.assertEqual(self.expo(as_of=11)[("d2", "A1")]["accepted_until"], 12)

    def test_s4_r22_r34_the_rules_and_keys_survive_a_kill(self):
        """The highest day, the 14-day bound, answered keys and `withdrawn` are as before the restart."""
        self.setup_libz(severity=50, scan_day=None)
        self.raise_day(20)
        key_scan, key_accept, key_amend = (uuid.uuid4().hex for _ in range(3))
        scan = self.s.post("/deployments/d1/scans", {"day": 6, "packages": libz("1.0.0")}, token=sp.SCANNER,
                           key=key_scan)
        self.assertEqual(scan.status, 200)
        accept = self.accept("d1", "A1", until=25, day=20, key=key_accept)
        amend = self.amend("A1", day=21, severity=75, key=key_amend)
        self.advisory("A2", "libz", [{"introduced": None, "fixed": "1.1.0"}], severity=20, day=21)
        self.withdraw("A2", day=21)
        self.s.kill_restart()
        self.err(self.s.post("/deployments/d1/scans", {"day": 6, "packages": libz("1.2.0")}, token=sp.SCANNER),
                 409, "stale_time")
        self.err(self.s.post("/deployments/d1/scans", {"day": 6, "packages": libz("1.2.0")}, token=sp.SCANNER),
                 409, "stale_time")
        self.err(self.s.post("/releases", {"package": "x", "version": "1.0.0", "day": 20}, token=sp.FEED),
                 409, "stale_time")
        self.scan("d1", libz("1.0.0"), day=7)
        for path, body, token, key, first in (
                ("/deployments/d1/scans", {"day": 6, "packages": libz("1.0.0")}, sp.SCANNER, key_scan, scan),
                ("/acceptances", {"deployment_id": "d1", "advisory_id": "A1", "until": 25, "day": 20}, sp.OPS,
                 key_accept, accept),
                ("/advisories/A1/amendments", {"day": 21, "severity": 75}, sp.FEED, key_amend, amend)):
            again = self.s.post(path, body, token=token, key=key)
            self.assertEqual((again.status, again.json()), (first.status, first.json()), path)
        self.err(self.s.post("/advisories/A2/amendments", {"day": 22, "severity": 10}, token=sp.FEED),
                 409, "withdrawn")
        self.err(self.s.post("/advisories/A2/exploited", {"day": 22}, token=sp.FEED), 409, "withdrawn")
        self.err(self.s.post("/advisories/A2/withdrawal", {"day": 22}, token=sp.FEED), 409, "withdrawn")
        self.assertEqual(self.expo()[("d1", "A1")]["accepted_until"], 25)
