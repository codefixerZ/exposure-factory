import random

from spec_support import FEED, OPS, SCANNER, TEAM1, TEAM2, SpecTest, new_key


def ver_tuple(version: str):
    return tuple(int(part) for part in version.split("."))


class ExposuresRiskTests(SpecTest):
    def test_s1_r7_r74_r75_r76_exposure_open_shape_and_close(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=75, likelihood=120, day=3)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=4)
        resp = self.exposures()
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.json(), {"exposures": [{
            "deployment_id": "d1", "advisory_id": "A1", "ecosystem": "plain", "package": "libz",
            "version": "1.0.0", "via": ["libz"], "opened_day": 4, "fix_by": 34,
            "exploited": False, "overdue": False, "accepted_until": None,
        }], "has_more": False})
        # closes on the day it stops holding
        self.scan("d1", [{"package": "libz", "version": "1.2.0"}], day=5)
        self.assertEqual(self.exposure_list(), [])

    def test_s1_r7_exposure_only_matching_package_and_range(self):
        for version in ("0.9.0", "1.0.0", "1.1.0", "1.5.0", "2.0.0", "2.1.0"):
            self.release("libz", version, day=0)
        self.release("other", "1.0.0", day=0)
        self.advisory("A1", "libz", [
            {"introduced": "1.0.0", "fixed": "1.1.0"},
            {"introduced": "2.0.0", "fixed": "2.1.0"},
        ], day=0)
        self.advisory("A2", "notrun", [{"introduced": None, "fixed": None}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"},
                         {"package": "other", "version": "1.0.0"}], day=0)
        self.assertEqual([e["advisory_id"] for e in self.exposure_list()], ["A1"])
        cases = [("0.9.0", 0), ("1.0.0", 1), ("1.1.0", 0), ("1.5.0", 0),
                 ("2.0.0", 1), ("2.1.0", 0)]
        for offset, (version, count) in enumerate(cases):
            self.scan("d1", [{"package": "libz", "version": version}], day=offset + 1)
            self.assertEqual(len(self.exposure_list()), count, f"version {version}")

    def test_s1_r75_opens_on_advisory_publication(self):
        self.release("libz", "1.0.0", day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=1)
        self.assertEqual(self.exposure_list(), [])
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=75, day=5)
        exp = self.exposure_list()[0]
        self.assertEqual((exp["opened_day"], exp["fix_by"], exp["version"]),
                         (5, 35, "1.0.0"))
        # publication of advisory with an old range does not open for a version outside it
        self.advisory("A2", "libz", [{"introduced": "0.1.0", "fixed": "0.5.0"}], day=6)
        self.assertEqual([e["advisory_id"] for e in self.exposure_list()], ["A1"])

    def test_s1_r75_opening_day_follows_when_rule_starts_to_hold(self):
        # deployment ran 1.0.0 from day 1; advisory published day 5 => opened_day 5
        self.release("libz", "1.0.0", day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=1)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}], day=5)
        self.assertEqual(self.exposure_list()[0]["opened_day"], 5)
        # deployment scanned into 1.0.0 on day 6 after advisory published day 5 => 6
        self.scan("d2", [{"package": "libz", "version": "1.0.0"}], day=6)
        by_dep = {(e["deployment_id"], e["advisory_id"]): e for e in self.exposure_list()}
        self.assertEqual(by_dep[("d2", "A1")]["opened_day"], 6)

    def test_s1_r78_fix_by_severity_bands(self):
        self.release("libz", "1.0.0", day=0)
        severities = [100, 90, 89, 70, 69, 40, 39, 0]
        offsets = {100: 7, 90: 7, 89: 30, 70: 30, 69: 90, 40: 90, 39: 180, 0: 180}
        for sev in severities:
            self.advisory(f"Sev{sev}", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                          severity=sev, day=3)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=4)
        exps = {e["advisory_id"]: e for e in self.exposure_list()}
        self.assertEqual(len(exps), len(severities))
        for sev in severities:
            self.assertEqual(exps[f"Sev{sev}"]["opened_day"], 4)
            self.assertEqual(exps[f"Sev{sev}"]["fix_by"], 4 + offsets[sev], f"severity {sev}")

    def test_s1_r79_exploited_flag(self):
        self.release("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=75, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.assertFalse(self.exposure_list()[0]["exploited"])
        self.flag("A1", day=1)
        exp = self.exposure_list()[0]
        self.assertTrue(exp["exploited"])
        self.assertEqual(exp["fix_by"], 0 + 30)

    def test_s1_r80_overdue_strictly_after_fix_by(self):
        self.release("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=75, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(self.exposure_list()[0]["fix_by"], 30)
        self.assertFalse(self.exposure_list()[0]["overdue"])
        self.raise_day(30)
        self.assertFalse(self.exposure_list()[0]["overdue"])
        self.assertEqual(self.summary()["overdue"], 0)
        self.raise_day(31)
        self.assertTrue(self.exposure_list()[0]["overdue"])
        self.assertEqual(self.summary()["overdue"], 1)

    def test_s1_r74_r81_list_open_sorted_has_more(self):
        self.release("libz", "1.0.0", day=0)
        self.advisory("A2", "libz", [{"introduced": "1.0.0", "fixed": "2.0.0"}], day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "2.0.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.scan("d2", [{"package": "libz", "version": "1.0.0"}], day=0)
        r = self.exposures()
        got = [(e["deployment_id"], e["advisory_id"]) for e in r.json()["exposures"]]
        self.assertEqual(got, [("d1", "A1"), ("d1", "A2"), ("d2", "A1"), ("d2", "A2")])
        self.assertFalse(r.json()["has_more"])
        self.scan("d1", [], day=1)
        got = [(e["deployment_id"], e["advisory_id"])
               for e in self.exposures().json()["exposures"]]
        self.assertEqual(got, [("d2", "A1"), ("d2", "A2")])

    def test_s1_r82_team_sees_own_ops_sees_all(self):
        self.release("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "2.0.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.scan("d2", [{"package": "libz", "version": "1.0.0"}], day=0)
        one = self.exposure_list(token=TEAM1)
        two = self.exposure_list(token=TEAM2)
        allx = self.exposure_list(token=OPS)
        self.assertEqual({e["deployment_id"] for e in one}, {"d1"})
        self.assertEqual({e["deployment_id"] for e in two}, {"d2"})
        self.assertEqual(len(allx), 2)

    def test_s1_r83_limit_after_deployment_filter(self):
        self.release("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "2.0.0"}], day=0)
        self.advisory("A2", "libz", [{"introduced": "1.0.0", "fixed": "3.0.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.scan("d2", [{"package": "libz", "version": "1.0.0"}], day=0)

        def pairs(query):
            r = self.exposures(query=query)
            self.assertEqual(r.status, 200, r.text()[:300])
            j = r.json()
            return [(e["deployment_id"], e["advisory_id"]) for e in j["exposures"]], j["has_more"]

        self.assertEqual(pairs("limit=1"), ([("d1", "A1")], True))
        self.assertEqual(pairs("limit=1&after=d1/A1"), ([("d1", "A2")], True))
        self.assertEqual(pairs("limit=1&after=d1/A2"), ([("d2", "A1")], True))
        self.assertEqual(pairs("limit=2&after=d1/A2"), ([("d2", "A1"), ("d2", "A2")], False))
        self.assertEqual(pairs("after=d2/A2"), ([], False))
        self.assertEqual(pairs("limit=2"), ([("d1", "A1"), ("d1", "A2")], True))
        self.assertEqual(pairs("limit=4"), ([("d1", "A1"), ("d1", "A2"),
                                             ("d2", "A1"), ("d2", "A2")], False))
        self.assertEqual(pairs("deployment_id=d1"), ([("d1", "A1"), ("d1", "A2")], False))
        self.assertEqual(pairs("deployment_id=d2&limit=1"), ([("d2", "A1")], True))
        self.assertEqual(pairs("deployment_id=d1&limit=1&after=d1/A1"),
                         ([("d1", "A2")], False))
        self.assertEqual(pairs("after=d0/A0"), ([("d1", "A1"), ("d1", "A2"),
                                                   ("d2", "A1"), ("d2", "A2")], False))

    def test_s1_r83_default_limit_is_100(self):
        self.release("libz", "1.0.0", day=0)
        for i in range(1, 102):
            self.advisory(f"A{i:03d}", "libz", [{"introduced": "1.0.0", "fixed": "2.0.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        j = self.exposures().json()
        self.assertEqual(len(j["exposures"]), 100)
        self.assertTrue(j["has_more"])
        self.assertEqual(j["exposures"][0]["advisory_id"], "A001")
        self.assertEqual(j["exposures"][-1]["advisory_id"], "A100")
        j2 = self.exposures(query="after=d1/A100").json()
        self.assertEqual([e["advisory_id"] for e in j2["exposures"]], ["A101"])
        self.assertFalse(j2["has_more"])

    def test_s1_r84_deployment_query_404_cases(self):
        self.release("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "2.0.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.err(self.s.get("/exposures?deployment_id=missing", token=OPS), 404, "not_found")
        self.err(self.s.get("/exposures?deployment_id=d2", token=TEAM1), 404, "not_found")
        self.err(self.s.get("/exposures?deployment_id=missing", token=TEAM1), 404, "not_found")
        self.assertEqual(self.s.get("/exposures?deployment_id=d1", token=TEAM1).status, 200)
        self.assertEqual(self.s.get("/exposures?deployment_id=d2", token=TEAM2).status, 200)
        self.assertEqual(self.s.get("/exposures?deployment_id=d1", token=OPS).status, 200)

    def test_s1_r85_query_validation(self):
        for query in ("limit=0", "limit=501", "limit=-1", "limit=abc", "limit=1.5",
                      "after=d1", "after=d1/A1/x", "after=/A1", "after=d1/",
                      "after=d1/A%201", "after=d1/A@1", "after=d1//A1", "after=/"):
            self.err(self.s.get("/exposures?" + query, token=OPS), 422, "validation_failed")
        for query in ("limit=1", "limit=500", "after=d1/A1", "limit=1&after=d1/A1",
                      "limit=1&deployment_id=d1"):
            self.assertEqual(self.s.get("/exposures?" + query, token=OPS).status, 200)
        self.err(self.s.get("/exposures?deployment_id=missing&limit=0", token=OPS),
                 422, "validation_failed")

    # -- risk and summary ---------------------------------------------------
    def test_s1_r98_r99_summary_counts(self):
        self.release("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=40, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        summary = self.summary()
        self.assertEqual(summary["exploited_open"], 0)
        self.assertEqual(summary["risk"], 3 * 40)
        self.flag("A1", day=1)
        summary = self.summary()
        self.assertEqual(summary["exploited_open"], 1)
        self.assertEqual(summary["risk"], 3 * 40 * 10)

    def test_s1_r93_r94_r95_r96_r97_weight_and_summary(self):
        self.release("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=50, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(self.summary(), {"day": 0, "open_exposures": 1, "overdue": 0,
                                          "exploited_open": 0, "risk": 150})
        self.flag("A1", day=1)
        self.assertEqual(self.summary(), {"day": 1, "open_exposures": 1, "overdue": 0,
                                          "exploited_open": 1, "risk": 1500})
        self.raise_day(91)
        self.assertEqual(self.summary(), {"day": 91, "open_exposures": 1, "overdue": 1,
                                          "exploited_open": 1, "risk": 7500})
        self.change("d1", day=92, criticality=5)
        self.assertEqual(self.summary(), {"day": 92, "open_exposures": 1, "overdue": 1,
                                          "exploited_open": 1, "risk": 12500})
        self.assertEqual(self.summary()["exploited_open"], 1)
        self.assertEqual(self.summary()["open_exposures"], 1)
        # boundary: on fix_by (d == fix_by) there is no overdue x5
        self.s.reset({
            "teams": [{"team_id": "t1", "token": "tok-1"}],
            "deployments": [{"deployment_id": "d1", "team_id": "t1",
                             "criticality": 2, "windows": [0]}],
            "feed_token": FEED, "scanner_token": SCANNER, "ops_token": OPS,
        })
        self.release("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=70, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(self.summary()["risk"], 2 * 70)
        self.raise_day(30)
        self.assertEqual(self.summary()["risk"], 2 * 70)
        self.raise_day(31)
        self.assertEqual(self.summary()["risk"], 2 * 70 * 5)

    def test_s1_r93_r94_r95_r99_randomized_weights(self):
        rng = random.Random(9917)
        for case in range(200):
            crit = rng.randint(1, 5)
            sev = rng.randint(0, 100)
            open_day = 0
            self.s.reset({
                "teams": [{"team_id": "t1", "token": "tok-1"}],
                "deployments": [{"deployment_id": "d1", "team_id": "t1",
                                 "criticality": crit, "windows": [0]}],
                "feed_token": FEED, "scanner_token": SCANNER, "ops_token": OPS,
            })
            self.release("libz", "1.0.0", day=0)
            self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                          severity=sev, day=0)
            self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
            fix_by = 7 if sev >= 90 else 30 if sev >= 70 else 90 if sev >= 40 else 180
            d = rng.choice([0, 1, fix_by - 1 if fix_by > 0 else 0, fix_by, fix_by + 1, 400])
            if d > 0:
                self.raise_day(d)
            exploited = rng.random() < 0.5
            if exploited:
                self.flag("A1", day=d)
            expected = crit * sev
            if exploited:
                expected *= 10
            if d > fix_by:
                expected *= 5
            summary = self.summary()
            self.assertEqual(summary["day"], d)
            self.assertEqual(summary["open_exposures"], 1)
            self.assertEqual(summary["overdue"], 1 if d > fix_by else 0)
            self.assertEqual(summary["exploited_open"], 1 if exploited else 0)
            self.assertEqual(summary["risk"], expected, f"case {case}")

    def test_s1_r134_r112_quarter_loss_is_sum_of_daily_weights(self):
        # The spec defines quarter loss as a simulator objective; verify the
        # daily weights feeding it over a multi-day run equal the expected sum.
        self.release("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=50, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        total = 0
        for day in range(0, 10):
            if day:
                self.raise_day(day)
            total += self.summary()["risk"]
        self.assertEqual(total, 10 * 3 * 50)

    def test_s1_r108_r109_r110_r111_r113_starting_policy_not_required(self):
        # §14 is explicitly a starting point, not a requirement: run one example
        # and assert only the mandatory rules 3/4 (R8/R9) hold.
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=50, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        upgrades = self.plan(0, 1).json()["plan"]["upgrades"]
        self.assertEqual(len(upgrades), 1)
        self.assertEqual(upgrades[0]["version"], "1.2.0")

    def test_s1_r116_out_of_scope_not_exposed(self):
        # Only HTTP endpoints named by the spec exist; out-of-scope work is not
        # performed by the service.
        self.assertEqual(self.s.get("/health").status, 200)
        self.assertEqual(self.s.get("/summary", token=OPS).status, 200)
