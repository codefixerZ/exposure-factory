import random

from spec_support import (
    FEED, OPS, SCANNER, TEAM1, TEAM2, SpecTest, new_key, standard_reset_body,
)


def ver_tuple(version: str):
    return tuple(int(part) for part in version.split("."))


class PlansTests(SpecTest):
    def test_s1_r86_r88_r91_plan_example_and_no_state_change(self):
        r = self.s.post("/plans", {"day": 7, "slots": 12}, token=OPS)
        self.assertEqual(r.status, 201)
        self.assertEqual(r.json(), {"plan": {"day": 7, "slots": 12, "upgrades": []}})
        self.err(self.s.post("/plans", {"day": 8}, token=OPS), 422, "validation_failed")
        self.err(self.s.post("/plans", {"slots": 0}, token=OPS), 422, "validation_failed")
        self.err(self.s.post("/plans", {"day": 8, "slots": 0, "extra": 1}, token=OPS),
                 422, "validation_failed")
        # plan changes nothing a deployment runs
        self.assertEqual(self.s.reset(standard_reset_body()).status, 204)
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        p = self.plan(3, 5).json()["plan"]
        self.assertIn({"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.2.0"},
                      p["upgrades"])
        dep = self.deployment("d1")
        self.assertEqual(dep["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
        self.assertEqual(dep["last_scan_day"], 0)
        exp = self.exposure_list()[0]
        self.assertEqual((exp["opened_day"], exp["fix_by"], exp["version"]),
                         (0, 90, "1.0.0"))

    def test_s1_r87_slots_bounds(self):
        r = self.s.post("/plans", {"day": 0, "slots": 0}, token=OPS)
        self.assertEqual(r.status, 201)
        self.assertEqual(r.json()["plan"]["upgrades"], [])
        self.assertEqual(self.s.post("/plans", {"day": 1, "slots": 1000}, token=OPS).status, 201)
        for bad in (-1, 1001, 1.5, "5", True, None):
            self.err(self.s.post("/plans", {"day": 2, "slots": bad}, token=OPS),
                     422, "validation_failed")
        self.err(self.s.post("/plans", {"day": 2}, token=OPS), 422, "validation_failed")
        self.err(self.s.post("/plans", {"day": 2, "slots": 5}, token=SCANNER),
                 403, "forbidden")
        self.err(self.s.post("/plans", {"day": 2, "slots": 5}, token=TEAM1),
                 403, "forbidden")
        self.err(self.s.post("/plans", {"day": 2, "slots": 5}, token=FEED),
                 403, "forbidden")

    def test_s1_r88_r8_rule3_windows_running_packages_and_released_newer(self):
        for package, version in (("libz", "1.0.0"), ("libz", "1.2.0"),
                                 ("other", "1.0.0"), ("other", "2.0.0")):
            self.release(package, version, day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}], day=0)
        self.advisory("A2", "other", [{"introduced": "1.0.0", "fixed": "1.5.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"},
                         {"package": "other", "version": "1.0.0"}], day=0)
        self.scan("d2", [{"package": "libz", "version": "1.0.0"}], day=0)
        # d1 windows [0,3], d2 windows [1,4]
        p1 = self.plan(1, 5).json()["plan"]
        self.assertEqual(p1["upgrades"],
                         [{"deployment_id": "d2", "ecosystem": "plain", "package": "libz", "version": "1.2.0"}])
        p3 = self.plan(3, 5).json()["plan"]
        got = {(u["deployment_id"], u["package"], u["version"]) for u in p3["upgrades"]}
        self.assertEqual(got, {("d1", "libz", "1.2.0"), ("d1", "other", "2.0.0")})

    def test_s1_r8_only_running_released_newer_at_most_slots_one_per_pair(self):
        self.release("libz", "0.9.0", day=0)
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.release("other", "1.0.0", day=0)
        self.release("other", "1.1.0", day=0)
        self.release("ghost", "2.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}], day=0)
        self.advisory("A2", "other", [{"introduced": "1.0.0", "fixed": "1.5.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"},
                         {"package": "other", "version": "1.0.0"}], day=0)
        p = self.plan(0, 5).json()["plan"]
        running = {"libz": "1.0.0", "other": "1.0.0"}
        released = {("libz", "0.9.0"), ("libz", "1.0.0"), ("libz", "1.2.0"),
                    ("other", "1.0.0"), ("other", "1.1.0"), ("ghost", "2.0.0")}
        pairs = set()
        for u in p["upgrades"]:
            self.assertEqual(u["deployment_id"], "d1")
            self.assertIn(u["package"], running)
            self.assertIn((u["package"], u["version"]), released)
            self.assertGreater(ver_tuple(u["version"]), ver_tuple(running[u["package"]]))
            pair = (u["deployment_id"], u["package"])
            self.assertNotIn(pair, pairs)
            pairs.add(pair)
        self.assertIn(("d1", "libz", "1.2.0"),
                      {(u["deployment_id"], u["package"], u["version"]) for u in p["upgrades"]})
        self.assertNotIn("ghost", {u["package"] for u in p["upgrades"]})

    def test_s1_r9_r88_rule4_must_close_when_slots_remain(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "2.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.5.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        p = self.plan(0, 5).json()["plan"]
        self.assertEqual(p["upgrades"],
                         [{"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "2.0.0"}])

    def test_s1_r8_r9_r88_slots_and_one_upgrade_per_pair(self):
        for package in ("liba", "libb", "libc"):
            self.release(package, "1.0.0", day=0)
            self.release(package, "2.0.0", day=0)
            self.advisory("A-" + package, package,
                          [{"introduced": "1.0.0", "fixed": "1.5.0"}], day=0)
        self.scan("d1", [{"package": p, "version": "1.0.0"} for p in ("liba", "libb", "libc")], day=0)
        p0 = self.plan(0, 2).json()["plan"]
        self.assertEqual(len(p0["upgrades"]), 2)
        pairs = [(u["deployment_id"], u["package"]) for u in p0["upgrades"]]
        self.assertEqual(len(pairs), len(set(pairs)))
        for u in p0["upgrades"]:
            self.assertEqual((u["deployment_id"], u["version"]), ("d1", "2.0.0"))
        p3 = self.plan(3, 1).json()["plan"]
        self.assertEqual(len(p3["upgrades"]), 1)
        p7 = self.plan(7, 0).json()["plan"]
        self.assertEqual(p7["upgrades"], [])
        p10 = self.plan(10, 5).json()["plan"]
        self.assertEqual(len(p10["upgrades"]), 3)
        self.assertEqual({u["package"] for u in p10["upgrades"]}, {"liba", "libb", "libc"})
        self.assertTrue(all(u["version"] == "2.0.0" for u in p10["upgrades"]))

    def test_s1_r90_upgrade_closes_only_outside_every_range(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.3.0", day=0)
        self.release("libz", "2.0.0", day=0)
        self.advisory("A1", "libz", [
            {"introduced": "1.0.0", "fixed": "1.2.0"},
            {"introduced": "1.3.0", "fixed": "2.0.0"},
        ], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        p = self.plan(0, 5).json()["plan"]
        self.assertEqual(p["upgrades"],
                         [{"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "2.0.0"}])

    def test_s1_r90_fixed_bound_is_outside_range(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.5.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.5.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        p = self.plan(0, 1).json()["plan"]
        self.assertEqual(p["upgrades"],
                         [{"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.5.0"}])

    def test_s1_r89_one_plan_per_day(self):
        self.assertEqual(self.plan(0, 0).status, 201)
        self.err(self.s.post("/plans", {"day": 0, "slots": 5}, token=OPS),
                 409, "already_planned")
        self.assertEqual(self.plan(1, 0).status, 201)
        # a stale day is stale_time before already_planned
        self.err(self.s.post("/plans", {"day": 0, "slots": 0}, token=OPS),
                 409, "stale_time")

    def test_s1_r91_r92_scanner_reports_plan_upgrade(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=75, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        p = self.plan(3, 5).json()["plan"]
        upgrade = next(u for u in p["upgrades"]
                       if u["deployment_id"] == "d1" and u["package"] == "libz")
        # plan itself did not change runs
        self.assertEqual(self.deployment("d1")["packages"],
                         [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
        self.assertEqual(len(self.exposure_list()), 1)
        # team carries out upgrade; scanner reports the result on the plan day
        self.scan("d1", [{"package": upgrade["package"], "version": upgrade["version"]}], day=3)
        self.assertEqual(self.exposure_list(), [])
        self.assertEqual(self.deployment("d1")["packages"],
                         [{"ecosystem": "plain", "package": upgrade["package"], "version": upgrade["version"]}])

    def test_s1_r8_r9_r88_randomized_plan_invariants(self):
        rng = random.Random(424242)
        packages = ["alpha", "beta", "gamma"]
        for case in range(200):
            self.s.reset({
                "teams": [{"team_id": "t1", "token": "tok-1"},
                          {"team_id": "t2", "token": "tok-2"}],
                "deployments": [
                    {"deployment_id": "d1", "team_id": "t1", "criticality": rng.randint(1, 5),
                     "windows": sorted(rng.sample(range(7), rng.randint(1, 7)))},
                    {"deployment_id": "d2", "team_id": "t2", "criticality": rng.randint(1, 5),
                     "windows": sorted(rng.sample(range(7), rng.randint(1, 7)))},
                ],
                "feed_token": FEED, "scanner_token": SCANNER, "ops_token": OPS,
            })
            released_by_package = {}
            running = {dep: {} for dep in ("d1", "d2")}
            for package in packages:
                versions = sorted({f"{rng.randint(0, 3)}.{rng.randint(0, 2)}.{rng.randint(0, 2)}"
                                   for _ in range(4)}, key=ver_tuple)
                if not versions:
                    versions = ["1.0.0"]
                released_by_package[package] = versions
                for version in versions:
                    self.release(package, version, day=0)
                for dep in ("d1", "d2"):
                    if rng.random() < 0.85:
                        running[dep][package] = rng.choice(versions)
            advisories = {}
            for package in packages:
                versions = released_by_package[package]
                if len(versions) < 1:
                    continue
                if len(versions) >= 2 and rng.random() < 0.8:
                    a, b = sorted(rng.sample(range(len(versions)), 2))
                    intro, fixed = versions[a], versions[b]
                else:
                    intro, fixed = None, versions[-1]
                ranges = [{"introduced": intro, "fixed": fixed}]
                self.advisory("A-" + package, package, ranges,
                              severity=rng.randint(0, 100), likelihood=0, day=0)
                advisories[package] = ranges
            for dep in ("d1", "d2"):
                if running[dep]:
                    self.scan(dep, [{"package": p, "version": v}
                                    for p, v in sorted(running[dep].items())], day=0)
            slots = rng.choice([0, 1, 2, 3, 6, 10])
            day = rng.choice(range(0, 14))
            resp = self.s.post("/plans", {"day": day, "slots": slots}, token=OPS)
            self.assertEqual(resp.status, 201, resp.text()[:300])
            upgrades = resp.json()["plan"]["upgrades"]
            self.assertEqual(resp.json()["plan"]["day"], day)
            self.assertEqual(resp.json()["plan"]["slots"], slots)
            self.assertLessEqual(len(upgrades), slots)
            pairs = [(u["deployment_id"], u["package"]) for u in upgrades]
            self.assertEqual(len(pairs), len(set(pairs)), "at most one upgrade per pair")

            def inside(version, ranges):
                value = ver_tuple(version)
                for rng_item in ranges:
                    intro, fixed = rng_item["introduced"], rng_item["fixed"]
                    if intro is not None and value < ver_tuple(intro):
                        continue
                    if fixed is not None and value >= ver_tuple(fixed):
                        continue
                    return True
                return False

            current_state = {}
            for dep in ("d1", "d2"):
                current_state[dep] = self.deployment(dep)["packages"]
                windows = self.deployment(dep)["windows"]
                for upgrade in upgrades:
                    if upgrade["deployment_id"] != dep:
                        continue
                    self.assertIn(day % 7, windows,
                                  f"case {case}: upgrade outside window")

            for upgrade in upgrades:
                dep, package, version = (upgrade["deployment_id"], upgrade["package"],
                                         upgrade["version"])
                self.assertIn(package, running[dep], f"case {case}: package not run")
                self.assertIn(version, released_by_package[package],
                              f"case {case}: not released")
                self.assertGreater(ver_tuple(version), ver_tuple(running[dep][package]),
                                   f"case {case}: not newer than running")

            # Rule 4: with spare slots, no allowed upgrade closing an open exposure remains
            if len(upgrades) < slots:
                open_exps = self.exposure_list()
                already = {(u["deployment_id"], u["package"]) for u in upgrades}
                for exp in open_exps:
                    dep = exp["deployment_id"]
                    windows = self.deployment(dep)["windows"]
                    if day % 7 not in windows:
                        continue
                    if (dep, exp["package"]) in already:
                        continue
                    if exp["package"] not in running[dep]:
                        continue
                    current = running[dep][exp["package"]]
                    ranges = advisories[exp["package"]]
                    closing = [version for version in released_by_package[exp["package"]]
                               if ver_tuple(version) > ver_tuple(current)
                               and not inside(version, ranges)]
                    self.assertFalse(
                        closing,
                        f"case {case}: spare slots {slots - len(upgrades)} but "
                        f"{dep}/{exp['package']} closable by {closing}",
                    )
