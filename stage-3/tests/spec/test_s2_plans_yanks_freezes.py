"""Spec-derived Stage 2 tests: Shared-slot plans, yanks, freezes, and policy (R47-R64, R84-R85, R89)."""
from __future__ import annotations

import random

import spec_support as sp


def _multi_dep_reset() -> dict:
    return {
        "teams": [
            {"team_id": "t1", "token": sp.TEAM1},
            {"team_id": "t2", "token": sp.TEAM2},
        ],
        "deployments": [
            {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 1, 2, 3, 4, 5, 6]},
            {"deployment_id": "d2", "team_id": "t1", "criticality": 3, "windows": [0, 1, 2, 3, 4, 5, 6]},
            {"deployment_id": "d3", "team_id": "t2", "criticality": 3, "windows": [0, 1, 2, 3, 4, 5, 6]},
            {"deployment_id": "d4", "team_id": "t2", "criticality": 2, "windows": [0, 1, 2, 3, 4, 5, 6]},
            {"deployment_id": "d5", "team_id": "t2", "criticality": 2, "windows": [0, 1, 2, 3, 4, 5, 6]},
        ],
        "feed_token": sp.FEED,
        "scanner_token": sp.SCANNER,
        "ops_token": sp.OPS,
    }


class PlansYanksFreezesSpecTest(sp.SpecTest):

    def test_s2_r47_r49_r50_r52_shared_slot_non_plain_packages(self):
        """Upgrades of one non-plain package to the same version share 1 slot; different version or ecosystem takes another."""
        self.assertEqual(self.s.reset(_multi_dep_reset()).status, 204)
        # heron libz: 1.0 -> 2.0 on d1, d2, d3 (1 slot); 2.0 -> 2.1 on d4 (2nd slot)
        # crane libz: 1.0 -> 2.0 on d5 (3rd slot)
        self.release("libz", "1.0", day=0, ecosystem="heron")
        self.release("libz", "2.0", day=0, ecosystem="heron")
        self.release("libz", "2.1", day=0, ecosystem="heron")
        self.release("libz", "1.0", day=0, ecosystem="crane")
        self.release("libz", "2.0", day=0, ecosystem="crane")

        # A1 affects heron libz < 2.0 (d1, d2, d3); A2 affects heron libz [2.0, 2.1) (d4); A3 affects crane libz < 2.0 (d5)
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "2.0"}], severity=90, day=0, ecosystem="heron")
        self.advisory("A2", "libz", [{"introduced": "2.0", "fixed": "2.1"}], severity=70, day=0, ecosystem="heron")
        self.advisory("A3", "libz", [{"introduced": None, "fixed": "2.0"}], severity=60, day=0, ecosystem="crane")

        for d in ("d1", "d2", "d3"):
            self.scan(d, [{"ecosystem": "heron", "package": "libz", "version": "1.0"}], day=0)
        self.scan("d4", [{"ecosystem": "heron", "package": "libz", "version": "2.0"}], day=0)
        self.scan("d5", [{"ecosystem": "crane", "package": "libz", "version": "1.0"}], day=0)

        # With slots=3, all 5 deployments can be upgraded (at most 3 slots: heron 2.0 or 2.1, plus crane 2.0)
        plan = self.plan(day=0, slots=3).json()["plan"]
        ups = plan["upgrades"]
        self.assertEqual({u["deployment_id"] for u in ups}, {"d1", "d2", "d3", "d4", "d5"})
        # Verify slot count <= 3 and at most 1 upgrade per (deployment, ecosystem, package)
        pairs = [(u["deployment_id"], u["ecosystem"], u["package"]) for u in ups]
        self.assertEqual(len(pairs), len(set(pairs)))
        slot_groups = {(u["ecosystem"], u["package"], u["version"]) for u in ups}
        self.assertLessEqual(len(slot_groups), 3)

        # With slots=1 on day 1 (scans unchanged), all 3 deployments of heron libz 1.0 -> 2.0 or 2.1 share 1 slot
        plan1 = self.plan(day=1, slots=1).json()["plan"]
        ups1 = plan1["upgrades"]
        self.assertGreaterEqual(len(ups1), 1)
        slot_groups1 = {(u["ecosystem"], u["package"], u["version"]) for u in ups1}
        self.assertEqual(len(slot_groups1), 1)
        # Every d1..d3 upgraded to the same version if heron libz was chosen (and if 2.1, d4 too)
        if next(iter(slot_groups1))[:2] == ("heron", "libz"):
            target_v = next(iter(slot_groups1))[2]
            if target_v == "2.0":
                self.assertEqual({u["deployment_id"] for u in ups1}, {"d1", "d2", "d3"})
            elif target_v == "2.1":
                self.assertEqual({u["deployment_id"] for u in ups1}, {"d1", "d2", "d3", "d4"})

    def test_s2_r48_r50_r51_plain_takes_own_slot_and_rule4_slot_count(self):
        """Each plain upgrade takes its own slot; rule 4 fills slots while closing upgrades remain."""
        self.assertEqual(self.s.reset(_multi_dep_reset()).status, 204)
        self.release("libp", "1.0.0", day=0, ecosystem="plain")
        self.release("libp", "1.1.0", day=0, ecosystem="plain")
        self.advisory("AP", "libp", [{"introduced": None, "fixed": "1.1.0"}],
                      severity=80, day=0, ecosystem="plain")
        for d in ("d1", "d2", "d3"):
            self.scan(d, [{"ecosystem": "plain", "package": "libp", "version": "1.0.0"}], day=0)

        # slots=2 for 3 plain deployments -> MUST make exactly 2 upgrades (2 slots), never 3
        plan2 = self.plan(day=0, slots=2).json()["plan"]
        self.assertEqual(len(plan2["upgrades"]), 2)
        self.assertTrue(all(u["ecosystem"] == "plain" and u["version"] == "1.1.0" for u in plan2["upgrades"]))

        # Now add 2 wren deployments sharing 1 slot; with slots=3, total slots used MUST be 3 (1 wren + 2 plain)
        self.release("libw", "1.0.0", day=1, ecosystem="wren")
        self.release("libw", "1.1.0", day=1, ecosystem="wren")
        self.advisory("AW", "libw", [{"introduced": None, "fixed": "1.1.0"}],
                      severity=95, day=1, ecosystem="wren")
        self.scan("d4", [{"ecosystem": "wren", "package": "libw", "version": "1.0.0"}], day=1)
        self.scan("d5", [{"ecosystem": "wren", "package": "libw", "version": "1.0.0"}], day=1)

        plan3 = self.plan(day=1, slots=3).json()["plan"]
        ups = plan3["upgrades"]
        plain_cost = sum(1 for u in ups if u["ecosystem"] == "plain")
        non_plain_cost = len({(u["ecosystem"], u["package"], u["version"]) for u in ups if u["ecosystem"] != "plain"})
        self.assertEqual(plain_cost + non_plain_cost, 3)
        # Rule 4: with 3 slots and 4 total slots available (3 plain + 1 wren), cannot leave a slot unused
        self.assertGreaterEqual(len(ups), 3)

    def test_s2_r53_r54_r55_r56_yank_endpoint_and_errors(self):
        """POST /yanks (feed) returns 200 with original release text; 409 unknown_release / already_yanked."""
        self.release("libz", "2.0", day=0, ecosystem="heron")
        self.release("libz", "1.0.0", day=0)  # plain

        # Yank heron using alternate spelling "2.0.0" -> returns released spelling "2.0"
        resp = self.yank("libz", "2.0.0", day=9, ecosystem="heron")
        self.assertEqual(resp.json(), {
            "yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9},
        })

        # Already yanked (same or original spelling) -> 409 already_yanked
        self.err(self.s.post("/yanks", {
            "ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9,
        }, token=sp.FEED), 409, "already_yanked")
        self.err(self.s.post("/yanks", {
            "ecosystem": "heron", "package": "libz", "version": "0!2.0.0", "day": 9,
        }, token=sp.FEED), 409, "already_yanked")

        # Unknown release -> 409 unknown_release
        self.err(self.s.post("/yanks", {
            "ecosystem": "heron", "package": "libz", "version": "9.9", "day": 9,
        }, token=sp.FEED), 409, "unknown_release")

        # Optional ecosystem defaults to plain
        y_plain = self.yank("libz", "1.0.0", day=9).json()["yank"]
        self.assertEqual(y_plain, {"ecosystem": "plain", "package": "libz", "version": "1.0.0", "day": 9})

        # Auth & validation
        self.err(self.s.post("/yanks", {"package": "libz", "version": "1.0.0", "day": 9}, token=None),
                 401, "unauthenticated")
        for tok in (sp.OPS, sp.SCANNER, sp.TEAM1):
            self.err(self.s.post("/yanks", {"package": "libz", "version": "1.0.0", "day": 9}, token=tok),
                     403, "forbidden")
        self.err(self.s.post("/yanks", {
            "package": "libz", "version": "1.0.0", "day": 9, "extra": 1,
        }, token=sp.FEED), 422, "validation_failed")

    def test_s2_r57_yank_idempotency_and_stale_time(self):
        """POST /yanks requires Idempotency-Key, replays before stale_time, and rejects key reuse."""
        self.release("libz", "1.0.0", day=0, ecosystem="wren")
        # Missing key -> 422
        self.err(self.s.post("/yanks", {
            "ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 2,
        }, token=sp.FEED, key=None), 422, "validation_failed")

        k1 = sp.new_key()
        body = {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 2}
        first = self.s.post("/yanks", body, token=sp.FEED, key=k1)
        self.assertEqual(first.status, 200)
        # Advance day to 5, then replay with k1 -> still returns 200 (not 409 stale_time or already_yanked!)
        self.raise_day(5)
        replay = self.s.post("/yanks", body, token=sp.FEED, key=k1)
        self.assertEqual(replay.status, 200)
        self.assertEqual(replay.json(), first.json())

        # Same key with different body -> 409 idempotency_key_reuse
        self.err(self.s.post("/yanks", {
            "ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 5,
        }, token=sp.FEED, key=k1), 409, "idempotency_key_reuse")

        # Refusal is also replayed
        k_err = sp.new_key()
        bad_body = {"ecosystem": "wren", "package": "libz", "version": "9.9.9", "day": 5}
        r1 = self.s.post("/yanks", bad_body, token=sp.FEED, key=k_err)
        self.err(r1, 409, "unknown_release")
        self.release("libz", "9.9.9", day=6, ecosystem="wren")
        r2 = self.s.post("/yanks", bad_body, token=sp.FEED, key=k_err)
        self.err(r2, 409, "unknown_release")

    def test_s2_r58_r89_yanked_release_never_planned_but_scan_allowed(self):
        """Plans never target a yanked release, while scans may still report a deployment running it."""
        self.release("libz", "1.0.0", day=0, ecosystem="wren")
        self.release("libz", "1.1.0", day=0, ecosystem="wren")
        self.release("libz", "1.2.0", day=0, ecosystem="wren")
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}],
                      severity=80, day=0, ecosystem="wren")
        self.scan("d1", [{"ecosystem": "wren", "package": "libz", "version": "1.0.0"}], day=0)
        # Yank 1.1.0 -> plan must skip 1.1.0 and pick 1.2.0
        self.yank("libz", "1.1.0", day=0, ecosystem="wren")
        plan0 = self.plan(day=0, slots=5).json()["plan"]
        self.assertEqual(
            [(u["deployment_id"], u["version"]) for u in plan0["upgrades"]],
            [("d1", "1.2.0")],
        )
        # Yank 1.2.0 as well -> no non-yanked closing version remains -> 0 upgrades
        self.yank("libz", "1.2.0", day=3, ecosystem="wren")
        plan3 = self.plan(day=3, slots=5).json()["plan"]
        self.assertEqual(plan3["upgrades"], [])
        # Scan may still report the yanked release 1.1.0 (R89)
        sc = self.scan("d1", [{"ecosystem": "wren", "package": "libz", "version": "1.1.0"}], day=3).json()
        self.assertEqual(sc["deployment"]["packages"][0]["version"], "1.1.0")

    def test_s2_r59_r60_r61_freeze_endpoint_and_validation(self):
        """POST /freezes (team own, ops any) returns 201; validates from >= day and until >= from; 404 unknown/other team."""
        # Team freezes own deployment
        f1 = self.freeze("d1", from_day=12, until_day=15, day=10, token=sp.TEAM1).json()
        self.assertEqual(f1, {"freeze": {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}})
        # Ops freezes any deployment, boundary from == day and until == from
        f2 = self.freeze("d2", from_day=10, until_day=10, day=10, token=sp.OPS).json()
        self.assertEqual(f2, {"freeze": {"deployment_id": "d2", "from": 10, "until": 10, "day": 10}})

        # Validation: from < day, until < from, extra field
        self.err(self.s.post("/freezes", {
            "deployment_id": "d1", "from": 9, "until": 12, "day": 10,
        }, token=sp.OPS), 422, "validation_failed")
        self.err(self.s.post("/freezes", {
            "deployment_id": "d1", "from": 15, "until": 14, "day": 10,
        }, token=sp.OPS), 422, "validation_failed")
        self.err(self.s.post("/freezes", {
            "deployment_id": "d1", "from": 12, "until": 15, "day": 10, "reason": "holiday",
        }, token=sp.OPS), 422, "validation_failed")

        # Unknown deployment or another team's deployment -> 404 not_found (R61)
        self.err(self.s.post("/freezes", {
            "deployment_id": "no-such-dep", "from": 12, "until": 15, "day": 10,
        }, token=sp.OPS), 404, "not_found")
        self.err(self.s.post("/freezes", {
            "deployment_id": "d2", "from": 12, "until": 15, "day": 10,
        }, token=sp.TEAM1), 404, "not_found")

        # Auth: unauthenticated 401; feed/scanner 403; stale_time 409
        self.err(self.s.post("/freezes", {
            "deployment_id": "d1", "from": 12, "until": 15, "day": 10,
        }, token=None), 401, "unauthenticated")
        for tok in (sp.FEED, sp.SCANNER):
            self.err(self.s.post("/freezes", {
                "deployment_id": "d1", "from": 12, "until": 15, "day": 10,
            }, token=tok), 403, "forbidden")
        self.err(self.s.post("/freezes", {
            "deployment_id": "d1", "from": 10, "until": 12, "day": 9,
        }, token=sp.OPS), 409, "stale_time")

    def test_s2_r62_freeze_idempotency(self):
        """POST /freezes requires Idempotency-Key, replays before stale_time, and rejects key reuse."""
        self.err(self.s.post("/freezes", {
            "deployment_id": "d1", "from": 5, "until": 6, "day": 1,
        }, token=sp.TEAM1, key=None), 422, "validation_failed")

        k1 = sp.new_key()
        body = {"deployment_id": "d1", "from": 5, "until": 6, "day": 1}
        first = self.s.post("/freezes", body, token=sp.TEAM1, key=k1)
        self.assertEqual(first.status, 201)
        self.raise_day(10)
        replay = self.s.post("/freezes", body, token=sp.TEAM1, key=k1)
        self.assertEqual(replay.status, 201)
        self.assertEqual(replay.json(), first.json())

        self.err(self.s.post("/freezes", {
            "deployment_id": "d1", "from": 10, "until": 11, "day": 10,
        }, token=sp.TEAM1, key=k1), 409, "idempotency_key_reuse")

    def test_s2_r63_r64_freeze_blocks_plan_during_range_only(self):
        """A deployment is frozen for every day in [from, until] of each of its freezes; no plan upgrades it then."""
        self.assertEqual(self.s.reset(_multi_dep_reset()).status, 204)
        self.release("libz", "1.0.0", day=0, ecosystem="plain")
        self.release("libz", "1.1.0", day=0, ecosystem="plain")
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "1.1.0"}],
                      severity=80, day=0, ecosystem="plain")
        self.scan("d1", [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], day=0)
        self.scan("d2", [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], day=0)

        # Two freezes on d1: [2, 3] and [5, 5]
        self.freeze("d1", from_day=2, until_day=3, day=0, token=sp.TEAM1)
        self.freeze("d1", from_day=5, until_day=5, day=0, token=sp.OPS)

        # Day 1 (not frozen): both d1 and d2 planned
        p1 = {u["deployment_id"] for u in self.plan(day=1, slots=5).json()["plan"]["upgrades"]}
        self.assertEqual(p1, {"d1", "d2"})
        # Day 2 and 3 (frozen): only d2 planned
        for d in (2, 3):
            pd = {u["deployment_id"] for u in self.plan(day=d, slots=5).json()["plan"]["upgrades"]}
            self.assertEqual(pd, {"d2"}, f"day {d} should freeze d1")
        # Day 4 (gap between freezes): both planned
        p4 = {u["deployment_id"] for u in self.plan(day=4, slots=5).json()["plan"]["upgrades"]}
        self.assertEqual(p4, {"d1", "d2"})
        # Day 5 (second freeze): only d2 planned
        p5 = {u["deployment_id"] for u in self.plan(day=5, slots=5).json()["plan"]["upgrades"]}
        self.assertEqual(p5, {"d2"})
        # Day 6 (after freezes): both planned
        p6 = {u["deployment_id"] for u in self.plan(day=6, slots=5).json()["plan"]["upgrades"]}
        self.assertEqual(p6, {"d1", "d2"})

    def test_s2_r84_r85_plan_policy_respects_slots_yanks_freezes_and_continues_walk(self):
        """With 1 slot, frozen/yanked targets are skipped and free shared-slot upgrades are still included."""
        self.assertEqual(self.s.reset(_multi_dep_reset()).status, 204)
        # d1 frozen on day 0 with highest criticality/severity; d2 and d3 run heron libz 1.0 (alt spelling 1.0.0);
        # d4 runs plain libp 1.0.0 (lower weight than d2, higher than d3).
        # With slots=1: once heron libz -> 2.0 is picked, plain libp (would take 2nd slot) cannot fit,
        # but d3 upgrading heron libz -> 2.0 shares the 1st slot and MUST be included (rule 4 / R85).
        self.release("libz", "1.0", day=0, ecosystem="heron")
        self.release("libz", "1.5", day=0, ecosystem="heron")
        self.release("libz", "2.0", day=0, ecosystem="heron")
        self.release("libp", "1.0.0", day=0, ecosystem="plain")
        self.release("libp", "2.0.0", day=0, ecosystem="plain")

        self.yank("libz", "1.5", day=0, ecosystem="heron")
        self.freeze("d1", from_day=0, until_day=0, day=0, token=sp.OPS)

        self.advisory("AH", "libz", [{"introduced": None, "fixed": "1.5"}], severity=90, day=0, ecosystem="heron")
        self.advisory("AP", "libp", [{"introduced": None, "fixed": "2.0.0"}], severity=50, day=0, ecosystem="plain")

        self.scan("d1", [{"ecosystem": "heron", "package": "libz", "version": "1.0.0"}], day=0)
        self.scan("d2", [{"ecosystem": "heron", "package": "libz", "version": "1.0.0"}], day=0)
        self.scan("d3", [{"ecosystem": "heron", "package": "libz", "version": "0!1.0"}], day=0)
        self.scan("d4", [{"ecosystem": "plain", "package": "libp", "version": "1.0.0"}], day=0)

        plan = self.plan(day=0, slots=1).json()["plan"]
        ups = plan["upgrades"]
        # d1 is frozen so never present; 1.5 is yanked so never present
        self.assertNotIn("d1", {u["deployment_id"] for u in ups})
        self.assertTrue(all(u["version"] != "1.5" for u in ups))
        # Must use exactly 1 slot and satisfy rule 4
        plain_cost = sum(1 for u in ups if u["ecosystem"] == "plain")
        non_plain_cost = len({(u["ecosystem"], u["package"], u["version"]) for u in ups if u["ecosystem"] != "plain"})
        self.assertEqual(plain_cost + non_plain_cost, 1)
        if non_plain_cost == 1:
            # Both d2 and d3 share the slot and use the released version spelling "2.0"
            self.assertEqual(
                sorted((u["deployment_id"], u["ecosystem"], u["package"], u["version"]) for u in ups),
                [("d2", "heron", "libz", "2.0"), ("d3", "heron", "libz", "2.0")],
            )

    def test_s2_r49_r50_r51_r58_r64_randomized_slots_rules(self):
        """Over 250 generated worlds every plan obeys rules 3 and 4 counted in slots (own oracle)."""
        rng = random.Random(20260807)
        deps = ["d1", "d2", "d3", "d4"]
        pkgs = [("heron", "libz"), ("crane", "libz"), ("plain", "libz"), ("heron", "libq")]
        base = [(1, 0), (1, 1), (2, 0), (3, 0)]

        def text(eco, v):
            return f"{v[0]}.{v[1]}.0" if eco == "plain" else f"{v[0]}.{v[1]}"

        def inside(v, ranges):
            for lo, hi in ranges:
                if (lo is None or v >= lo) and (hi is None or v < hi):
                    return True
            return False

        for case in range(250):
            windows = {d: sorted(rng.sample(range(7), rng.randint(1, 7))) for d in deps}
            self.assertEqual(self.s.reset({
                "teams": [{"team_id": "t1", "token": sp.TEAM1}],
                "deployments": [{"deployment_id": d, "team_id": "t1", "criticality": rng.randint(1, 5),
                                 "windows": windows[d]} for d in deps],
                "feed_token": sp.FEED, "scanner_token": sp.SCANNER, "ops_token": sp.OPS,
            }).status, 204)
            released = {}
            yanked = set()
            for eco, name in pkgs:
                vs = sorted(rng.sample(base, rng.randint(1, 4)))
                released[(eco, name)] = vs
                for v in vs:
                    self.release(name, text(eco, v), day=0, ecosystem=eco)
                for v in vs:
                    if rng.random() < 0.2:
                        self.yank(name, text(eco, v), day=0, ecosystem=eco)
                        yanked.add((eco, name, v))
            advs = []
            for i, (eco, name) in enumerate(pkgs):
                if rng.random() < 0.9:
                    vs = released[(eco, name)]
                    lo = rng.choice([None] + vs)
                    hi = rng.choice([None] + vs + [(9, 0)])
                    if lo is not None and hi is not None and not lo < hi:
                        lo, hi = None, hi
                    rngs = [(lo, hi)]
                    body = [{"introduced": None if lo is None else text(eco, lo),
                             "fixed": None if hi is None else text(eco, hi)}]
                    self.advisory(f"A{i}", name, body, severity=rng.randint(0, 100), day=0, ecosystem=eco)
                    advs.append((eco, name, rngs))
            running = {}
            for d in deps:
                entries = []
                for eco, name in pkgs:
                    if rng.random() < 0.7:
                        v = rng.choice(released[(eco, name)])
                        running[(d, eco, name)] = v
                        entries.append({"ecosystem": eco, "package": name, "version": text(eco, v)})
                self.scan(d, entries, day=0)
            frozen = {}
            for d in deps:
                if rng.random() < 0.3:
                    a = rng.randint(0, 8)
                    b = a + rng.randint(0, 3)
                    self.freeze(d, from_day=a, until_day=b, day=0)
                    frozen[d] = (a, b)
            day = rng.randint(0, 8)
            slots = rng.choice([0, 1, 2, 3, 4, 8])
            ups = self.plan(day=day, slots=slots).json()["plan"]["upgrades"]

            def usable(d):
                if day % 7 not in windows[d]:
                    return False
                return not (d in frozen and frozen[d][0] <= day <= frozen[d][1])

            def parse(eco, t):
                a, b = t.split(".")[:2]
                return (int(a), int(b))

            keys = [(u["deployment_id"], u["ecosystem"], u["package"]) for u in ups]
            self.assertEqual(len(keys), len(set(keys)), f"case {case}")
            for u in ups:
                d, eco, name = u["deployment_id"], u["ecosystem"], u["package"]
                v = parse(eco, u["version"])
                self.assertTrue(usable(d), f"case {case}: {d} not usable on day {day}")
                self.assertIn((d, eco, name), running, f"case {case}")
                self.assertGreater(v, running[(d, eco, name)], f"case {case}")
                self.assertIn(v, released[(eco, name)], f"case {case}")
                self.assertNotIn((eco, name, v), yanked, f"case {case}: yanked")
                self.assertEqual(u["version"], text(eco, v), f"case {case}: spelling")
            taken = sum(1 for u in ups if u["ecosystem"] == "plain") + len(
                {(u["ecosystem"], u["package"], u["version"]) for u in ups if u["ecosystem"] != "plain"})
            self.assertLessEqual(taken, slots, f"case {case}: {ups}")
            if taken < slots:
                for (d, eco, name), run_v in running.items():
                    if (d, eco, name) in set(keys) or not usable(d):
                        continue
                    for a_eco, a_name, a_rngs in advs:
                        if (a_eco, a_name) != (eco, name) or not inside(run_v, a_rngs):
                            continue
                        for v in released[(eco, name)]:
                            self.assertFalse(
                                v > run_v and (eco, name, v) not in yanked and not inside(v, a_rngs),
                                f"case {case}: rule 4 broken, {d} {eco} {name} could go {v}; plan {ups}")
