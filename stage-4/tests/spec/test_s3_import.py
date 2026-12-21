"""Spec-derived Stage 3 tests: importing a stage-2 export (R30-R33)."""
from __future__ import annotations

import uuid

import spec_support as sp
from s3_support import S3Test, rq, stage2_svc


class ImportStage2SpecTest(S3Test):

    def build_stage2_world(self):
        """Runs a quarter on the stage-2 service; returns (service, [(path, body, key, token, response)])."""
        s2 = stage2_svc()
        self.assertEqual(s2.reset(sp.standard_reset_body()).status, 204)
        sent = []

        def post(path, body, token, expect):
            key = uuid.uuid4().hex
            resp = s2.post(path, body, token=token, key=key)
            self.assertEqual(resp.status, expect, f"stage-2 {path}: {resp.status} {resp.text()[:300]}")
            sent.append((path, body, key, token, resp))
            return resp

        post("/releases", {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 1}, sp.FEED, 201)
        post("/releases", {"ecosystem": "wren", "package": "libz", "version": "1.1.0", "day": 1}, sp.FEED, 201)
        post("/releases", {"ecosystem": "heron", "package": "app", "version": "2.0", "day": 1}, sp.FEED, 201)
        post("/releases", {"package": "tool", "version": "1.0.0", "day": 1}, sp.FEED, 201)
        post("/advisories", {"advisory_id": "A1", "ecosystem": "wren", "package": "libz",
                             "ranges": [{"introduced": "1.0.0", "fixed": "1.1.0"}],
                             "severity": 75, "likelihood": 100, "day": 2}, sp.FEED, 201)
        post("/advisories", {"advisory_id": "A2", "ecosystem": "heron", "package": "app",
                             "ranges": [{"introduced": None, "fixed": "3.0"}],
                             "severity": 20, "likelihood": 0, "day": 2}, sp.FEED, 201)
        post("/advisories", {"advisory_id": "A3", "package": "tool",
                             "ranges": [{"introduced": None, "fixed": "2.0.0"}],
                             "severity": 45, "likelihood": 5, "day": 2}, sp.FEED, 201)
        post("/deployments/d1/scans", {"day": 3, "packages": [
            {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
            {"ecosystem": "heron", "package": "app", "version": "2.0"},
            {"package": "tool", "version": "1.0.0"}]}, sp.SCANNER, 200)
        post("/deployments/d2/scans", {"day": 3, "packages": [
            {"ecosystem": "wren", "package": "libz", "version": "1.0.0"}]}, sp.SCANNER, 200)
        post("/releases", {"ecosystem": "wren", "package": "libz", "version": "1.0.1", "day": 4}, sp.FEED, 201)
        post("/yanks", {"ecosystem": "wren", "package": "libz", "version": "1.0.1", "day": 4}, sp.FEED, 200)
        post("/freezes", {"deployment_id": "d1", "from": 14, "until": 14, "day": 4}, sp.OPS, 201)
        post("/advisories/A1/exploited", {"day": 5}, sp.FEED, 200)
        post("/plans", {"day": 6, "slots": 3}, sp.OPS, 201)
        post("/deployments/d2/changes", {"day": 6, "criticality": 4}, sp.OPS, 200)
        # a refusal is a completed response too
        post("/releases", {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 6}, sp.FEED, 409)
        return s2, sent

    def test_s3_r30_r31_r32_stage2_export_imports_and_responses_repeat_exactly(self):
        """Every package keeps its ecosystem, the state is as exported and completed responses repeat exactly."""
        s2, sent = self.build_stage2_world()
        doc = s2.export().json()
        want_summary = s2.get("/summary", token=sp.OPS).json()
        want_exposures = s2.get("/exposures?limit=500", token=sp.OPS).json()
        want_deps = {d: s2.get(f"/deployments/{d}", token=sp.OPS).json() for d in ("d1", "d2")}
        want_advisory = s2.get("/advisories/A1", token=sp.OPS).json()
        imp = self.s.import_doc(doc)
        self.assertEqual(imp.status, 204, f"{imp.status} {imp.text()[:400]}")
        # R31: state as exported
        self.assertEqual(self.summary(), want_summary)
        for d in ("d1", "d2"):
            self.assertEqual(self.s.get(f"/deployments/{d}", token=sp.OPS).json(), want_deps[d])
        new_keys = ("amended_day", "withdrawn_day")
        got_advisory = self.s.get("/advisories/A1", token=sp.OPS).json()["advisory"]
        self.assertEqual({k: v for k, v in got_advisory.items() if k not in new_keys},
                         {k: v for k, v in want_advisory["advisory"].items() if k not in new_keys})
        self.assertEqual((got_advisory["amended_day"], got_advisory["withdrawn_day"]), (None, None))
        got = self.s.get("/exposures?limit=500", token=sp.OPS).json()
        self.assertEqual(got["has_more"], want_exposures["has_more"])
        self.assertEqual(len(got["exposures"]), len(want_exposures["exposures"]))
        self.assertGreaterEqual(len(got["exposures"]), 3)
        for g, w in zip(got["exposures"], want_exposures["exposures"]):
            self.assertIn("via", g)
            self.assertEqual({k: v for k, v in g.items() if k not in ("via", "accepted_until")}, w)
            self.assertIsNone(g["accepted_until"])
            # releases of the document require nothing: every package is top-level, via is itself
            self.assertEqual(g["via"], [g["package"]])
        ecosystems = {(e["ecosystem"], e["package"]) for e in got["exposures"]}
        self.assertEqual(ecosystems, {("wren", "libz"), ("heron", "app"), ("plain", "tool")})
        # R32: every completed response repeats exactly, status and body, and changes nothing
        for path, body, key, token, first in sent:
            again = self.s.post(path, body, token=token, key=key)
            self.assertEqual(again.status, first.status, f"{path}")
            self.assertEqual(again.json(), first.json(), f"{path}")
            other = dict(body)
            other["day"] = body["day"] + 1
            self.err(self.s.post(path, other, token=token, key=key), 409, "idempotency_key_reuse")
        self.assertEqual(self.summary(), want_summary)

    def test_s3_r31_quarter_continues_after_a_stage2_import(self):
        """Plans, stale days, yanks and freezes of the document are still in force; new features work."""
        s2, _ = self.build_stage2_world()
        self.assertEqual(self.s.import_doc(s2.export().json()).status, 204)
        self.err(self.s.post("/plans", {"day": 6, "slots": 1}, token=sp.OPS), 409, "already_planned")
        self.err(self.s.post("/releases", {"package": "late", "version": "1.0.0", "day": 5}, token=sp.FEED),
                 409, "stale_time")
        # day 7: only wren libz 1.1.0 can close A1 (1.0.1 is yanked); d1 is the only deployment in window
        plan = self.plan(day=7, slots=3).json()["plan"]
        self.assertEqual([(u["deployment_id"], u["ecosystem"], u["package"], u["version"])
                          for u in plan["upgrades"]], [("d1", "wren", "libz", "1.1.0")])
        # the freeze of d1 on day 14 is kept
        self.assertEqual(self.plan(day=14, slots=3).json()["plan"]["upgrades"], [])
        # new releases may carry requirements; the old ones show none
        self.rel("newlib", "1.0.0", day=15, ecosystem="wren", requires=[rq("libz", "1.0.0", None)])
        again = self.s.post("/releases", {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 15},
                            token=sp.FEED)
        self.err(again, 409, "already_released")
        self.scan("d1", [{"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
                         {"ecosystem": "wren", "package": "newlib", "version": "1.0.0"}], day=16)
        self.assertEqual(self.via_of("d1")[("wren", "libz")], ["newlib"])

    def test_s3_r33_as_of_must_reach_the_highest_day_of_the_document(self):
        """After a stage-2 import, as_of below the document's highest day is 422; at it and above (up to now) it works."""
        s2, _ = self.build_stage2_world()
        self.assertEqual(self.s.import_doc(s2.export().json()).status, 204)
        present = (self.summary(), self.exposure_list())
        for path in ("/summary", "/exposures", "/deployments/d1"):
            for day in (0, 3, 5):
                self.err(self.s.get(f"{path}?as_of={day}", token=sp.OPS), 422, "validation_failed")
            self.assertEqual(self.s.get(f"{path}?as_of=6", token=sp.OPS).status, 200, path)
            self.err(self.s.get(f"{path}?as_of=7", token=sp.OPS), 422, "validation_failed")
        self.assertEqual((self.sget(6), self.eget(6)["exposures"]), present)
        # after later requests the days up to the new highest day are readable, still not below the floor
        self.scan("d2", [], day=9)
        self.assertEqual(self.sget(7)["day"], 7)
        self.assertEqual(self.sget(7)["open_exposures"], present[0]["open_exposures"])
        self.assertEqual(self.sget(9)["open_exposures"], present[0]["open_exposures"] - 1)
        self.err(self.s.get("/summary?as_of=5", token=sp.OPS), 422, "validation_failed")
        self.err(self.s.get("/summary?as_of=10", token=sp.OPS), 422, "validation_failed")

    def test_s3_r33_floor_of_an_empty_stage2_export_is_zero(self):
        """A document that only holds the reset (highest day 0) allows as_of 0."""
        s2 = stage2_svc()
        self.assertEqual(s2.reset(sp.standard_reset_body()).status, 204)
        self.assertEqual(self.s.import_doc(s2.export().json()).status, 204)
        self.assertEqual(self.sget(0), {"day": 0, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0})
        self.err(self.s.get("/summary?as_of=1", token=sp.OPS), 422, "validation_failed")

    def test_s3_r30_a_document_the_service_did_not_produce_is_still_refused(self):
        """Import keeps refusing foreign documents with 422 and changes nothing."""
        self.rel("libz", "1.0.0", day=0)
        for bad in ({"format": "nope"}, {}, [], "text"):
            self.err(self.s.import_doc(bad), 422, "validation_failed")
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.0.0", "day": 0}, token=sp.FEED),
                 409, "already_released")
        self.assertEqual(self.s.get("/summary", token=sp.OPS).json()["day"], 0)

    def sget(self, as_of):
        resp = self.s.get(f"/summary?as_of={as_of}", token=sp.OPS)
        self.assertEqual(resp.status, 200, resp.text()[:300])
        return resp.json()

    def eget(self, as_of):
        resp = self.s.get(f"/exposures?as_of={as_of}&limit=500", token=sp.OPS)
        self.assertEqual(resp.status, 200, resp.text()[:300])
        return resp.json()
