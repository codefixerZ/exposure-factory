"""Spec-derived Stage 4 tests: importing a stage-3 export and own-export round trips (R41-R44)."""
from __future__ import annotations

import uuid

import spec_support as sp
from s4_support import S4Test, rq, stage3_svc


class ImportStage3SpecTest(S4Test):

    def build_stage3_world(self):
        """Runs a quarter on the stage-3 service; returns (service, [(path, body, key, token, response)])."""
        s3 = stage3_svc()
        self.assertEqual(s3.reset(sp.standard_reset_body()).status, 204)
        sent = []

        def post(path, body, token, expect):
            key = uuid.uuid4().hex
            resp = s3.post(path, body, token=token, key=key)
            self.assertEqual(resp.status, expect, f"stage-3 {path}: {resp.status} {resp.text()[:300]}")
            sent.append((path, body, key, token, resp))
            return resp

        post("/releases", {"package": "libz", "version": "1.0.0", "day": 1}, sp.FEED, 201)
        post("/releases", {"package": "libz", "version": "1.1.0", "day": 1}, sp.FEED, 201)
        post("/releases", {"package": "libz", "version": "1.2.0", "day": 1}, sp.FEED, 201)
        post("/releases", {"package": "api", "version": "1.0.0", "day": 1,
                           "requires": [rq("libz", "1.0.0", None)]}, sp.FEED, 201)
        post("/advisories", {"advisory_id": "A1", "package": "libz",
                             "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                             "severity": 75, "likelihood": 100, "day": 2}, sp.FEED, 201)
        post("/advisories", {"advisory_id": "A2", "package": "api",
                             "ranges": [{"introduced": None, "fixed": "2.0.0"}],
                             "severity": 20, "likelihood": 0, "day": 2}, sp.FEED, 201)
        post("/deployments/d1/scans", {"day": 3, "packages": [
            {"package": "api", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}]}, sp.SCANNER, 200)
        post("/deployments/d2/scans", {"day": 3, "packages": [{"package": "libz", "version": "1.1.0"}]},
             sp.SCANNER, 200)
        post("/freezes", {"deployment_id": "d1", "from": 14, "until": 14, "day": 4}, sp.OPS, 201)
        post("/advisories/A1/exploited", {"day": 5}, sp.FEED, 200)
        post("/plans", {"day": 8, "slots": 2}, sp.OPS, 201)
        post("/deployments/d2/changes", {"day": 8, "criticality": 4}, sp.OPS, 200)
        post("/releases", {"package": "libz", "version": "1.0.0", "day": 8}, sp.FEED, 409)
        return s3, sent

    def imported(self):
        s3, sent = self.build_stage3_world()
        doc = s3.export().json()
        want = {
            "summary": s3.get("/summary", token=sp.OPS).json(),
            "exposures": s3.get("/exposures?limit=500", token=sp.OPS).json()["exposures"],
            "deps": {d: s3.get(f"/deployments/{d}", token=sp.OPS).json() for d in ("d1", "d2")},
            "advisories": {a: s3.get(f"/advisories/{a}", token=sp.OPS).json() for a in ("A1", "A2")},
        }
        imp = self.s.import_doc(doc)
        self.assertEqual(imp.status, 204, f"{imp.status} {imp.text()[:400]}")
        return sent, want

    # -- R41, R42: state as exported -------------------------------------------------------------
    def test_s4_r41_r42_the_state_of_a_stage_three_export_is_as_exported(self):
        """Summary, exposures and deployments equal the stage-3 answers; advisories have null amended/withdrawn days."""
        sent, want = self.imported()
        self.assertEqual(self.s.get("/summary", token=sp.OPS).json(), want["summary"])
        got = self.expo()
        self.assertEqual(len(got), len(want["exposures"]))
        self.assertGreaterEqual(len(got), 2)
        for old in want["exposures"]:
            new = got[(old["deployment_id"], old["advisory_id"])]
            self.assertIsNone(new["accepted_until"])
            self.assertEqual({k: v for k, v in new.items() if k != "accepted_until"}, old)
        for d, old in want["deps"].items():
            self.assertEqual(self.s.get(f"/deployments/{d}", token=sp.OPS).json(), old)
        for a, old in want["advisories"].items():
            new = self.advisory_get(a)
            self.assertIsNone(new["amended_day"])
            self.assertIsNone(new["withdrawn_day"])
            self.assertEqual({k: v for k, v in new.items() if k not in ("amended_day", "withdrawn_day")},
                             old["advisory"])

    def test_s4_r42_the_quarter_continues_from_where_the_export_left_it(self):
        """Plans of the same day, stale days and freezes of the document are kept; the new features work."""
        self.imported()
        self.err(self.s.post("/plans", {"day": 8, "slots": 1}, token=sp.OPS), 409, "already_planned")
        self.err(self.s.post("/releases", {"package": "late", "version": "1.0.0", "day": 7}, token=sp.FEED),
                 409, "stale_time")
        self.assertEqual(self.plan(day=14, slots=3).json()["plan"]["upgrades"], [])
        self.assertIn(("d1", "A2"), self.expo())
        self.amend("A1", day=15, severity=95)
        self.assertEqual(self.advisory_get("A1")["amended_day"], 15)
        self.accept("d2", "A1", until=20, day=15)
        self.assertEqual(self.expo()[("d2", "A1")]["accepted_until"], 20)
        self.withdraw("A2", day=16)
        self.assertEqual(self.advisory_get("A2")["withdrawn_day"], 16)
        self.assertNotIn(("d1", "A2"), self.expo())
        self.scan("d2", [{"package": "libz", "version": "1.1.0"}], day=17)

    def test_s4_r43_every_completed_response_of_the_document_repeats_exactly(self):
        """Same key and body: the stage-3 status and body, without the new keys; another body is key reuse."""
        sent, want = self.imported()
        for path, body, key, token, first in sent:
            again = self.s.post(path, body, token=token, key=key)
            self.assertEqual(again.status, first.status, path)
            self.assertEqual(again.json(), first.json(), path)
            other = dict(body)
            other["day"] = body["day"] + 1
            self.err(self.s.post(path, other, token=token, key=key), 409, "idempotency_key_reuse")
        self.assertEqual(self.s.get("/summary", token=sp.OPS).json(), want["summary"])
        advisory_replies = [first.json() for path, _, _, _, first in sent if path == "/advisories"]
        self.assertEqual(len(advisory_replies), 2)
        for body in advisory_replies:
            self.assertNotIn("amended_day", body["advisory"])
            self.assertNotIn("withdrawn_day", body["advisory"])

    # -- R44: the floor ----------------------------------------------------------------------------
    def test_s4_r44_a_scan_dated_before_the_highest_day_of_the_document_is_stale_even_within_fourteen(self):
        """Highest day 8: day 7 is `409 stale_time`, 8 and above are accepted."""
        self.imported()
        for day in (7, 5, 0):
            self.err(self.s.post("/deployments/d2/scans", {"day": day, "packages": [
                {"package": "libz", "version": "1.1.0"}]}, token=sp.SCANNER), 409, "stale_time")
        self.assertEqual(self.deployment("d2")["last_scan_day"], 3)
        self.scan("d2", [{"package": "libz", "version": "1.1.0"}], day=8)
        self.assertEqual(self.deployment("d2")["last_scan_day"], 8)

    def test_s4_r44_after_new_requests_scans_may_be_late_but_never_below_the_floor(self):
        """The 14-day bound of stage 4 applies on top of the import: highest 30 accepts day 16, not 15."""
        self.imported()
        self.raise_day(30)
        self.err(self.s.post("/deployments/d2/scans", {"day": 15, "packages": [
            {"package": "libz", "version": "1.1.0"}]}, token=sp.SCANNER), 409, "stale_time")
        self.scan("d2", [{"package": "libz", "version": "1.1.0"}], day=16)
        self.raise_day(40)
        self.scan("d2", [{"package": "libz", "version": "1.1.0"}], day=26)
        self.err(self.s.post("/deployments/d2/scans", {"day": 25, "packages": [
            {"package": "libz", "version": "1.1.0"}]}, token=sp.SCANNER), 409, "stale_time")

    def test_s4_r44_known_must_be_at_least_the_highest_day_of_the_document(self):
        """known 7 is 422 on both reads; known 8 is accepted; as_of keeps its own floor of 8."""
        self.imported()
        self.raise_day(12)
        for path in ("/exposures", "/summary"):
            for query in ("as_of=8&known=7", "as_of=8&known=0", "as_of=7&known=9", "as_of=9&known=8",
                          "as_of=0&known=9", "as_of=10&known=13", "known=9"):
                self.bad_read(path, query)
            self.read(path, as_of=8, known=8)
            self.read(path, as_of=8, known=12)
            self.read(path, as_of=9, known=9)

    def test_s4_r44_known_views_after_import_show_the_document_as_it_was(self):
        """No request made after the import is known at day 8; the one of day 9 is known from day 9 on."""
        sent, want = self.imported()
        self.scan("d1", [{"package": "api", "version": "1.0.0"}, {"package": "libz", "version": "1.2.0"}], day=9)
        self.assertEqual(self.summ(as_of=8, known=8), want["summary"])
        self.assertEqual(self.summ(as_of=8, known=9), want["summary"])
        self.assertEqual(self.summ(as_of=9, known=9)["day"], 9)
        self.assertEqual(self.summ(as_of=9, known=9), self.summ(as_of=9))
        self.assertLess(self.summ(as_of=9)["open_exposures"], want["summary"]["open_exposures"])

    # -- stage-4 documents --------------------------------------------------------------------------
    def test_s4_r41_a_stage_four_export_imports_with_amendments_acceptances_and_the_journal(self):
        """Export, reset and import: records, known views and repeated responses are as they were."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", [{"package": "libz", "version": "1.2.0"}], day=10)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=6)
        key = uuid.uuid4().hex
        amended = self.amend("A1", day=11, severity=95, key=key)
        self.scan("d2", [{"package": "libz", "version": "1.0.0"}], day=12)
        self.accept("d2", "A1", until=14, day=12)
        self.advisory("A2", "libz", [{"introduced": None, "fixed": "1.1.0"}], severity=20, day=12)
        self.withdraw("A2", day=13)
        self.flag_since("A1", day=13, since=7)
        want = {
            "exposures": {a: self.expo(as_of=a) for a in (6, 7, 9, 11, 12)},
            "known": self.expo(as_of=7, known=10),
            "known_early": self.expo(as_of=7, known=9),
            "summary": self.summ(),
            "advisories": [self.advisory_get("A1"), self.advisory_get("A2")],
            "deployments": [self.deployment("d1"), self.deployment("d2")],
        }
        doc = self.s.export().json()
        self.assertEqual(self.s.reset(sp.standard_reset_body()).status, 204)
        self.assertEqual(self.summ()["open_exposures"], 0)
        self.assertEqual(self.s.import_doc(doc).status, 204)
        for a, was in want["exposures"].items():
            self.assertEqual(self.expo(as_of=a), was, a)
        self.assertEqual(self.expo(as_of=7, known=10), want["known"])
        self.assertEqual(self.expo(as_of=7, known=9), want["known_early"])
        self.assertEqual(self.summ(), want["summary"])
        self.assertEqual([self.advisory_get("A1"), self.advisory_get("A2")], want["advisories"])
        self.assertEqual([self.deployment("d1"), self.deployment("d2")], want["deployments"])
        again = self.s.post("/advisories/A1/amendments", {"day": 11, "severity": 95}, token=sp.FEED, key=key)
        self.assertEqual((again.status, again.json()), (amended.status, amended.json()))
        self.err(self.s.post("/advisories/A1/amendments", {"day": 11, "severity": 90}, token=sp.FEED, key=key),
                 409, "idempotency_key_reuse")
        self.assertEqual(self.expo(as_of=12)[("d2", "A1")]["accepted_until"], 14)
        self.assertEqual(self.deployment("d1")["last_scan_day"], 10)
