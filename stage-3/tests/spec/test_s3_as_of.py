"""Spec-derived Stage 3 tests: reading the past with `as_of` (R23-R29)."""
from __future__ import annotations

import random

import spec_support as sp
from s3_support import S3Test, rq, reset_body

KEYS = ("deployment_id", "advisory_id", "package", "version", "opened_day", "fix_by", "exploited", "overdue")


def brief(e):
    return {k: e[k] for k in KEYS}


class AsOfSpecTest(S3Test):

    def timeline(self):
        """Builds the history used by the deterministic tests; the highest day is 10."""
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            self.rel("libz", v, day=0)
        self.rel("api", "1.0.0", day=0, requires=[rq("libz", None, None)])
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}], severity=95, day=1)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}, {"package": "api", "version": "1.0.0"}], day=1)
        self.scan("d2", [{"package": "libz", "version": "1.0.0"}], day=2)
        self.flag("A1", day=3)
        self.scan("d1", [{"package": "libz", "version": "1.1.0"}], day=4)
        self.change("d1", day=5, criticality=5, windows=[2])
        self.scan("d1", [{"package": "libz", "version": "1.2.0"}], day=7)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=9)
        self.rel("clock", "1.0.0", day=10)

    def sget(self, as_of, token=sp.OPS):
        resp = self.s.get(f"/summary?as_of={as_of}", token=token)
        self.assertEqual(resp.status, 200, f"summary as_of={as_of}: {resp.status} {resp.text()[:300]}")
        return resp.json()

    def eget(self, as_of, extra="", token=sp.OPS):
        resp = self.s.get(f"/exposures?as_of={as_of}{extra}", token=token)
        self.assertEqual(resp.status, 200, f"exposures as_of={as_of}: {resp.status} {resp.text()[:300]}")
        return resp.json()

    # -- validation ---------------------------------------------------------------
    def test_s3_r23_r24_invalid_as_of_is_422_on_all_three_reads(self):
        """Anything but an integer from 0 to the highest accepted day is `422 validation_failed`."""
        self.timeline()
        paths = ["/exposures", "/summary", "/deployments/d1"]
        bad = ["-1", "11", "abc", "1.5", "", "99999999999999999999", "1e1", "0x2", "true", "null"]
        for path in paths:
            for value in bad:
                resp = self.s.get(f"{path}?as_of={value}", token=sp.OPS)
                self.err(resp, 422, "validation_failed")
            for value in ("0", "10", "5"):
                self.assertEqual(self.s.get(f"{path}?as_of={value}", token=sp.OPS).status, 200,
                                 f"{path} as_of={value}")

    def test_s3_r23_boundaries_follow_the_highest_accepted_day(self):
        """0 and the highest accepted day are valid; the next day is not, until a request accepts it."""
        self.release("libz", "1.0.0", day=4)
        self.assertEqual(self.s.get("/summary?as_of=4", token=sp.OPS).status, 200)
        self.err(self.s.get("/summary?as_of=5", token=sp.OPS), 422, "validation_failed")
        self.release("libz", "1.1.0", day=5)
        self.assertEqual(self.s.get("/summary?as_of=5", token=sp.OPS).status, 200)
        self.err(self.s.get("/exposures?as_of=6", token=sp.OPS), 422, "validation_failed")

    def test_s3_r23_refused_requests_do_not_raise_the_highest_day(self):
        """The highest accepted day rises only with a 200 or 201: refusals leave the range of `as_of` alone."""
        self.release("libz", "1.0.0", day=3)
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.0.0", "day": 9}, token=sp.FEED),
                 409, "already_released")
        self.err(self.s.post("/releases", {"package": "x", "version": "bad", "day": 9}, token=sp.FEED),
                 422, "validation_failed")
        self.err(self.s.get("/summary?as_of=4", token=sp.OPS), 422, "validation_failed")
        self.err(self.s.get("/summary?as_of=9", token=sp.OPS), 422, "validation_failed")
        self.assertEqual(self.s.get("/summary?as_of=3", token=sp.OPS).status, 200)

    def test_s3_r23_after_reset_only_day_zero_is_valid(self):
        """After a reset the highest accepted day is 0."""
        self.assertEqual(self.s.get("/summary?as_of=0", token=sp.OPS).json(),
                         {"day": 0, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0})
        self.err(self.s.get("/summary?as_of=1", token=sp.OPS), 422, "validation_failed")

    def test_s3_r24_auth_comes_before_as_of_validation(self):
        """The token and the caller's rights are checked before the query."""
        self.err(self.s.get("/summary?as_of=bad", token="nope"), 401, "unauthenticated")
        self.err(self.s.get("/summary?as_of=bad"), 401, "unauthenticated")
        self.err(self.s.get("/summary?as_of=0", token=sp.TEAM1), 403, "forbidden")
        self.err(self.s.get("/summary?as_of=bad", token=sp.TEAM1), 403, "forbidden")
        self.err(self.s.get("/exposures?as_of=bad", token="nope"), 401, "unauthenticated")
        self.err(self.s.get("/deployments/d1?as_of=bad", token="nope"), 401, "unauthenticated")
        self.err(self.s.get("/deployments/nope?as_of=0", token=sp.OPS), 404, "not_found")
        self.err(self.s.get("/deployments/d2?as_of=0", token=sp.TEAM1), 404, "not_found")
        self.assertEqual(self.s.get("/summary?as_of=0", token=sp.OPS).status, 200)

    def test_s3_r24_limit_and_after_are_checked_with_as_of(self):
        """Bad `limit`/`after` stay 422 next to a good or bad `as_of`; unknown parameters stay refused."""
        self.timeline()
        for q in ("limit=0&as_of=3", "limit=501&as_of=3", "after=bad&as_of=3", "limit=0&as_of=99",
                  "after=bad&as_of=bad", "ecosystem=nope&as_of=3"):
            self.err(self.exposures(query=q), 422, "validation_failed")
        self.err(self.exposures(query="as_of=3&colour=red"), 422, "validation_failed")

    # -- exposures at the end of a day ---------------------------------------------------
        self.assertEqual(self.exposures(query="as_of=3&limit=1").status, 200)

    def test_s3_r25_r26_exposures_as_they_stood_each_day(self):
        """Open exposures, `version`, `via`, `exploited`, `overdue` and `fix_by` at the end of each day."""
        self.timeline()
        def e(dep, version, opened, fix_by, exploited=False, overdue=False):
            return {"deployment_id": dep, "advisory_id": "A1", "package": "libz", "version": version,
                    "opened_day": opened, "fix_by": fix_by, "exploited": exploited, "overdue": overdue}
        want = {
            0: [],
            1: [e("d1", "1.0.0", 1, 8)],
            2: [e("d1", "1.0.0", 1, 8), e("d2", "1.0.0", 2, 9)],
            3: [e("d1", "1.0.0", 1, 8, True), e("d2", "1.0.0", 2, 9, True)],
            4: [e("d1", "1.1.0", 1, 8, True), e("d2", "1.0.0", 2, 9, True)],
            6: [e("d1", "1.1.0", 1, 8, True), e("d2", "1.0.0", 2, 9, True)],
            7: [e("d2", "1.0.0", 2, 9, True)],
            8: [e("d2", "1.0.0", 2, 9, True)],
            9: [e("d1", "1.0.0", 9, 16, True), e("d2", "1.0.0", 2, 9, True)],
            10: [e("d1", "1.0.0", 9, 16, True), e("d2", "1.0.0", 2, 9, True, True)],
        }
        for day, exposures in want.items():
            body = self.eget(day)
            self.assertEqual([brief(x) for x in body["exposures"]], exposures, f"as_of={day}")
            self.assertEqual(body["has_more"], False)
        self.assertEqual([brief(x) for x in self.eget(10)["exposures"]],
                         [brief(x) for x in self.exposure_list()], "as_of at the highest day is the present")

    def test_s3_r26_overdue_and_exploited_boundaries(self):
        """`overdue` needs as_of greater than fix_by; `exploited` needs exploited_day at most as_of."""
        self.timeline()
        by = lambda d, dep: {brief(x)["deployment_id"]: x for x in self.eget(d)["exposures"]}[dep]
        self.assertEqual((by(8, "d2")["fix_by"], by(8, "d2")["overdue"]), (9, False))
        self.assertEqual(by(9, "d2")["overdue"], False)
        self.assertEqual(by(10, "d2")["overdue"], True)
        self.assertEqual(by(2, "d2")["exploited"], False)
        self.assertEqual(by(3, "d2")["exploited"], True)

    def test_s3_r26_via_as_it_was_then(self):
        """`via` is the one the exposure had at the end of that day, not today's."""
        self.timeline()
        self.assertEqual(self.eget(1)["exposures"][0]["via"], ["api"])
        self.assertEqual(self.eget(3)["exposures"][0]["via"], ["api"])
        self.assertEqual(self.eget(4)["exposures"][0]["via"], ["libz"])
        self.assertEqual(self.eget(2)["exposures"][1]["via"], ["libz"])
        self.assertEqual(self.eget(9)["exposures"][0]["via"], ["libz"])

    def test_s3_r25_nothing_later_than_as_of_is_shown(self):
        """An advisory published later, a later flag or scan never shows in an earlier day."""
        self.rel("libz", "1.0.0", day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=1)
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "2.0.0"}], severity=50, day=5)
        self.flag("A1", day=6)
        self.rel("clock", "1.0.0", day=8)
        self.assertEqual(self.eget(4)["exposures"], [])
        self.assertEqual(self.sget(4), {"day": 4, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0})
        five = self.eget(5)["exposures"]
        self.assertEqual([(x["opened_day"], x["exploited"]) for x in five], [(5, False)])
        self.assertEqual(self.sget(5)["risk"], 3 * 50)
        self.assertEqual(self.sget(6)["risk"], 3 * 50 * 10)
        self.assertEqual(self.sget(6)["exploited_open"], 1)

    def test_s3_r25_requests_of_the_same_day_are_included(self):
        """After every request whose day was at most as_of: several requests on that very day all count."""
        self.rel("libz", "1.0.0", day=2)
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "2.0.0"}], severity=10, day=2)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=2)
        self.scan("d2", [{"package": "libz", "version": "1.0.0"}], day=2)
        self.change("d1", day=2, criticality=4)
        self.assertEqual(self.sget(2), {"day": 2, "open_exposures": 2, "overdue": 0, "exploited_open": 0,
                                        "risk": 4 * 10 + 2 * 10})
        self.assertEqual(self.sget(1)["open_exposures"], 0)

    # -- the summary ---------------------------------------------------------------------
    def test_s3_r27_summary_as_of_counts_and_risk_with_weights_on_that_day(self):
        """Day, counts and risk are those of the exposures then, with criticality, exploited and overdue of that day."""
        self.timeline()
        want = {
            0: (0, 0, 0, 0), 1: (1, 0, 0, 3 * 95), 2: (2, 0, 0, 3 * 95 + 2 * 95),
            3: (2, 0, 2, 10 * (3 * 95 + 2 * 95)), 4: (2, 0, 2, 10 * (3 * 95 + 2 * 95)),
            5: (2, 0, 2, 10 * (5 * 95 + 2 * 95)), 6: (2, 0, 2, 10 * (5 * 95 + 2 * 95)),
            7: (1, 0, 1, 10 * 2 * 95), 8: (1, 0, 1, 10 * 2 * 95),
            9: (2, 0, 2, 10 * 5 * 95 + 10 * 2 * 95),
            10: (2, 1, 2, 10 * 5 * 95 + 50 * 2 * 95),
        }
        for day, (open_n, overdue, exploited_open, risk) in want.items():
            self.assertEqual(self.sget(day), {"day": day, "open_exposures": open_n, "overdue": overdue,
                                              "exploited_open": exploited_open, "risk": risk}, f"as_of={day}")
        self.assertEqual(self.summary(), self.sget(10))

    def test_s3_r27_summary_without_as_of_is_still_the_present(self):
        """`as_of` is optional: without it `day` is the highest accepted day."""
        self.timeline()
        self.assertEqual(self.summary()["day"], 10)

    def test_s3_r27_overdue_weight_factor_applies_after_fix_by(self):
        """A weight is multiplied by 5 once as_of is past fix_by, not at it."""
        self.rel("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "2.0.0"}], severity=90, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)   # fix_by 7
        self.rel("clock", "1.0.0", day=9)
        self.assertEqual(self.sget(7)["risk"], 3 * 90)
        self.assertEqual(self.sget(7)["overdue"], 0)
        self.assertEqual(self.sget(8)["risk"], 3 * 90 * 5)
        self.assertEqual(self.sget(8)["overdue"], 1)

    # -- other parameters ------------------------------------------------------------------
    def test_s3_r28_other_query_parameters_apply_with_as_of(self):
        """deployment_id, ecosystem, limit and after work as without `as_of`; teams see only their own."""
        self.timeline()
        self.assertEqual([x["deployment_id"] for x in self.eget(3, "&deployment_id=d2")["exposures"]], ["d2"])
        self.assertEqual(self.eget(3, "&deployment_id=d1")["exposures"][0]["deployment_id"], "d1")
        self.assertEqual(self.eget(7, "&deployment_id=d1")["exposures"], [])
        self.assertEqual(self.eget(3, "&ecosystem=wren")["exposures"], [])
        self.assertEqual(len(self.eget(3, "&ecosystem=plain")["exposures"]), 2)
        page = self.eget(3, "&limit=1")
        self.assertEqual((len(page["exposures"]), page["has_more"]), (1, True))
        self.assertEqual(page["exposures"][0]["deployment_id"], "d1")
        rest = self.eget(3, "&limit=1&after=d1/A1")
        self.assertEqual(([x["deployment_id"] for x in rest["exposures"]], rest["has_more"]), (["d2"], False))
        self.assertEqual([x["deployment_id"] for x in self.eget(3, token=sp.TEAM2)["exposures"]], ["d2"])
        self.assertEqual([x["deployment_id"] for x in self.eget(3, token=sp.TEAM1)["exposures"]], ["d1"])
        self.err(self.exposures(query="as_of=3&deployment_id=zzz"), 404, "not_found")
        self.err(self.exposures(token=sp.TEAM1, query="as_of=3&deployment_id=d2"), 404, "not_found")

    # -- deployments -----------------------------------------------------------------------
    def test_s3_r29_deployment_as_it_stood_at_the_end_of_that_day(self):
        """Criticality, windows, latest scan up to that day and `last_scan_day` of that day."""
        self.timeline()
        def d1(as_of, token=sp.OPS):
            resp = self.s.get(f"/deployments/d1?as_of={as_of}", token=token)
            self.assertEqual(resp.status, 200, resp.text())
            return resp.json()["deployment"]
        pk = lambda *items: [{"ecosystem": "plain", "package": p, "version": v} for p, v in items]
        want = {
            0: (3, [0, 3], [], None),
            1: (3, [0, 3], pk(("api", "1.0.0"), ("libz", "1.0.0")), 1),
            3: (3, [0, 3], pk(("api", "1.0.0"), ("libz", "1.0.0")), 1),
            4: (3, [0, 3], pk(("libz", "1.1.0")), 4),
            5: (5, [2], pk(("libz", "1.1.0")), 4),
            6: (5, [2], pk(("libz", "1.1.0")), 4),
            7: (5, [2], pk(("libz", "1.2.0")), 7),
            8: (5, [2], pk(("libz", "1.2.0")), 7),
            9: (5, [2], pk(("libz", "1.0.0")), 9),
            10: (5, [2], pk(("libz", "1.0.0")), 9),
        }
        for day, (crit, windows, packages, last) in want.items():
            dep = d1(day)
            self.assertEqual(dep["deployment_id"], "d1")
            self.assertEqual(dep["team_id"], "t1")
            self.assertEqual(dep["criticality"], crit, f"as_of={day}")
            self.assertEqual(sorted(dep["windows"]), windows, f"as_of={day}")
            self.assertEqual(dep["packages"], packages, f"as_of={day}")
            self.assertEqual(dep["last_scan_day"], last, f"as_of={day}")
        self.assertEqual(d1(10), self.deployment("d1"))
        self.assertEqual(d1(5, token=sp.TEAM1)["criticality"], 5)
        d2 = self.s.get("/deployments/d2?as_of=1", token=sp.OPS).json()["deployment"]
        self.assertEqual((d2["packages"], d2["last_scan_day"], d2["criticality"]), ([], None, 2))
        self.assertEqual(self.s.get("/deployments/d2?as_of=2", token=sp.OPS).json()["deployment"]["last_scan_day"], 2)

    def test_s3_r29_deployment_rules_unchanged_with_as_of(self):
        """A team still reads only its own deployments; the ops token reads all."""
        self.timeline()
        self.err(self.s.get("/deployments/d2?as_of=3", token=sp.TEAM1), 404, "not_found")
        self.assertEqual(self.s.get("/deployments/d2?as_of=3", token=sp.TEAM2).status, 200)
        self.err(self.s.get("/deployments/d1?as_of=11", token=sp.TEAM1), 422, "validation_failed")
        self.err(self.s.get("/deployments/d1?colour=red&as_of=2", token=sp.OPS), 422, "validation_failed")

    def test_s3_r29_scan_of_empty_list_is_reported_as_nothing_run(self):
        """A later scan of nothing shows no packages from that day, with the scan's day."""
        self.rel("libz", "1.0.0", day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=1)
        self.scan("d1", [], day=3)
        self.rel("clock", "1.0.0", day=5)
        d = lambda n: self.s.get(f"/deployments/d1?as_of={n}", token=sp.OPS).json()["deployment"]
        self.assertEqual((d(2)["packages"], d(2)["last_scan_day"]),
                         ([{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], 1))
        self.assertEqual((d(3)["packages"], d(3)["last_scan_day"]), ([], 3))

    # -- history survives restart and state transfer -----------------------------------------------
    def test_s3_r25_r29_history_survives_restart(self):
        """After a kill without shutdown, every as_of answer is the same as before."""
        if not self.s.managed:
            self.skipTest("restart needs the managed container")
        self.timeline()
        def snapshot():
            out = {}
            for day in range(0, 11):
                out[day] = (self.eget(day), self.sget(day),
                            self.s.get(f"/deployments/d1?as_of={day}", token=sp.OPS).json())
            return out
        before = snapshot()
        self.s.kill_restart()
        self.assertEqual(snapshot(), before)

    def test_s3_r25_r29_history_survives_export_and_import(self):
        """An export of this service imports back with the whole history readable."""
        self.timeline()
        before = {d: (self.eget(d), self.sget(d), self.s.get(f"/deployments/d1?as_of={d}", token=sp.OPS).json())
                  for d in range(0, 11)}
        doc = self.s.export().json()
        self.assertEqual(self.s.reset(reset_body([
            {"deployment_id": "x1", "team_id": "t1", "criticality": 1, "windows": [6]}])).status, 204)
        self.assertEqual(self.s.import_doc(doc).status, 204)
        after = {d: (self.eget(d), self.sget(d), self.s.get(f"/deployments/d1?as_of={d}", token=sp.OPS).json())
                 for d in range(0, 11)}
        self.assertEqual(after, before)
        self.err(self.s.get("/summary?as_of=11", token=sp.OPS), 422, "validation_failed")

    # -- randomized ----------------------------------------------------------------------------------
    def test_s3_r25_r26_r27_r29_randomized_history_oracle(self):
        """250 generated histories: exposures, summary and deployment at every day equal an independent replay."""
        rng = random.Random(20260903)
        versions = ["1.0.0", "1.1.0", "1.2.0", "1.3.0", "2.0.0"]
        vkey = lambda t: tuple(int(x) for x in t.split("."))
        deps = ["d1", "d2", "d3"]
        horizon = 9
        saw = {"exposure": 0, "reopen": 0, "overdue": 0, "exploited": 0, "change": 0}
        for case in range(250):
            crit0 = {d: rng.randint(1, 5) for d in deps}
            win0 = {d: sorted(rng.sample(range(7), rng.randint(1, 3))) for d in deps}
            self.assertEqual(self.s.reset(reset_body([
                {"deployment_id": d, "team_id": "t1", "criticality": crit0[d], "windows": win0[d]}
                for d in deps])).status, 204)
            for v in versions:
                self.rel("libz", v, day=0)
            advs = []
            for i in range(rng.randint(1, 3)):
                lo = rng.choice([None] + versions[:-1])
                hi = rng.choice([v for v in versions if lo is None or vkey(v) > vkey(lo)] + [None])
                advs.append({"id": f"A{i}", "lo": lo, "hi": hi, "sev": rng.choice([0, 10, 39, 40, 69, 70, 89, 90, 100]),
                             "pub": rng.randint(0, horizon - 1), "exp": None})
                if rng.random() < 0.5:
                    advs[-1]["exp"] = rng.randint(advs[-1]["pub"], horizon - 1)
            events = []   # (day, kind, payload)
            for a in advs:
                events.append((a["pub"], 1, ("adv", a)))
                if a["exp"] is not None:
                    events.append((a["exp"], 2, ("flag", a)))
            scans = {d: {} for d in deps}
            changes = {d: {} for d in deps}
            for d in deps:
                for day in range(horizon + 1):
                    if rng.random() < 0.35:
                        scans[d][day] = rng.choice(versions + [None, None])
                        events.append((day, 4, ("scan", d, scans[d][day])))
                    if rng.random() < 0.15:
                        ch = {}
                        if rng.random() < 0.7:
                            ch["criticality"] = rng.randint(1, 5)
                        if not ch or rng.random() < 0.4:
                            ch["windows"] = sorted(rng.sample(range(7), rng.randint(1, 3)))
                        changes[d][day] = ch
                        events.append((day, 3, ("change", d, ch)))
            events.sort(key=lambda e: (e[0], e[1]))
            for day, _, ev in events:
                if ev[0] == "adv":
                    a = ev[1]
                    self.advisory(a["id"], "libz", [{"introduced": a["lo"], "fixed": a["hi"]}],
                                  severity=a["sev"], day=day)
                elif ev[0] == "flag":
                    self.flag(ev[1]["id"], day=day)
                elif ev[0] == "scan":
                    self.scan(ev[1], [] if ev[2] is None else [{"package": "libz", "version": ev[2]}], day=day)
                else:
                    self.change(ev[1], day=day, **ev[2])
            self.rel("clock", "1.0.0", day=horizon)

            # oracle, from the spec sentences
            def run_at(d, e):
                v = None
                for day in sorted(scans[d]):
                    if day <= e:
                        v = scans[d][day]
                return v

            def last_scan(d, e):
                days = [x for x in scans[d] if x <= e]
                return max(days) if days else None

            def crit_at(d, e):
                c = crit0[d]
                for day in sorted(changes[d]):
                    if day <= e and "criticality" in changes[d][day]:
                        c = changes[d][day]["criticality"]
                return c

            def win_at(d, e):
                w = win0[d]
                for day in sorted(changes[d]):
                    if day <= e and "windows" in changes[d][day]:
                        w = changes[d][day]["windows"]
                return w

            def holds(d, a, e):
                v = run_at(d, e)
                if v is None or a["pub"] > e:
                    return False
                x = vkey(v)
                return (a["lo"] is None or x >= vkey(a["lo"])) and (a["hi"] is None or x < vkey(a["hi"]))

            def fix_by(opened, sev):
                return opened + (7 if sev >= 90 else 30 if sev >= 70 else 90 if sev >= 40 else 180)

            for e in range(horizon + 1):
                want = []
                total = overdue_n = expl_n = 0
                for d in deps:
                    for a in advs:
                        if not holds(d, a, e):
                            continue
                        k = e
                        while k > 0 and holds(d, a, k - 1):
                            k -= 1
                        fb = fix_by(k, a["sev"])
                        expl = a["exp"] is not None and a["exp"] <= e
                        over = e > fb
                        weight = crit_at(d, e) * a["sev"] * (10 if expl else 1) * (5 if over else 1)
                        total += weight
                        overdue_n += over
                        expl_n += expl
                        want.append({"deployment_id": d, "advisory_id": a["id"], "package": "libz",
                                     "version": run_at(d, e), "opened_day": k, "fix_by": fb,
                                     "exploited": expl, "overdue": over})
                        saw["exposure"] += 1
                        saw["reopen"] += k > a["pub"] and k > 0
                        saw["overdue"] += over
                        saw["exploited"] += expl
                want.sort(key=lambda x: (x["deployment_id"], x["advisory_id"]))
                got = self.eget(e, "&limit=500")
                self.assertEqual([brief(x) for x in got["exposures"]], want, f"case {case} as_of={e}")
                self.assertEqual(self.sget(e), {"day": e, "open_exposures": len(want), "overdue": overdue_n,
                                                "exploited_open": expl_n, "risk": total},
                                 f"case {case} as_of={e}")
                for d in deps:
                    dep = self.s.get(f"/deployments/{d}?as_of={e}", token=sp.OPS).json()["deployment"]
                    v = run_at(d, e)
                    self.assertEqual(dep["packages"],
                                     [] if v is None else [{"ecosystem": "plain", "package": "libz", "version": v}],
                                     f"case {case} {d} as_of={e}")
                    self.assertEqual(dep["last_scan_day"], last_scan(d, e), f"case {case} {d} as_of={e}")
                    self.assertEqual(dep["criticality"], crit_at(d, e), f"case {case} {d} as_of={e}")
                    self.assertEqual(sorted(dep["windows"]), sorted(win_at(d, e)), f"case {case} {d} as_of={e}")
        for key in ("exposure", "overdue", "exploited"):
            self.assertGreater(saw[key], 100, saw)
