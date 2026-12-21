"""Spec-derived Stage 2 tests: Stage-1 state upgrade via /_test/import (R65-R67)."""
from __future__ import annotations

import spec_support as sp


class UpgradesSpecTest(sp.SpecTest):

    def test_s2_r65_r66_import_stage1_export_and_continue_quarter(self):
        """POST /_test/import accepts a stage-1 export; every package becomes plain and the quarter continues."""
        s1 = sp.stage1_svc()
        self.assertEqual(s1.reset(sp.standard_reset_body()).status, 204)
        self.assertEqual(
            s1.post("/releases", {"package": "libz", "version": "1.0.0", "day": 1}, token=sp.FEED).status, 201
        )
        self.assertEqual(
            s1.post("/releases", {"package": "libz", "version": "1.2.0", "day": 1}, token=sp.FEED).status, 201
        )
        self.assertEqual(
            s1.post("/advisories", {
                "advisory_id": "A1", "package": "libz",
                "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                "severity": 75, "likelihood": 120, "day": 2,
            }, token=sp.FEED).status, 201
        )
        self.assertEqual(
            s1.post("/deployments/d1/scans", {
                "day": 3, "packages": [{"package": "libz", "version": "1.0.0"}],
            }, token=sp.SCANNER).status, 200
        )
        self.assertEqual(
            s1.post("/plans", {"day": 3, "slots": 1}, token=sp.OPS).status, 201
        )
        exp_resp = s1.export()
        self.assertEqual(exp_resp.status, 200)
        doc = exp_resp.json()

        # Import stage-1 document into stage-2 service
        imp = self.s.import_doc(doc)
        self.assertEqual(imp.status, 204, f"import stage-1 doc failed: {imp.status} {imp.text()[:400]}")

        # Verify state is preserved and every package is in ecosystem "plain"
        summ = self.summary()
        self.assertEqual(summ, {
            "day": 3, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 225,
        })
        dep = self.deployment("d1")
        self.assertEqual(dep["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
        self.assertEqual(dep["last_scan_day"], 3)

        adv = self.advisory_get("A1")
        self.assertEqual(adv["ecosystem"], "plain")

        exps = self.exposure_list(query="ecosystem=plain")
        self.assertEqual(len(exps), 1)
        self.assert_shape(exps[0], {
            "deployment_id": "d1", "advisory_id": "A1",
            "ecosystem": "plain", "package": "libz", "version": "1.0.0",
            "opened_day": 3, "fix_by": 33,
        })

        # Existing day-3 plan is remembered (409 already_planned) and stale day 2 is refused
        self.err(self.s.post("/plans", {"day": 3, "slots": 1}, token=sp.OPS), 409, "already_planned")
        self.err(self.s.post("/releases", {"package": "libx", "version": "1.0.0", "day": 2}, token=sp.FEED),
                 409, "stale_time")

        # Quarter continues cleanly in stage 2: add wren package, plan on day 7 (d1 window 0), yank & freeze
        self.release("libw", "1.0.0", day=4, ecosystem="wren")
        self.yank("libw", "1.0.0", day=5, ecosystem="wren")
        self.freeze("d2", from_day=7, until_day=8, day=6, token=sp.OPS)
        plan7 = self.plan(day=7, slots=2).json()["plan"]
        self.assertEqual(
            [(u["deployment_id"], u["ecosystem"], u["package"], u["version"]) for u in plan7["upgrades"]],
            [("d1", "plain", "libz", "1.2.0")],
        )

        # Corrupted document is rejected with 422 and changes nothing
        bad_doc = dict(doc)
        bad_doc["format"] = "not-a-real-format"
        self.err(self.s.import_doc(bad_doc), 422, "validation_failed")
        self.assertEqual(self.summary()["day"], 7)

    def test_s2_r67_import_stage1_preserves_idempotent_responses_verbatim(self):
        """A response completed before a stage-1 export is repeated exactly as it was after import."""
        s1 = sp.stage1_svc()
        self.assertEqual(s1.reset(sp.standard_reset_body()).status, 204)

        k_rel = sp.new_key()
        rel_body = {"package": "libz", "version": "1.0.0", "day": 1}
        r_rel = s1.post("/releases", rel_body, token=sp.FEED, key=k_rel)
        self.assertEqual(r_rel.status, 201)
        r_rel_json = r_rel.json()

        k_dup = sp.new_key()
        r_dup = s1.post("/releases", rel_body, token=sp.FEED, key=k_dup)
        self.assertEqual(r_dup.status, 409)
        r_dup_json = r_dup.json()

        k_adv = sp.new_key()
        adv_body = {
            "advisory_id": "A1", "package": "libz",
            "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
            "severity": 80, "likelihood": 100, "day": 2,
        }
        r_adv = s1.post("/advisories", adv_body, token=sp.FEED, key=k_adv)
        self.assertEqual(r_adv.status, 201)
        r_adv_json = r_adv.json()

        doc = s1.export().json()
        self.assertEqual(self.s.import_doc(doc).status, 204)

        # Advance day in stage-2, then replay all three stage-1 requests with their original keys
        self.raise_day(10)

        rep_rel = self.s.post("/releases", rel_body, token=sp.FEED, key=k_rel)
        self.assertEqual(rep_rel.status, 201)
        self.assertEqual(rep_rel.json(), r_rel_json)

        rep_dup = self.s.post("/releases", rel_body, token=sp.FEED, key=k_dup)
        self.assertEqual(rep_dup.status, 409)
        self.assertEqual(rep_dup.json(), r_dup_json)

        rep_adv = self.s.post("/advisories", adv_body, token=sp.FEED, key=k_adv)
        self.assertEqual(rep_adv.status, 201)
        self.assertEqual(rep_adv.json(), r_adv_json)

        # Reusing a pre-export key with a different body is still 409 idempotency_key_reuse
        self.err(
            self.s.post("/releases", {"package": "libz", "version": "9.9.9", "day": 10},
                        token=sp.FEED, key=k_rel),
            409, "idempotency_key_reuse",
        )
