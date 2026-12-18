import random
import re
import unittest

from spec_support import (
    FEED, OPS, SCANNER, TEAM1, SpecTest, new_key,
)


def ver_tuple(version: str):
    return tuple(int(part) for part in version.split("."))


class DaysVersionsTests(SpecTest):
    def test_s1_r21_day_required_integer_nonnegative(self):
        self.release("libz", "1.0.0", day=0)
        self.assertEqual(self.summary()["day"], 0)
        self.release("libz", "1.0.1", day=1)
        for bad in (-1, 1.5, "0", True, None):
            resp = self.s.post("/releases", {"package": "libz", "version": "1.0.2", "day": bad},
                               token=FEED)
            self.err(resp, 422, "validation_failed")
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.0.2"},
                             token=FEED), 422, "validation_failed")
        # every state-changing request needs a day
        self.err(self.s.post("/plans", {"slots": 0}, token=OPS), 422, "validation_failed")
        self.advisory("A1", "libz", [{"introduced": None, "fixed": None}], day=1)
        self.err(self.s.post("/advisories/A1/exploited", {}, token=FEED),
                 422, "validation_failed")

    def test_s1_r22_r23_r24_day_from_request_stale_and_high_day(self):
        # the service takes day from the request; a fresh reset is day 0
        self.release("libz", "1.0.0", day=3)
        self.assertEqual(self.summary()["day"], 3)
        # stale day changes nothing and does not lower highest
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.1.0", "day": 2},
                             token=FEED), 409, "stale_time")
        self.assertEqual(self.summary()["day"], 3)
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 2, "packages": [{"package": "libz", "version": "1.0.0"}]},
                             token=SCANNER), 409, "stale_time")
        self.assertEqual(self.deployment("d1")["last_scan_day"], None)
        self.assertEqual(self.deployment("d1")["packages"], [])
        # same day is accepted
        self.release("libz", "1.1.0", day=3)
        self.assertEqual(self.summary()["day"], 3)
        # high day rises only with 200/201
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.2.0", "day": 9,
                                           "extra": 1}, token=FEED), 422, "validation_failed")
        self.assertEqual(self.summary()["day"], 3)
        self.err(self.s.post("/advisories/A404/exploited", {"day": 9}, token=FEED),
                 404, "not_found")
        self.assertEqual(self.summary()["day"], 3)
        self.err(self.s.post("/plans", {"day": 9, "slots": 0}, token="bad"),
                 401, "unauthenticated")
        self.assertEqual(self.summary()["day"], 3)
        self.assertEqual(self.plan(9, 0).status, 201)
        self.assertEqual(self.summary()["day"], 9)

    def test_s1_r25_windows_day_mod_7(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "2.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.5.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        # d1 windows [0, 3]: day 7 mod 7 = 0 in; day 10 mod 7 = 3 in; day 8 mod 7 = 1 out
        self.assertEqual(self.plan(8, 1).json()["plan"]["upgrades"], [])
        self.assertEqual(len(self.plan(10, 1).json()["plan"]["upgrades"]), 1)
        self.assertEqual(len(self.plan(14, 1).json()["plan"]["upgrades"]), 1)

    def test_s1_r26_r28_version_validation(self):
        valid = ["0.0.0", "1.2.3", "1.10.0", "999999999.0.1", "0.999999999.999999999"]
        for i, version in enumerate(valid):
            self.release("libz", version, day=0)
        self.assertEqual(self.s.post("/releases", {"package": "libz", "version": "1.2.3",
                                                   "day": 0}, token=FEED).status, 409)
        invalid = [
            "", "1", "1.2", "1.2.3.4", "01.2.3", "1.02.3", "1.2.03",
            "1.2.-3", "1.2.3a", "v1.2.3", " 1.2.3", "1.2.3 ",
            "1000000000.0.0", "0.0.1000000000", "1..2", "1.2.", ".1.2",
            "1.2.3\n", "1.2.3.0", "1.2.3-rc1", "1,2,3", "1.2.3 ",
        ]
        for version in invalid:
            resp = self.s.post("/releases", {"package": "libz", "version": version, "day": 0},
                               token=FEED)
            self.err(resp, 422, "validation_failed")
            resp2 = self.s.post("/advisories", {
                "advisory_id": "Ax", "package": "libz",
                "ranges": [{"introduced": version, "fixed": "9.9.9"}],
                "severity": 1, "likelihood": 1, "day": 0}, token=FEED)
            self.err(resp2, 422, "validation_failed")

    def test_s1_r27_version_compare_numeric(self):
        self.release("libz", "1.9.0", day=0)
        self.release("libz", "1.10.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.9.0", "fixed": "1.10.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.9.0"}], day=0)
        self.assertEqual(len(self.exposure_list()), 1)
        self.scan("d1", [{"package": "libz", "version": "1.10.0"}], day=1)
        self.assertEqual(self.exposure_list(), [])
        # introduced is inclusive; fixed is exclusive
        self.release("libz", "2.0.0", day=1)
        self.advisory("A2", "libz", [{"introduced": "2.0.0", "fixed": "2.0.1"}], day=1)
        self.scan("d1", [{"package": "libz", "version": "2.0.0"}], day=2)
        self.assertEqual([e["advisory_id"] for e in self.exposure_list()], ["A2"])

    def test_s1_r29_r30_r31_ranges_validation_and_containment(self):
        # both null: every version is inside
        self.release("libz", "0.0.0", day=0)
        self.release("libz", "0.9.9", day=0)
        self.release("libz", "9.9.9", day=0)
        self.advisory("Aall", "libz", [{"introduced": None, "fixed": None}], day=0)
        self.scan("d1", [{"package": "libz", "version": "9.9.9"}], day=0)
        self.assertEqual([e["advisory_id"] for e in self.exposure_list()], ["Aall"])
        # introduced only
        self.advisory("Aint", "libz", [{"introduced": "1.0.0", "fixed": None}], day=0)
        self.scan("d2", [{"package": "libz", "version": "0.9.9"}], day=0)
        self.assertEqual([e["advisory_id"]
                          for e in self.exposure_list(query="deployment_id=d2")], ["Aall"])
        # fixed only: version older than fixed
        self.advisory("Afix", "libz", [{"introduced": None, "fixed": "1.0.0"}], day=0)
        self.scan("d2", [{"package": "libz", "version": "0.9.9"}], day=1)
        ids = [e["advisory_id"] for e in self.exposure_list(query="deployment_id=d2")]
        self.assertEqual(sorted(ids), ["Aall", "Afix"])
        # introduced must be older than fixed
        for ranges in (
            [{"introduced": "2.0.0", "fixed": "1.0.0"}],
            [{"introduced": "1.0.0", "fixed": "1.0.0"}],
        ):
            self.err(self.s.post("/advisories", {
                "advisory_id": "Abad", "package": "libz", "ranges": ranges,
                "severity": 1, "likelihood": 0, "day": 1}, token=FEED),
                422, "validation_failed")
        # missing/extra range fields
        for rng in ({"introduced": "1.0.0"}, {"fixed": "2.0.0"},
                    {"introduced": None},
                    {"introduced": "1.0.0", "fixed": "2.0.0", "extra": 1}):
            self.err(self.s.post("/advisories", {
                "advisory_id": "Abad2", "package": "libz", "ranges": [rng],
                "severity": 1, "likelihood": 0, "day": 1}, token=FEED),
                422, "validation_failed")

    def test_s1_r32_package_name_pattern(self):
        good = ["a", "0", "a0", "lib-z", "a" * 64, "0-" + "z" * 62]
        for i, name in enumerate(good):
            self.release(name, "1.0.0", day=0)
        self.assertEqual(self.s.post("/releases", {"package": good[0], "version": "1.0.0",
                                                   "day": 0}, token=FEED).status, 409)
        bad = ["", "-a", "A", "a_b", "a.b", "a/b", "a b", "a" * 65, "é", "a\n"]
        for name in bad:
            resp = self.s.post("/releases", {"package": name, "version": "1.0.0", "day": 0},
                               token=FEED)
            self.err(resp, 422, "validation_failed")
            resp2 = self.s.post("/advisories", {
                "advisory_id": "Abad", "package": name,
                "ranges": [{"introduced": None, "fixed": None}],
                "severity": 1, "likelihood": 0, "day": 0}, token=FEED)
            self.err(resp2, 422, "validation_failed")

    def test_s1_r33_id_pattern(self):
        # team/deployment/advisory ids: 1..64 chars from [A-Za-z0-9_.:-]
        good = ["a", "Z", "0", "A_.:-9", "x" * 64]
        for i, tid in enumerate(good):
            body = {
                "teams": [{"team_id": tid, "token": f"tok-{i}"}],
                "deployments": [{"deployment_id": tid, "team_id": tid,
                                 "criticality": 3, "windows": [0]}],
                "feed_token": "f", "scanner_token": "s", "ops_token": "o",
            }
            self.assertEqual(self.s.reset(body).status, 204)
            self.assertEqual(self.s.post("/releases", {"package": "libz", "version": "1.0.0",
                                                       "day": 0}, token="f").status, 201)
            r = self.s.post("/advisories", {
                "advisory_id": tid, "package": "libz",
                "ranges": [{"introduced": None, "fixed": None}],
                "severity": 1, "likelihood": 0, "day": 0}, token="f")
            self.assertEqual(r.status, 201, r.text()[:300])
            self.assertEqual(self.s.get(f"/advisories/{tid}", token="o").status, 200)
        for bad_id in ("", "a b", "a/b", "a@b", "a" * 65, "é", "a\n"):
            body = {
                "teams": [{"team_id": "t1", "token": "tok"}],
                "deployments": [], "feed_token": "f", "scanner_token": "s", "ops_token": "o",
            }
            body["teams"][0]["team_id"] = bad_id
            self.err(self.s.reset(body), 422, "validation_failed")
            self.err(self.s.post("/advisories", {
                "advisory_id": bad_id, "package": "libz",
                "ranges": [{"introduced": None, "fixed": None}],
                "severity": 1, "likelihood": 0, "day": 0}, token="f"),
                422, "validation_failed")

    def test_s1_r121_string_order_names_and_ids(self):
        # package order is character-by-character: uppercase sorts before lowercase,
        # but package names are lowercase; compare "a" < "a-1" < "a0" < "aa"
        self.release("libz", "1.0.0", day=0)
        for aid in ("A10", "A2", "A-1", "A_1"):
            self.advisory(aid, "libz", [{"introduced": None, "fixed": None}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        ids = [e["advisory_id"] for e in self.exposure_list()]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(ids, ["A-1", "A10", "A2", "A_1"])

    def test_s1_r114_r115_randomized_plan_invariants(self):
        rng = random.Random(20261219)
        for case in range(200):
            self.s.reset({
                "teams": [{"team_id": "t1", "token": "tok-1"},
                          {"team_id": "t2", "token": "tok-2"}],
                "deployments": [
                    {"deployment_id": "d1", "team_id": "t1",
                     "criticality": rng.randint(1, 5), "windows": sorted(rng.sample(range(7), rng.randint(1, 7)))},
                    {"deployment_id": "d2", "team_id": "t2",
                     "criticality": rng.randint(1, 5), "windows": sorted(rng.sample(range(7), rng.randint(1, 7)))},
                ],
                "feed_token": FEED, "scanner_token": SCANNER, "ops_token": OPS,
            })
            packages = ["liba", "libb", "libc"]
            released = set()
            running = {}
            for package in packages:
                versions = sorted({f"{rng.randint(0, 2)}.{rng.randint(0, 2)}.0"
                                   for _ in range(3)}, key=ver_tuple)
                for version in versions:
                    self.release(package, version, day=0)
                    released.add((package, version))
                if versions:
                    running[package] = rng.choice(versions)
            advisories = {}
            for package, current in running.items():
                newer = sorted((v for p, v in released if p == package and ver_tuple(v) > ver_tuple(current)),
                               key=ver_tuple)
                if not newer:
                    continue
                cut = rng.choice(newer)
                earlier = [v for v in sorted((v for p, v in released if p == package), key=ver_tuple)
                           if ver_tuple(v) < ver_tuple(cut)]
                intro = rng.choice(earlier) if earlier else None
                ranges = [{"introduced": intro, "fixed": cut}]
                self.advisory("A-" + package, package, ranges,
                              severity=rng.randint(0, 100), likelihood=0, day=0)
                advisories[package] = (ranges, current)
            if running:
                self.scan("d1", [{"package": p, "version": v} for p, v in sorted(running.items())], day=0)
            slots = rng.choice([0, 1, 1, 2, 5])
            plan_day = rng.choice([0, 1, 2, 3, 4, 5, 6])
            resp = self.s.post("/plans", {"day": plan_day, "slots": slots}, token=OPS)
            self.assertEqual(resp.status, 201, resp.text()[:300])
            upgrades = resp.json()["plan"]["upgrades"]
            self.assertLessEqual(len(upgrades), slots)
            pairs = [(u["deployment_id"], u["package"]) for u in upgrades]
            self.assertEqual(len(pairs), len(set(pairs)), "at most one upgrade per deployment/package")
            for upgrade in upgrades:
                self.assertIn(upgrade["deployment_id"], ("d1", "d2"))
                # windows check
                dep_win = self.deployment(upgrade["deployment_id"])["windows"]
                self.assertIn(plan_day % 7, dep_win)
                self.assertIn((upgrade["package"], upgrade["version"]), released)
                self.assertIn(upgrade["package"], running)
                self.assertGreater(ver_tuple(upgrade["version"]), ver_tuple(running[upgrade["package"]]))
            # if fewer than slots upgrades, no allowed upgrade closing an open
            # exposure remains for a window-eligible deployment and running package
            if len(upgrades) < slots:
                open_exps = self.exposure_list()
                existing = {(u["deployment_id"], u["package"]) for u in upgrades}
                for exp in open_exps:
                    dep = exp["deployment_id"]
                    dep_win = self.deployment(dep)["windows"]
                    if plan_day % 7 not in dep_win:
                        continue
                    if (dep, exp["package"]) in existing:
                        continue
                    package = exp["package"]
                    current = running[package]
                    ranges = advisories[package][0]
                    def inside(version):
                        v = ver_tuple(version)
                        for rng_item in ranges:
                            intro, fixed = rng_item["introduced"], rng_item["fixed"]
                            if intro is not None and v < ver_tuple(intro):
                                continue
                            if fixed is not None and v >= ver_tuple(fixed):
                                continue
                            return True
                        return False
                    closing = [v for p, v in released
                               if p == package and ver_tuple(v) > ver_tuple(current)
                               and not inside(v)]
                    self.assertFalse(
                        closing,
                        f"case {case}: left exposure {dep}/{package} unpatched with "
                        f"{slots - len(upgrades)} spare slots; closing versions {closing}",
                    )


if __name__ == "__main__":
    unittest.main()
