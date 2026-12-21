"""Spec-derived Stage 4 tests: rule 4 with accepted exposures, and failed upgrades (R38-R40, R45)."""
from __future__ import annotations

import random

import spec_support as sp
from s4_support import S4Test, reset_body


def vt(text):
    return tuple(int(x) for x in text.split("."))


def libz(version):
    return [{"package": "libz", "version": version}]


class PlanAcceptedSpecTest(S4Test):

    def test_s4_r38_randomized_rule_four_ignores_exposures_accepted_on_the_plan_day(self):
        """240 generated worlds: rule 3 holds and no usable closing upgrade of an unaccepted exposure is left out."""
        rng = random.Random(20260905)
        versions = ["1.0.0", "1.1.0", "1.2.0", "1.3.0"]
        names = ["libz", "api", "wrk"]
        deps = ["d1", "d2", "d3"]
        stats = {"nonempty": 0, "accepted_ignored": 0, "rule4_forced": 0, "accepted_exposures": 0}

        def inside(version, lo, hi):
            return (lo is None or vt(version) >= vt(lo)) and (hi is None or vt(version) < vt(hi))

        for case in range(240):
            windows = {d: sorted(rng.sample(range(7), rng.randint(1, 7))) for d in deps}
            self.assertEqual(self.s.reset(reset_body([
                {"deployment_id": d, "team_id": "t1", "criticality": rng.randint(1, 5), "windows": windows[d]}
                for d in deps])).status, 204)
            for n in names:
                for v in versions:
                    self.release(n, v, day=0)
            advs = []
            for i, n in enumerate(names):
                for j in range(rng.choice([0, 1, 1, 2])):
                    lo = rng.choice([None, "1.0.0", "1.1.0"])
                    hi = rng.choice(["1.1.0", "1.2.0", "1.3.0"])
                    if lo is not None and vt(lo) >= vt(hi):
                        lo = None
                    aid = f"A{i}{j}"
                    advs.append((aid, n, lo, hi))
                    self.advisory(aid, n, [{"introduced": lo, "fixed": hi}], severity=rng.randint(0, 100), day=0)
            running = {}
            for d in deps:
                run = {n: rng.choice(versions) for n in names if rng.random() < 0.8}
                running[d] = run
                self.scan(d, [{"package": n, "version": v} for n, v in sorted(run.items())], day=0)
            day = rng.randint(0, 6)
            accepted_until = {}
            for d in deps:
                for aid, n, lo, hi in advs:
                    if n in running[d] and inside(running[d][n], lo, hi) and rng.random() < 0.5:
                        until = rng.randint(0, 6)
                        self.accept(d, aid, until=until, day=0)
                        accepted_until[(d, aid)] = max(until, accepted_until.get((d, aid), -1))
            slots = rng.choice([0, 1, 1, 2, 2, 3, 4, 6])
            ups = self.plan(day=day, slots=slots).json()["plan"]["upgrades"]

            def on_plan_day(d, aid):
                return accepted_until.get((d, aid), -1) >= day

            plan_by = {d: {} for d in deps}
            for u in ups:
                d, n = u["deployment_id"], u["package"]
                self.assertNotIn(n, plan_by[d], f"case {case}: twice")
                self.assertIn(day % 7, windows[d], f"case {case}: {d} outside its windows")
                self.assertIn(n, running[d], f"case {case}")
                self.assertGreater(vt(u["version"]), vt(running[d][n]), f"case {case}")
                self.assertIn(u["version"], versions)
                plan_by[d][n] = u["version"]
            taken = len(ups)
            self.assertLessEqual(taken, slots, f"case {case}")
            stats["nonempty"] += 1 if ups else 0
            stats["accepted_exposures"] += sum(1 for k in accepted_until if on_plan_day(*k))
            if taken < slots:
                for d in deps:
                    if day % 7 not in windows[d]:
                        continue
                    for n, current in running[d].items():
                        if n in plan_by[d]:
                            continue
                        for v in versions:
                            if vt(v) <= vt(current):
                                continue
                            closes = [aid for aid, an, lo, hi in advs
                                      if an == n and inside(current, lo, hi) and not inside(v, lo, hi)]
                            unaccepted = [aid for aid in closes if not on_plan_day(d, aid)]
                            self.assertFalse(
                                unaccepted,
                                f"case {case}: plan {plan_by} has {taken} of {slots} slots but {d} could add "
                                f"{n} {v} closing {unaccepted}; running {running[d]} advisories {advs} "
                                f"accepted {accepted_until} day {day}")
                            stats["rule4_forced"] += 1
                            if closes and not unaccepted:
                                stats["accepted_ignored"] += 1
        self.assertGreater(stats["nonempty"], 80, stats)
        self.assertGreater(stats["accepted_exposures"], 80, stats)
        self.assertGreater(stats["accepted_ignored"], 30, stats)

    def test_s4_r38_the_same_world_without_the_acceptance_forces_the_upgrade(self):
        """One slot, one exposure: rule 4 forces the upgrade; with an acceptance on the plan day it is only allowed."""
        self.setup_libz(severity=50, scan_day=4)
        plan = self.plan(day=7, slots=1).json()["plan"]
        self.assertEqual([(u["deployment_id"], u["package"]) for u in plan["upgrades"]], [("d1", "libz")])
        self.setUp()
        self.setup_libz(severity=50, scan_day=4)
        self.accept("d1", "A1", until=30, day=4)
        plan = self.plan(day=7, slots=1).json()["plan"]
        self.assertLessEqual(len(plan["upgrades"]), 1)
        self.assertTrue(all((u["deployment_id"], u["package"]) == ("d1", "libz") for u in plan["upgrades"]))

    def test_s4_r38_an_acceptance_that_ended_the_day_before_does_not_help(self):
        """until 6 and a plan on day 7: the exposure counts again and the slot must be used."""
        self.setup_libz(severity=50, scan_day=4)
        self.accept("d1", "A1", until=6, day=4)
        plan = self.plan(day=7, slots=1).json()["plan"]
        self.assertEqual([(u["deployment_id"], u["package"]) for u in plan["upgrades"]], [("d1", "libz")])


class FailedUpgradeSpecTest(S4Test):

    def two_packages(self):
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            self.release("libz", v, day=0)
            self.release("api", v, day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}], severity=50, likelihood=100, day=0)
        self.advisory("B1", "api", [{"introduced": "1.0.0", "fixed": "1.1.0"}], severity=95, likelihood=100, day=0)
        self.scan("d1", [{"package": "api", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], day=4)

    def test_s4_r39_r40_a_scan_that_reports_no_change_after_a_plan_keeps_the_exposure_as_it_was(self):
        """The plan offered libz; the team failed it and the next scan repeats 1.0.0."""
        self.setup_libz(severity=50, scan_day=4)
        plan = self.plan(day=7, slots=1).json()["plan"]
        self.assertEqual(len(plan["upgrades"]), 1)
        self.scan("d1", libz("1.0.0"), day=8)
        shown = self.deployment("d1")
        self.assertEqual(shown["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
        self.assertEqual(shown["last_scan_day"], 8)
        record = self.expo()[("d1", "A1")]
        self.assertEqual((record["opened_day"], record["fix_by"], record["overdue"]), (4, 94, False))
        self.assertEqual(self.summ(), {"day": 8, "open_exposures": 1, "overdue": 0, "exploited_open": 0,
                                       "risk": 3 * 50})
        self.assertEqual(self.expo(as_of=5)[("d1", "A1")]["opened_day"], 4)

    def test_s4_r39_r40_the_next_plan_offers_the_failed_upgrade_again(self):
        """A failed plan leaves the exposure open, so a later plan with room closes it."""
        self.setup_libz(severity=50, scan_day=4)
        first = self.plan(day=7, slots=1).json()["plan"]["upgrades"]
        self.scan("d1", libz("1.0.0"), day=8)
        second = self.plan(day=10, slots=1).json()["plan"]["upgrades"]
        self.assertEqual(len(first), 1)
        self.assertEqual([(u["deployment_id"], u["package"]) for u in second], [("d1", "libz")])
        self.assertGreater(vt(second[0]["version"]), vt("1.0.0"))
        self.scan("d1", libz(second[0]["version"]), day=11)
        self.assertEqual(self.expo(), {})
        self.assertEqual(self.expo(as_of=10)[("d1", "A1")]["opened_day"], 4)

    def test_s4_r39_r40_a_partly_carried_out_plan_closes_only_what_was_done(self):
        """Two upgrades planned, only libz done: the api exposure keeps its opened_day and fix_by."""
        self.two_packages()
        plan = self.plan(day=7, slots=2).json()["plan"]["upgrades"]
        by_pkg = {u["package"]: u["version"] for u in plan}
        self.assertEqual(sorted(by_pkg), ["api", "libz"])
        self.scan("d1", [{"package": "api", "version": "1.0.0"}, {"package": "libz", "version": by_pkg["libz"]}],
                  day=8)
        found = self.expo()
        self.assertEqual(sorted(found), [("d1", "B1")])
        self.assertEqual((found[("d1", "B1")]["opened_day"], found[("d1", "B1")]["fix_by"]), (4, 11))
        self.assertFalse(found[("d1", "B1")]["overdue"])
        self.assertEqual(self.summ(), {"day": 8, "open_exposures": 1, "overdue": 0, "exploited_open": 0,
                                       "risk": 3 * 95})
        self.assertEqual(sorted(self.expo(as_of=7)), [("d1", "A1"), ("d1", "B1")])

    def test_s4_r40_a_scan_with_a_changed_version_is_a_change_and_a_repeat_is_not(self):
        """The same packages twice: nothing moves. A new version: the running version moves."""
        self.setup_libz(severity=50, scan_day=4)
        self.scan("d1", libz("1.0.0"), day=6)
        self.scan("d1", libz("1.0.0"), day=9)
        self.assertEqual(self.expo()[("d1", "A1")]["opened_day"], 4)
        self.scan("d1", libz("1.1.0"), day=10)
        self.assertEqual(self.expo()[("d1", "A1")]["opened_day"], 4)
        self.assertEqual(self.deployment("d1")["packages"][0]["version"], "1.1.0")
        self.scan("d1", libz("1.2.0"), day=11)
        self.assertEqual(self.expo(), {})
        self.assertEqual(self.expo(as_of=10)[("d1", "A1")]["opened_day"], 4)
