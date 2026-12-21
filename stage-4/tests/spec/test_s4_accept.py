"""Spec-derived Stage 4 tests: accepted risk (R30-R38, R45)."""
from __future__ import annotations

import spec_support as sp
from s4_support import S4Test, reset_body


def libz(version):
    return [{"package": "libz", "version": version}]


def two_in_window(day_window=0):
    return reset_body([
        {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [day_window]},
        {"deployment_id": "d2", "team_id": "t2", "criticality": 2, "windows": [day_window]}])


class AcceptanceSpecTest(S4Test):

    def test_s4_r30_spec_example_acceptance(self):
        """{"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 12} answers 201 with from 12."""
        self.setup_libz(severity=50, scan_day=4)
        resp = self.accept("d1", "A1", until=40, day=12)
        self.assertEqual(resp.json(), {"acceptance": {"deployment_id": "d1", "advisory_id": "A1",
                                                      "from": 12, "until": 40}})

    def test_s4_r30_ops_and_the_owning_team_may_accept_nobody_else(self):
        """Ops and the team of d1 get 201; feed and scanner 403; no token or an unknown one 401."""
        self.setup_libz(severity=50, scan_day=4)
        self.accept("d1", "A1", until=10, day=5, token=sp.OPS)
        self.accept("d1", "A1", until=10, day=5, token=sp.TEAM1)
        body = {"deployment_id": "d1", "advisory_id": "A1", "until": 10, "day": 5}
        for token in (sp.FEED, sp.SCANNER):
            self.err(self.s.post("/acceptances", body, token=token), 403, "forbidden")
        for token in (None, "unknown-token"):
            self.err(self.s.post("/acceptances", body, token=token), 401, "unauthenticated")
        self.assertEqual(self.expo()[("d1", "A1")]["accepted_until"], 10)

    def test_s4_r31_until_is_a_day_at_least_the_day_of_the_request(self):
        """until equal to day is fine; below it, negative, or not an integer is `422 validation_failed`."""
        self.setup_libz(severity=50, scan_day=4)
        self.assertEqual(self.accept("d1", "A1", until=6, day=6).json()["acceptance"]["until"], 6)
        for until in (5, 0, -1, "9", 9.5, True, None, [9]):
            self.err(self.s.post("/acceptances", {"deployment_id": "d1", "advisory_id": "A1",
                                                  "until": until, "day": 6}, token=sp.OPS),
                     422, "validation_failed")

    def test_s4_r31_the_body_of_an_acceptance_is_validated(self):
        """Missing fields, wrong types and unknown fields are 422; nothing is accepted."""
        self.setup_libz(severity=50, scan_day=4)
        good = {"deployment_id": "d1", "advisory_id": "A1", "until": 9, "day": 6}
        bads = [{k: v for k, v in good.items() if k != drop} for drop in good]
        bads += [dict(good, day=-1), dict(good, day="6"), dict(good, deployment_id=7),
                 dict(good, advisory_id=None), dict(good, advisory_id="bad id!"), dict(good, extra=1),
                 dict(good, freeze=1), {}, dict(good, deployment_id="x" * 65)]
        for body in bads:
            self.err(self.s.post("/acceptances", body, token=sp.OPS), 422, "validation_failed")
        self.err(self.s.post("/acceptances", [good], token=sp.OPS), 422, "validation_failed")
        self.assertEqual(sorted(self.expo()), [("d1", "A1")])
        self.assertIsNone(self.expo()[("d1", "A1")]["accepted_until"])

    def test_s4_r32_unknown_deployment_and_another_teams_are_404(self):
        """Ops: unknown is 404. Team: another team's is 404 as well, even with an exposure to accept."""
        self.setup_libz(severity=50, scan_day=4)
        self.scan("d2", libz("1.0.0"), day=5)
        for token, dep in ((sp.OPS, "ghost"), (sp.TEAM1, "ghost"), (sp.TEAM1, "d2"), (sp.TEAM2, "d1")):
            self.err(self.s.post("/acceptances", {"deployment_id": dep, "advisory_id": "A1", "until": 9, "day": 6},
                                 token=token), 404, "not_found")
        self.accept("d2", "A1", until=9, day=6, token=sp.TEAM2)
        self.assertEqual(self.expo()[("d2", "A1")]["accepted_until"], 9)
        self.assertIsNone(self.expo()[("d1", "A1")]["accepted_until"])

    def test_s4_r32_the_other_teams_deployment_is_404_before_not_exposed(self):
        """A team asking for another team's deployment learns nothing: 404, never 409 not_exposed."""
        self.setup_libz(severity=50, scan_day=4)
        self.err(self.s.post("/acceptances", {"deployment_id": "d1", "advisory_id": "NOPE", "until": 9, "day": 6},
                             token=sp.TEAM2), 404, "not_found")
        self.err(self.s.post("/acceptances", {"deployment_id": "d1", "advisory_id": "NOPE", "until": 9, "day": 6},
                             token=sp.TEAM1), 409, "not_exposed")
        self.assertEqual(self.expo()[("d1", "A1")]["accepted_until"], None)

    def test_s4_r33_no_open_exposure_is_409_not_exposed(self):
        """Unknown advisory, a fixed version, no scan, and a withdrawn advisory are all `not_exposed`."""
        self.setup_libz(severity=50, scan_day=4)
        self.advisory("A2", "libz", [{"introduced": "1.2.0", "fixed": "1.3.0"}], day=4)
        self.advisory("A3", "libz", OLD_ALL, day=4)
        self.withdraw("A3", day=5)
        for dep, adv in (("d1", "NOPE"), ("d1", "A2"), ("d2", "A1"), ("d1", "A3")):
            self.err(self.s.post("/acceptances", {"deployment_id": dep, "advisory_id": adv, "until": 9, "day": 6},
                                 token=sp.OPS), 409, "not_exposed")
        self.assertIsNone(self.expo()[("d1", "A1")]["accepted_until"])

    def test_s4_r33_an_exposure_that_closed_is_not_open(self):
        """After the scan of the fixed version the acceptance is refused; the earlier one stays on record."""
        self.setup_libz(severity=50, scan_day=4)
        self.accept("d1", "A1", until=40, day=5)
        self.scan("d1", libz("1.2.0"), day=6)
        self.err(self.s.post("/acceptances", {"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 7},
                             token=sp.OPS), 409, "not_exposed")
        self.assertEqual(self.expo(), {})

    def test_s4_r33_stale_time_comes_before_not_exposed_and_the_body_before_both(self):
        """The order of §4: body, key, `stale_time`, then the state."""
        self.setup_libz(severity=50, scan_day=4)
        self.raise_day(10)
        self.err(self.s.post("/acceptances", {"deployment_id": "d1", "advisory_id": "NOPE", "until": 20, "day": 9},
                             token=sp.OPS), 409, "stale_time")
        self.err(self.s.post("/acceptances", {"deployment_id": "d1", "advisory_id": "NOPE", "until": 8, "day": 9},
                             token=sp.OPS), 422, "validation_failed")
        self.err(self.s.post("/acceptances", {"deployment_id": "d1", "advisory_id": "A1", "until": 20, "day": 9},
                             token=sp.OPS), 409, "stale_time")
        self.assertEqual(self.expo()[("d1", "A1")]["accepted_until"], None)

    def test_s4_r34_an_acceptance_needs_an_idempotency_key_and_repeats_exactly(self):
        """No key is 422; same key and body is the first answer, even for a refusal; other body: key reuse."""
        self.setup_libz(severity=50, scan_day=4)
        body = {"deployment_id": "d1", "advisory_id": "A1", "until": 30, "day": 5}
        self.err(self.s.post("/acceptances", body, token=sp.OPS, key=None), 422, "validation_failed")
        first = self.s.post("/acceptances", body, token=sp.OPS, key="K-acc")
        self.assertEqual(first.status, 201)
        self.raise_day(9)
        again = self.s.post("/acceptances", body, token=sp.OPS, key="K-acc")
        self.assertEqual((again.status, again.json()), (201, first.json()))
        self.err(self.s.post("/acceptances", dict(body, until=31), token=sp.OPS, key="K-acc"),
                 409, "idempotency_key_reuse")
        self.err(self.s.post("/freezes", {"deployment_id": "d1", "from": 10, "until": 11, "day": 10},
                             token=sp.OPS, key="K-acc"), 409, "idempotency_key_reuse")
        self.assertEqual(self.expo()[("d1", "A1")]["accepted_until"], 30)
        # a refusal is repeated as well, also after the exposure appears
        other = {"deployment_id": "d2", "advisory_id": "A1", "until": 30, "day": 10}
        refused = self.s.post("/acceptances", other, token=sp.OPS, key="K-no")
        self.err(refused, 409, "not_exposed")
        self.scan("d2", libz("1.0.0"), day=10)
        again = self.s.post("/acceptances", other, token=sp.OPS, key="K-no")
        self.assertEqual((again.status, again.json()), (refused.status, refused.json()))
        self.assertIsNone(self.expo()[("d2", "A1")]["accepted_until"])

    def test_s4_r34_a_new_key_makes_a_second_acceptance(self):
        """Two acceptances of the same pair are two acceptances: the highest until covers."""
        self.setup_libz(severity=50, scan_day=4)
        self.accept("d1", "A1", until=20, day=5)
        self.accept("d1", "A1", until=25, day=5)
        self.accept("d1", "A1", until=22, day=5)
        self.assertEqual(self.expo()[("d1", "A1")]["accepted_until"], 25)

    def test_s4_r35_r36_accepted_from_the_day_of_the_acceptance_to_until_included(self):
        """Accepted on days 12 to 40 and on no other day; every record carries `accepted_until`."""
        self.setup_libz(severity=50, scan_day=4)
        self.scan("d2", libz("1.0.0"), day=5)
        self.accept("d1", "A1", until=40, day=12)
        self.raise_day(45)
        for as_of, want in ((4, None), (11, None), (12, 40), (13, 40), (39, 40), (40, 40), (41, None), (45, None)):
            got = self.expo(as_of=as_of)
            if as_of >= 5:
                self.assertIsNone(got[("d2", "A1")]["accepted_until"], f"d2 as_of {as_of}")
            if as_of >= 4:
                self.assertIn("accepted_until", got[("d1", "A1")], f"as_of {as_of}")
                self.assertEqual(got[("d1", "A1")]["accepted_until"], want, f"as_of {as_of}")
        self.assertIsNone(self.expo()[("d1", "A1")]["accepted_until"])

    def test_s4_r36_accepted_until_is_the_highest_until_among_acceptances_covering_the_day(self):
        """Several acceptances: only those with from <= day <= until count, the largest until is shown."""
        self.setup_libz(severity=50, scan_day=4)
        self.accept("d1", "A1", until=20, day=12)
        self.accept("d1", "A1", until=40, day=14)
        self.accept("d1", "A1", until=30, day=15)
        self.raise_day(45)
        want = {11: None, 12: 20, 13: 20, 14: 40, 15: 40, 20: 40, 21: 40, 30: 40, 31: 40, 40: 40, 41: None}
        for as_of, until in want.items():
            self.assertEqual(self.expo(as_of=as_of)[("d1", "A1")]["accepted_until"], until, f"as_of {as_of}")
        self.accept("d1", "A1", until=50, day=45)
        self.assertEqual(self.expo()[("d1", "A1")]["accepted_until"], 50)
        self.assertEqual(self.expo(as_of=44)[("d1", "A1")]["accepted_until"], None)
        self.assertEqual(self.expo(as_of=40)[("d1", "A1")]["accepted_until"], 40)

    def test_s4_r36_a_longer_acceptance_given_first_keeps_covering_after_a_shorter_one(self):
        """until 50 from day 12 and until 20 from day 14: the shown value is 50 on days 14 to 20."""
        self.setup_libz(severity=50, scan_day=4)
        self.accept("d1", "A1", until=50, day=12)
        self.accept("d1", "A1", until=20, day=14)
        self.raise_day(25)
        self.assertEqual(self.expo(as_of=13)[("d1", "A1")]["accepted_until"], 50)
        self.assertEqual(self.expo(as_of=14)[("d1", "A1")]["accepted_until"], 50)
        self.assertEqual(self.expo(as_of=21)[("d1", "A1")]["accepted_until"], 50)

    def test_s4_r35_an_acceptance_belongs_to_the_pair_not_to_one_exposure(self):
        """The exposure closes on day 8 and holds again on day 10: the acceptance of day 5 covers the new one."""
        self.setup_libz(severity=50, scan_day=4)
        self.accept("d1", "A1", until=40, day=5)
        self.scan("d1", libz("1.2.0"), day=8)
        self.scan("d1", libz("1.1.0"), day=10)
        got = self.expo()[("d1", "A1")]
        self.assertEqual((got["opened_day"], got["accepted_until"]), (10, 40))
        self.assertEqual(self.expo(as_of=8), {})
        self.assertEqual(self.expo(as_of=7)[("d1", "A1")]["accepted_until"], 40)

    def test_s4_r35_other_advisories_and_deployments_are_not_accepted(self):
        """An acceptance for (d1, A1) leaves (d1, A2) and (d2, A1) as they are."""
        self.setup_libz(severity=50, scan_day=4)
        self.advisory("A2", "libz", OLD_ALL, severity=60, day=4)
        self.scan("d2", libz("1.0.0"), day=5)
        self.accept("d1", "A1", until=40, day=5)
        got = self.expo()
        self.assertEqual({k: v["accepted_until"] for k, v in got.items()},
                         {("d1", "A1"): 40, ("d1", "A2"): None, ("d2", "A1"): None, ("d2", "A2"): None})

    def test_s4_r37_an_accepted_exposure_is_not_overdue_and_weighs_nothing(self):
        """Opened day 4 with severity 95 (fix_by 11): accepted on days 12 to 14, overdue again on day 15."""
        self.setup_libz(severity=95, scan_day=4)
        self.raise_day(12)
        self.accept("d1", "A1", until=14, day=12)
        self.raise_day(15)
        wants = {11: (False, 3 * 95, 0), 12: (False, 0, 0), 14: (False, 0, 0), 15: (True, 3 * 95 * 5, 1)}
        for as_of, (overdue, risk, count) in wants.items():
            got = self.expo(as_of=as_of)[("d1", "A1")]
            self.assertEqual(got["overdue"], overdue, f"as_of {as_of}")
            self.assertEqual(got["fix_by"], 11)
            self.assertEqual(self.summ(as_of=as_of), {"day": as_of, "open_exposures": 1, "overdue": count,
                                                      "exploited_open": 0, "risk": risk}, f"as_of {as_of}")

    def test_s4_r37_the_present_reading_of_an_accepted_exposure(self):
        """Without `as_of` the day read is the highest accepted day: accepted, not overdue, risk 0."""
        self.setup_libz(severity=95, scan_day=4)
        self.raise_day(20)
        self.accept("d1", "A1", until=60, day=20)
        got = self.expo()[("d1", "A1")]
        self.assertEqual((got["overdue"], got["accepted_until"]), (False, 60))
        self.assertEqual(self.summ(), {"day": 20, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 0})

    def test_s4_r37_an_exploited_accepted_exposure_still_weighs_nothing(self):
        """Exploited stays true (and counted as exploited_open); its weight is 0 while accepted, 10 times more after."""
        self.setup_libz(severity=50, scan_day=4)
        self.flag("A1", day=6)
        self.accept("d1", "A1", until=10, day=7)
        self.raise_day(11)
        at10 = self.summ(as_of=10)
        self.assertEqual((at10["risk"], at10["open_exposures"], at10["exploited_open"], at10["overdue"]), (0, 1, 1, 0))
        self.assertTrue(self.expo(as_of=10)[("d1", "A1")]["exploited"])
        self.assertEqual(self.summ(as_of=11)["risk"], 3 * 50 * 10)
        self.assertEqual(self.summ(as_of=6)["risk"], 3 * 50 * 10)

    def test_s4_r37_only_the_accepted_exposure_loses_its_weight(self):
        """Two exposures: the sum of the summary has the weight of the one that is not accepted."""
        self.setup_libz(severity=50, scan_day=4)
        self.scan("d2", libz("1.0.0"), day=4)
        self.accept("d1", "A1", until=40, day=4)
        self.assertEqual(self.summ()["risk"], 2 * 50)
        self.assertEqual(self.summ()["open_exposures"], 2)

    # -- plans --------------------------------------------------------------------
    def prepare_plan_world(self, until=None, accept_day=0, plan_windows=(0, 3)):
        self.assertEqual(self.s.reset(reset_body([
            {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": list(plan_windows)},
            {"deployment_id": "d2", "team_id": "t2", "criticality": 2, "windows": [1, 4]}])).status, 204)
        self.setup_libz(severity=80, scan_day=0)
        if until is not None:
            self.accept("d1", "A1", until=until, day=accept_day)

    def test_s4_r38_r45_control_without_acceptance_the_plan_upgrades(self):
        """The same world without an acceptance: d1 moves libz to a release outside the range."""
        self.prepare_plan_world(until=None)
        ups = self.plan(day=0, slots=3).json()["plan"]["upgrades"]
        self.assertEqual([(u["deployment_id"], u["ecosystem"], u["package"]) for u in ups], [("d1", "plain", "libz")])
        self.assertIn(ups[0]["version"], ("1.2.0", "1.3.0"))

    def test_s4_r38_r45_an_open_exposure_accepted_on_the_plans_day_gets_no_upgrade(self):
        """Accepted on day 0 (until 5): the plan of day 0 has no upgrade, though it has slots to spare."""
        self.prepare_plan_world(until=5)
        self.assertEqual(self.plan(day=0, slots=3).json()["plan"]["upgrades"], [])

    def test_s4_r38_r45_acceptance_until_the_plans_day_included_but_not_the_day_before(self):
        """Window day 3: until 3 leaves the exposure off; until 2 does not."""
        self.prepare_plan_world(until=3, accept_day=0)
        self.assertEqual(self.plan(day=3, slots=3).json()["plan"]["upgrades"], [])
        self.prepare_plan_world(until=2, accept_day=0)
        self.assertEqual([u["deployment_id"] for u in self.plan(day=3, slots=3).json()["plan"]["upgrades"]], ["d1"])

    def test_s4_r38_r45_an_acceptance_not_yet_started_cannot_exist_and_one_made_on_the_day_counts(self):
        """Acceptance request of day 3 for until 3 and the plan of day 3: accepted on the plan's day."""
        self.prepare_plan_world(until=3, accept_day=3)
        self.assertEqual(self.plan(day=3, slots=3).json()["plan"]["upgrades"], [])

    def test_s4_r38_r45_the_slot_goes_to_the_exposure_that_is_not_accepted(self):
        """d1 libz (severity 100) is accepted, d1 app (severity 10) is not: with one slot the plan upgrades app."""
        self.assertEqual(self.s.reset(reset_body([
            {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0]}])).status, 204)
        for v in ("1.0.0", "1.2.0"):
            self.release("libz", v, day=0)
        for v in ("1.0.0", "2.0.0"):
            self.release("app", v, day=0)
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.2.0"}], severity=100, day=0)
        self.advisory("A2", "app", [{"introduced": None, "fixed": "2.0.0"}], severity=10, day=0)
        self.scan("d1", [{"package": "app", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], day=0)
        self.accept("d1", "A1", until=0, day=0)
        ups = self.plan(day=0, slots=1).json()["plan"]["upgrades"]
        self.assertEqual(ups, [{"deployment_id": "d1", "ecosystem": "plain", "package": "app", "version": "2.0.0"}])

    def test_s4_r38_r45_an_acceptance_of_one_deployment_leaves_the_other_one_on_the_list(self):
        """d2 is not accepted: its libz is upgraded (rule 4); the leftover slots may go to preventive upgrades."""
        self.assertEqual(self.s.reset(two_in_window()).status, 204)
        self.setup_libz(severity=80, scan_day=0)
        self.scan("d2", libz("1.0.0"), day=0)
        self.accept("d1", "A1", until=9, day=0)
        ups = self.plan(day=0, slots=5).json()["plan"]["upgrades"]
        by_dep = {u["deployment_id"]: u for u in ups}
        self.assertEqual(len(by_dep), len(ups))
        self.assertEqual(by_dep["d2"]["package"], "libz")
        self.assertIn(by_dep["d2"]["version"], ("1.2.0", "1.3.0"))
        self.assertLessEqual(len(ups), 5)

    def test_s4_r38_the_other_exposure_closed_by_the_same_upgrade_still_counts(self):
        """A1 is accepted, A2 (same package, not accepted) needs the same upgrade: the plan upgrades libz."""
        self.assertEqual(self.s.reset(two_in_window()).status, 204)
        self.setup_libz(severity=80, scan_day=0)
        self.advisory("A2", "libz", [{"introduced": None, "fixed": "1.2.0"}], severity=30, day=0)
        self.accept("d1", "A1", until=9, day=0)
        ups = self.plan(day=0, slots=1).json()["plan"]["upgrades"]
        self.assertEqual([(u["deployment_id"], u["package"]) for u in ups], [("d1", "libz")])
        self.assertIn(ups[0]["version"], ("1.2.0", "1.3.0"))


OLD_ALL = [{"introduced": None, "fixed": "2.0.0"}]
