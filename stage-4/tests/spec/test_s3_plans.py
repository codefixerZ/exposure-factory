"""Spec-derived Stage 3 tests: plans with requirements (R13-R22, R34, R35, R39-R42)."""
from __future__ import annotations

import itertools
import random

import spec_support as sp
from s3_support import S3Test, rq, reset_body

P = "plain"


def plan_set(resp_or_plan):
    plan = resp_or_plan.json()["plan"] if hasattr(resp_or_plan, "json") else resp_or_plan
    return {(u["deployment_id"], u["package"], u["version"]) for u in plan["upgrades"]}


class PlanRequirementsSpecTest(S3Test):

    # -- the example of the spec -----------------------------------------
    def example(self, with_libz_1_1=True, with_worker2=True, with_api2=True):
        self.rel("libz", "1.0.0")
        if with_libz_1_1:
            self.rel("libz", "1.1.0")
        self.rel("libz", "2.0.0")
        self.rel("api", "1.0.0", requires=[rq("libz", None, "1.1.0")])
        self.rel("worker", "1.0.0", requires=[rq("libz", None, "1.1.0")])
        if with_api2:
            self.rel("api", "2.0.0", requires=[rq("libz", "1.1.0", None)])
        if with_worker2:
            self.rel("worker", "2.0.0", requires=[rq("libz", "1.1.0", "2.0.0")])
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}], severity=60, day=0)
        self.scan("d1", [{"package": "api", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"},
                         {"package": "worker", "version": "1.0.0"}], day=0)

    def test_s3_r16_r17_r18_r19_r20_example_three_slots_close_the_exposure(self):
        """api 2.0.0, worker 2.0.0 and libz 1.1.0 together: rule 4 forbids a smaller plan when three slots exist."""
        want = {("d1", "api", "2.0.0"), ("d1", "worker", "2.0.0"), ("d1", "libz", "1.1.0")}
        for slots in (3, 4, 1000):
            self.setUp()
            self.example()
            resp = self.plan(day=0, slots=slots)
            plan = resp.json()["plan"]
            self.assertEqual(plan_set(plan), want, f"slots {slots}: {plan}")
            self.assertEqual(len(plan["upgrades"]), 3)
            self.assertEqual(plan["slots"], slots)

    def test_s3_r20_r39_carrying_out_the_three_upgrades_closes_the_exposure(self):
        """After the team carries the plan out and the scanner reports it, no exposure is open."""
        self.example()
        self.assertEqual(len(self.exposure_list()), 1)
        ups = self.plan(day=0, slots=3).json()["plan"]["upgrades"]
        self.scan("d1", [{"package": u["package"], "version": u["version"]} for u in ups], day=0)
        self.assertEqual(self.exposure_list(), [])

    def test_s3_r21_r22_example_with_two_slots_the_plan_stays_empty(self):
        """No set of at most two upgrades satisfies the requirements, so the exposure stays open."""
        for slots in (0, 1, 2):
            self.setUp()
            self.example()
            plan = self.plan(day=0, slots=slots).json()["plan"]
            self.assertEqual(plan["upgrades"], [], f"slots {slots}")
            self.assertEqual(len(self.exposure_list()), 1)

    def test_s3_r21_example_libz_2_0_0_is_never_chosen(self):
        """libz 2.0.0 would break the worker's requirement: no plan moves libz there (with or without worker 2.0.0)."""
        for kw in ({}, {"with_libz_1_1": False}):
            self.setUp()
            self.example(**kw)
            for slots in (3, 5):
                self.s.reset(reset_body())
                self.example(**kw)
                plan = self.plan(day=0, slots=slots).json()["plan"]
                self.assertNotIn(("d1", "libz", "2.0.0"), plan_set(plan))
                if kw:
                    self.assertEqual(plan["upgrades"], [])

    def test_s3_r20_example_needs_the_deployment_window(self):
        """Outside the deployment's windows the plan holds no upgrade even with many slots."""
        self.example()
        plan = self.plan(day=1, slots=10).json()["plan"]
        self.assertEqual(plan["upgrades"], [])

    def test_s3_r16_r20_example_variants_without_a_complete_set(self):
        """Without worker 2.0.0 (or api 2.0.0) no set closes the exposure: the plan is empty at any size."""
        for kw in ({"with_worker2": False}, {"with_api2": False}):
            self.setUp()
            self.example(**kw)
            plan = self.plan(day=0, slots=10).json()["plan"]
            self.assertEqual(plan["upgrades"], [], f"{kw}: {plan}")
            self.assertEqual(len(self.exposure_list()), 1)

    def test_s3_r35_r15_smaller_set_when_only_one_client_exists(self):
        """With only api running, {api 2.0.0, libz 1.1.0} closes in two slots; one slot cannot."""
        self.rel("libz", "1.0.0")
        self.rel("libz", "1.1.0")
        self.rel("api", "1.0.0", requires=[rq("libz", None, "1.1.0")])
        self.rel("api", "2.0.0", requires=[rq("libz", "1.1.0", None)])
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0)
        self.scan("d1", [{"package": "api", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(plan_set(self.plan(day=0, slots=1)), set())
        self.assertEqual(plan_set(self.plan(day=3, slots=2)),
                         {("d1", "api", "2.0.0"), ("d1", "libz", "1.1.0")})

    # -- rule 3, third sentence ----------------------------------------------
    def test_s3_r14_requirement_of_an_upgraded_package_must_hold(self):
        """app 2.0.0 requires libz 1.5.0 or newer, which is not run: the upgrade of app is not allowed."""
        self.rel("libz", "1.0.0")
        self.rel("app", "1.0.0")
        self.rel("app", "2.0.0", requires=[rq("libz", "1.5.0", None)])
        self.advisory("A1", "app", [{"introduced": None, "fixed": "2.0.0"}], day=0)
        self.scan("d1", [{"package": "app", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(plan_set(self.plan(day=0, slots=5)), set())

    def test_s3_r14_requirement_of_an_upgraded_package_holds_after_the_upgrade(self):
        """Control: when the requirement of the new release holds, the upgrade is made (and forced by rule 4)."""
        self.rel("libz", "1.5.0")
        self.rel("app", "1.0.0")
        self.rel("app", "2.0.0", requires=[rq("libz", "1.5.0", None)])
        self.advisory("A1", "app", [{"introduced": None, "fixed": "2.0.0"}], day=0)
        self.scan("d1", [{"package": "app", "version": "1.0.0"}, {"package": "libz", "version": "1.5.0"}], day=0)
        self.assertEqual(plan_set(self.plan(day=0, slots=1)), {("d1", "app", "2.0.0")})

    def test_s3_r14_requirement_on_an_upgraded_package_must_hold(self):
        """app 1.0.0 requires libz below 1.1.0, so libz may not move to 1.1.0 while app stays."""
        for app_requires, want in (([rq("libz", None, "1.1.0")], set()), ([], {("d1", "libz", "1.1.0")})):
            self.setUp()
            self.rel("libz", "1.0.0")
            self.rel("libz", "1.1.0")
            self.rel("app", "1.0.0", requires=app_requires)
            self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0)
            self.scan("d1", [{"package": "app", "version": "1.0.0"},
                             {"package": "libz", "version": "1.0.0"}], day=0)
            self.assertEqual(plan_set(self.plan(day=0, slots=1)), want, f"app requires {app_requires}")

    def test_s3_r14_requirement_on_a_package_not_run_does_not_hold(self):
        """A release whose requirement names a package the deployment does not run cannot be moved to."""
        for ghost_requires, want in (([rq("ghost", None, None)], set()), ([], {("d1", "app", "2.0.0")})):
            self.setUp()
            self.rel("ghost", "1.0.0")
            self.rel("app", "1.0.0")
            self.rel("app", "2.0.0", requires=ghost_requires)
            self.advisory("A1", "app", [{"introduced": None, "fixed": "2.0.0"}], day=0)
            self.scan("d1", [{"package": "app", "version": "1.0.0"}], day=0)
            self.assertEqual(plan_set(self.plan(day=0, slots=3)), want)

    def test_s3_r14_requirement_on_a_package_of_another_ecosystem_does_not_hold(self):
        """A wren requirement on libz is not met by a crane libz inside the range."""
        for lib_eco, want in (("crane", set()), ("wren", {("d1", "app", "2.0.0")})):
            self.setUp()
            self.rel("libz", "1.5.0", ecosystem=lib_eco)
            self.rel("app", "1.0.0", ecosystem="wren")
            self.rel("app", "2.0.0", requires=[rq("libz", "1.0.0", None)], ecosystem="wren")
            self.advisory("A1", "app", [{"introduced": None, "fixed": "2.0.0"}], day=0, ecosystem="wren")
            self.scan("d1", [{"ecosystem": "wren", "package": "app", "version": "1.0.0"},
                             {"ecosystem": lib_eco, "package": "libz", "version": "1.5.0"}], day=0)
            plan = self.plan(day=0, slots=3).json()["plan"]
            self.assertEqual(plan_set(plan), want)

    def test_s3_r14_requirement_already_broken_elsewhere_does_not_block_other_upgrades(self):
        """Only requirements of or on an upgraded package are checked; an old violation elsewhere is left."""
        self.rel("libz", "1.0.0")
        self.rel("app", "1.0.0", requires=[rq("libz", "3.0.0", None)])
        self.rel("tool", "1.0.0")
        self.rel("tool", "2.0.0")
        self.advisory("A1", "tool", [{"introduced": None, "fixed": "2.0.0"}], day=0)
        self.scan("d1", [{"package": "app", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"},
                         {"package": "tool", "version": "1.0.0"}], day=0)
        self.assertEqual(plan_set(self.plan(day=0, slots=1)), {("d1", "tool", "2.0.0")})

    def test_s3_r14_r34_requirement_on_upgraded_package_must_hold_after_the_upgrade_too(self):
        """app requires libz 2.0.0 or newer (broken now): libz may move to 2.0.0 but not to 1.2.0."""
        self.rel("libz", "1.0.0")
        self.rel("libz", "1.2.0")
        self.rel("libz", "2.0.0")
        self.rel("app", "1.0.0", requires=[rq("libz", "2.0.0", None)])
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.5.0"}], day=0)
        self.scan("d1", [{"package": "app", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(plan_set(self.plan(day=0, slots=1)), {("d1", "libz", "2.0.0")})

    # -- the starting policy: passing over and walking again ----------------------
    def test_s3_r40_r42_exposure_no_allowed_version_closes_is_passed_over(self):
        """The walk goes on to the end of the list: a blocked exposure does not stop the plan."""
        self.rel("libz", "1.0.0")
        self.rel("libz", "1.1.0")
        self.rel("app", "1.0.0", requires=[rq("libz", None, "1.1.0")])
        self.rel("tool", "1.0.0")
        self.rel("tool", "2.0.0")
        # the exposure on libz weighs more (severity 90 vs 40) but cannot be closed
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}], severity=90, day=0)
        self.advisory("A2", "tool", [{"introduced": None, "fixed": "2.0.0"}], severity=40, day=0)
        self.scan("d1", [{"package": "app", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"},
                         {"package": "tool", "version": "1.0.0"}], day=0)
        self.assertEqual(plan_set(self.plan(day=0, slots=1)), {("d1", "tool", "2.0.0")})

    def test_s3_r41_walk_again_after_an_upgrade_is_added(self):
        """api 2.0.0 is added first; only then libz 1.1.0 is allowed, so the walk must go over the list again."""
        self.rel("libz", "1.0.0")
        self.rel("libz", "1.1.0")
        self.rel("api", "1.0.0", requires=[rq("libz", None, "1.1.0")])
        self.rel("api", "2.0.0", requires=[rq("libz", "1.0.0", None)])
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}], severity=90, day=0)
        self.advisory("A2", "api", [{"introduced": None, "fixed": "2.0.0"}], severity=40, day=0)
        self.scan("d1", [{"package": "api", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(plan_set(self.plan(day=0, slots=2)),
                         {("d1", "api", "2.0.0"), ("d1", "libz", "1.1.0")})

    def test_s3_r35_r41_r42_set_found_when_walk_adds_nothing_then_walk_again(self):
        """A set closing the first closable exposure is added; afterwards the other exposure is walked again."""
        self.rel("libz", "1.0.0")
        self.rel("libz", "1.1.0")
        self.rel("api", "1.0.0", requires=[rq("libz", None, "1.1.0")])
        self.rel("api", "2.0.0", requires=[rq("libz", "1.1.0", None)])
        self.rel("tool", "1.0.0")
        self.rel("tool", "2.0.0")
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}], severity=90, day=0)
        self.advisory("A2", "tool", [{"introduced": None, "fixed": "2.0.0"}], severity=10, day=0)
        self.scan("d1", [{"package": "api", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"},
                         {"package": "tool", "version": "1.0.0"}], day=0)
        self.assertEqual(plan_set(self.plan(day=0, slots=3)),
                         {("d1", "api", "2.0.0"), ("d1", "libz", "1.1.0"), ("d1", "tool", "2.0.0")})

    def test_s3_r35_r42_stops_when_no_set_exists_and_answers_in_time(self):
        """With nothing to add the plan comes back (empty) within the request limit."""
        self.rel("libz", "1.0.0")
        self.rel("libz", "1.1.0")
        self.rel("api", "1.0.0", requires=[rq("libz", None, "1.1.0")])
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0)
        self.scan("d1", [{"package": "api", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(plan_set(self.plan(day=0, slots=1000)), set())

    # -- shared slots with requirements (stage 2 slot counting) ---------------------
    def test_s3_r13_r15_r35_shared_slots_count_with_requirements(self):
        """wren upgrades to the same version on two deployments share a slot; sets are per deployment."""
        self.s.reset(reset_body([
            {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0]},
            {"deployment_id": "d2", "team_id": "t2", "criticality": 3, "windows": [0]},
        ]))
        for v in ("1.0.0", "1.1.0"):
            self.rel("libz", v, ecosystem="wren")
        self.rel("api", "1.0.0", requires=[rq("libz", None, "1.1.0")], ecosystem="wren")
        self.rel("api", "2.0.0", requires=[rq("libz", "1.1.0", None)], ecosystem="wren")
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0, ecosystem="wren")
        both = [{"ecosystem": "wren", "package": "api", "version": "1.0.0"},
                {"ecosystem": "wren", "package": "libz", "version": "1.0.0"}]
        self.scan("d1", both, day=0)
        self.scan("d2", both, day=0)
        self.assertEqual(plan_set(self.plan(day=0, slots=1)), set())
        plan = self.plan(day=7, slots=2).json()["plan"]
        keys = {(u["deployment_id"], u["package"], u["version"]) for u in plan["upgrades"]}
        # two slots are taken whichever deployments get them; the set of a deployment is whole
        self.assertTrue(keys, plan)
        for d in ("d1", "d2"):
            mine = {k for k in keys if k[0] == d}
            self.assertIn(mine, (set(), {(d, "api", "2.0.0"), (d, "libz", "1.1.0")}), plan)
        self.assertEqual(len({(u["package"], u["version"]) for u in plan["upgrades"]}), 2)

    # -- randomized rules 3 and 4 with requirements -----------------------------------
    def test_s3_r13_r14_r15_r34_r35_randomized_rules_with_requirements(self):
        """Over 250 generated worlds every plan obeys rule 3 (with requirements) and rule 4 (own oracle)."""
        rng = random.Random(20260902)
        names = ["lib", "api", "wrk", "utl"]
        base = [(1, 0), (1, 1), (2, 0)]
        deps = ["d1", "d2", "d3"]
        stats = {"nonempty": 0, "rule4_forced": 0, "with_requirements": 0}

        def text(v):
            return f"{v[0]}.{v[1]}.0"

        def inside(v, lo, hi):
            return (lo is None or v >= lo) and (hi is None or v < hi)

        for case in range(250):
            windows = {d: sorted(rng.sample(range(7), rng.randint(1, 7))) for d in deps}
            self.assertEqual(self.s.reset(reset_body_deps(rng, deps, windows)).status, 204)
            eco = {n: rng.choice(["plain", "wren"]) for n in names}
            released, reqs = {}, {}
            for n in names:
                released[n] = sorted(rng.sample(base, rng.randint(1, 3)))
                for v in released[n]:
                    rl = []
                    if rng.random() < 0.55:
                        for m in rng.sample([x for x in names if x != n], rng.randint(1, 2)):
                            lo = rng.choice([None] + base)
                            hi = rng.choice([None] + base + [(9, 0)])
                            if lo is not None and hi is not None and not lo < hi:
                                lo = None
                            rl.append((m, lo, hi))
                    reqs[(n, v)] = rl
                    self.rel(n, text(v), ecosystem=eco[n], requires=[
                        rq(m, None if lo is None else text(lo), None if hi is None else text(hi))
                        for m, lo, hi in rl])
            advs = []
            for i, n in enumerate(names):
                if rng.random() < 0.8:
                    lo = rng.choice([None] + released[n])
                    hi = rng.choice(released[n] + [(9, 0)])
                    if lo is not None and not lo < hi:
                        lo = None
                    advs.append((n, lo, hi))
                    self.advisory(f"A{i}", n, [{"introduced": None if lo is None else text(lo),
                                                "fixed": text(hi)}],
                                  severity=rng.randint(0, 100), day=0, ecosystem=eco[n])
            running = {}
            for d in deps:
                run = {n: rng.choice(released[n]) for n in names if rng.random() < 0.75}
                running[d] = run
                self.scan(d, [{"ecosystem": eco[n], "package": n, "version": text(v)}
                              for n, v in sorted(run.items())], day=0)
            day = rng.randint(0, 6)
            slots = rng.choice([0, 1, 2, 3, 4, 5, 8])
            ups = self.plan(day=day, slots=slots).json()["plan"]["upgrades"]

            def usable(d):
                return day % 7 in windows[d]

            def after_ok(d, upgrades):
                after = dict(running[d])
                after.update(upgrades)
                for p, v in after.items():
                    for m, lo, hi in reqs[(p, v)]:
                        if p in upgrades or (eco[m] == eco[p] and m in upgrades):
                            if eco[m] != eco[p] or m not in after or not inside(after[m], lo, hi):
                                return False
                return True

            def parse(t):
                a, b, _ = t.split(".")
                return (int(a), int(b))

            plan_by = {d: {} for d in deps}
            for u in ups:
                d, n = u["deployment_id"], u["package"]
                self.assertEqual(u["ecosystem"], eco[n], f"case {case}")
                self.assertNotIn(n, plan_by[d], f"case {case}: twice")
                v = parse(u["version"])
                self.assertTrue(usable(d), f"case {case}: {d} not usable")
                self.assertIn(n, running[d], f"case {case}")
                self.assertGreater(v, running[d][n], f"case {case}")
                self.assertIn(v, released[n], f"case {case}")
                plan_by[d][n] = v
            for d in deps:
                self.assertTrue(after_ok(d, plan_by[d]), f"case {case} {d}: rule 3 requirements broken; "
                                f"plan {plan_by[d]} running {running[d]} reqs "
                                f"{ {k: v for k, v in reqs.items()} }")

            def slot_count(by):
                plain = sum(1 for d in by for n in by[d] if eco[n] == "plain")
                shared = {(n, v) for d in by for n, v in by[d].items() if eco[n] != "plain"}
                return plain + len(shared)

            taken = slot_count(plan_by)
            self.assertLessEqual(taken, slots, f"case {case}")
            if ups:
                stats["nonempty"] += 1
            if any(reqs[(n, v)] for d in deps for n, v in running[d].items()):
                stats["with_requirements"] += 1
            if taken < slots:
                for d in deps:
                    if not usable(d):
                        continue
                    free = [n for n in running[d] if n not in plan_by[d]]
                    options = [[None] + [v for v in released[n] if v > running[d][n]] for n in free]
                    for combo in itertools.product(*options):
                        chosen = {n: v for n, v in zip(free, combo) if v is not None}
                        if not chosen:
                            continue
                        merged = dict(plan_by[d])
                        merged.update(chosen)
                        if not after_ok(d, merged):
                            continue
                        trial = dict(plan_by)
                        trial[d] = merged
                        if slot_count(trial) > slots:
                            continue
                        closes = any(
                            running[d][n] is not None and inside(running[d][n], lo, hi) and not inside(v, lo, hi)
                            for n, v in chosen.items() for an, lo, hi in advs if an == n)
                        self.assertFalse(
                            closes,
                            f"case {case}: plan {plan_by} leaves {taken} of {slots} slots but {d} could add "
                            f"{chosen} closing an exposure; running {running[d]} advisories {advs} reqs {reqs}")
                        stats["rule4_forced"] += 1
        self.assertGreater(stats["nonempty"], 25, stats)
        self.assertGreater(stats["with_requirements"], 100, stats)


def reset_body_deps(rng, deps, windows):
    return reset_body([{"deployment_id": d, "team_id": "t1", "criticality": rng.randint(1, 5),
                        "windows": windows[d]} for d in deps])




class PlanVolumeSpecTest(S3Test):

    def test_s3_r35_r42_large_world_plan_answers_within_the_request_limit(self):
        """40 deployments of 25 packages with requirements: the plan comes back within 1 s and obeys rule 3."""
        rng = random.Random(20260904)
        names = [f"pkg{i:02d}" for i in range(60)]
        vers = ["1.0.0", "1.1.0", "2.0.0"]
        deps = [f"v{i:02d}" for i in range(40)]
        self.assertEqual(self.s.reset(reset_body([
            {"deployment_id": d, "team_id": "t1", "criticality": rng.randint(1, 5), "windows": [0, 1, 2, 3, 4, 5, 6]}
            for d in deps])).status, 204)
        reqs = {}
        for n in names:
            for v in vers:
                rl = []
                if rng.random() < 0.5:
                    for m in rng.sample([x for x in names if x != n], rng.randint(1, 3)):
                        lo = rng.choice([None, "1.0.0", "1.1.0"])
                        hi = rng.choice([None, "2.0.0", "9.0.0"])
                        rl.append((m, lo, hi))
                reqs[(n, v)] = rl
                self.rel(n, v, requires=[rq(m, lo, hi) for m, lo, hi in rl])
        for i, n in enumerate(names[:40]):
            self.advisory(f"A{i:02d}", n, [{"introduced": None, "fixed": rng.choice(["1.1.0", "2.0.0"])}],
                          severity=rng.randint(10, 100), day=0)
        running = {}
        for d in deps:
            run = {n: rng.choice(vers) for n in rng.sample(names, 25)}
            running[d] = run
            self.scan(d, [{"package": n, "version": v} for n, v in sorted(run.items())], day=0)
        resp = self.s.post("/plans", {"day": 1, "slots": 60}, token=sp.OPS, timeout=1.0)
        self.assertEqual(resp.status, 201, resp.text()[:300])
        ups = resp.json()["plan"]["upgrades"]
        self.assertLessEqual(len(ups), 60)
        self.assertGreater(len(ups), 0)
        by = {}
        for u in ups:
            by.setdefault(u["deployment_id"], {})[u["package"]] = u["version"]
        key = lambda t: tuple(int(x) for x in t.split("."))
        for d, upgrades in by.items():
            after = dict(running[d])
            for n, v in upgrades.items():
                self.assertIn(n, running[d])
                self.assertGreater(key(v), key(running[d][n]))
            after.update(upgrades)
            for p, v in after.items():
                for m, lo, hi in reqs[(p, v)]:
                    if p in upgrades or m in upgrades:
                        self.assertIn(m, after, f"{d}: {p} requires {m} which is not run")
                        x = key(after[m])
                        self.assertTrue((lo is None or x >= key(lo)) and (hi is None or x < key(hi)),
                                        f"{d}: {p} {v} requires {m} {lo}..{hi}, runs {after[m]}")
