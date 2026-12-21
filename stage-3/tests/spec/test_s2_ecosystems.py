"""Spec-derived Stage 2 tests: Ecosystems and Stage 1 continuity (R1-R13, R86, R91)."""
from __future__ import annotations

import spec_support as sp


class EcosystemsSpecTest(sp.SpecTest):

    def test_s2_r1_r2_r3_r4_ecosystems_four_supported(self):
        """All four ecosystems (plain, wren, heron, crane) work across releases, advisories, scans, plans."""
        samples = [
            ("plain", "libp", "1.0.0", "1.1.0"),
            ("wren", "libw", "1.0.0-rc.1", "1.0.0"),
            ("heron", "libh", "2.0", "1!0.1"),
            ("crane", "libc", "1.0~rc1-1", "1.0-1"),
        ]
        for idx, (eco, pkg, old_v, new_v) in enumerate(samples):
            self.release(pkg, old_v, day=0, ecosystem=eco)
            self.release(pkg, new_v, day=0, ecosystem=eco)
            self.advisory(
                f"A{idx + 1}", pkg,
                ranges=[{"introduced": None, "fixed": new_v}],
                severity=50 + idx * 10, likelihood=100, day=0, ecosystem=eco,
            )
        self.scan("d1", [
            {"ecosystem": eco, "package": pkg, "version": old_v}
            for eco, pkg, old_v, _ in samples
        ], day=0)
        exps = self.exposure_list()
        self.assertEqual(len(exps), 4)
        self.assertEqual({e["ecosystem"] for e in exps}, {"plain", "wren", "heron", "crane"})
        plan = self.plan(day=0, slots=10).json()["plan"]
        self.assertEqual(len(plan["upgrades"]), 4)
        by_eco = {u["ecosystem"]: u for u in plan["upgrades"]}
        for eco, pkg, _, new_v in samples:
            self.assertEqual(by_eco[eco]["package"], pkg)
            self.assertEqual(by_eco[eco]["version"], new_v)

    def test_s2_r5_r86_r9_same_package_name_different_ecosystems(self):
        """A package is (ecosystem, name); libz in wren and crane are distinct and a deployment may run both."""
        self.release("libz", "1.0.0", day=0, ecosystem="wren")
        self.release("libz", "1.1.0", day=0, ecosystem="wren")
        self.release("libz", "1.0-1", day=0, ecosystem="crane")
        self.release("libz", "1.0-2", day=0, ecosystem="crane")
        # Advisory only on wren/libz must not expose crane/libz
        self.advisory(
            "A-WREN", "libz",
            ranges=[{"introduced": None, "fixed": "1.1.0"}],
            severity=75, likelihood=200, day=0, ecosystem="wren",
        )
        # Deployment runs both wren/libz and crane/libz simultaneously (R86)
        self.scan("d1", [
            {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
            {"ecosystem": "crane", "package": "libz", "version": "1.0-1"},
        ], day=0)
        dep = self.deployment("d1")
        self.assertEqual(len(dep["packages"]), 2)
        self.assertEqual(
            [(p["ecosystem"], p["package"], p["version"]) for p in dep["packages"]],
            [("crane", "libz", "1.0-1"), ("wren", "libz", "1.0.0")],
        )
        exps = self.exposure_list()
        self.assertEqual(len(exps), 1)
        self.assertEqual(exps[0]["ecosystem"], "wren")
        self.assertEqual(exps[0]["advisory_id"], "A-WREN")

        # Duplicate (ecosystem, package) in one scan is still 422 (R9 + §8)
        dup = self.s.post("/deployments/d1/scans", {
            "day": 1,
            "packages": [
                {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
                {"ecosystem": "wren", "package": "libz", "version": "1.1.0"},
            ],
        }, token=sp.SCANNER)
        self.err(dup, 422, "validation_failed")

        # Plan upgrades only wren/libz, leaving crane/libz untouched
        plan = self.plan(day=0, slots=5).json()["plan"]
        ups = [(u["deployment_id"], u["ecosystem"], u["package"], u["version"]) for u in plan["upgrades"]]
        self.assertIn(("d1", "wren", "libz", "1.1.0"), ups)
        self.assertEqual(len(ups), len(set(u[:3] for u in ups)))
        for u in ups:
            self.assertIn(u, [("d1", "wren", "libz", "1.1.0"), ("d1", "crane", "libz", "1.0-2")])

    def test_s2_r6_r7_r8_optional_ecosystem_defaults_plain_and_rejects_unknown(self):
        """Omitting ecosystem defaults to plain; any unknown ecosystem is 422 validation_failed."""
        # Omitted ecosystem on release, advisory, scan, yank -> plain
        rel = self.release("libz", "1.0.0", day=0).json()["release"]
        self.assertEqual(rel["ecosystem"], "plain")
        self.release("libz", "1.2.0", day=0)
        # Re-releasing with explicit ecosystem="plain" is 409 already_released
        dup_rel = self.s.post("/releases", {
            "ecosystem": "plain", "package": "libz", "version": "1.0.0", "day": 0,
        }, token=sp.FEED)
        self.err(dup_rel, 409, "already_released")

        adv = self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}], day=0).json()["advisory"]
        self.assertEqual(adv["ecosystem"], "plain")

        sc = self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0).json()["deployment"]
        self.assertEqual(sc["packages"][0]["ecosystem"], "plain")

        yk = self.yank("libz", "1.2.0", day=0).json()["yank"]
        self.assertEqual(yk["ecosystem"], "plain")

        # Invalid ecosystems rejected with 422 on all endpoints accepting ecosystem
        for bad in ("pip", "npm", "PLAIN", "Wren", "", 123, None):
            r = self.s.post("/releases", {
                "ecosystem": bad, "package": "libx", "version": "1.0.0", "day": 1,
            }, token=sp.FEED)
            self.err(r, 422, "validation_failed")

            a = self.s.post("/advisories", {
                "advisory_id": f"BAD-{bad}", "ecosystem": bad, "package": "libx",
                "ranges": [{"introduced": None, "fixed": "1.0.0"}],
                "severity": 50, "likelihood": 10, "day": 1,
            }, token=sp.FEED)
            self.err(a, 422, "validation_failed")

            sc_bad = self.s.post("/deployments/d1/scans", {
                "day": 1,
                "packages": [{"ecosystem": bad, "package": "libx", "version": "1.0.0"}],
            }, token=sp.SCANNER)
            self.err(sc_bad, 422, "validation_failed")

            y_bad = self.s.post("/yanks", {
                "ecosystem": bad, "package": "libz", "version": "1.0.0", "day": 1,
            }, token=sp.FEED)
            self.err(y_bad, 422, "validation_failed")

    def test_s2_r10_r11_records_include_ecosystem_beside_package(self):
        """Release, advisory, deployment packages, exposures, plan upgrades, and yanks all include ecosystem."""
        rel = self.release("libz", "1.9", day=0, ecosystem="heron").json()["release"]
        self.assert_shape(rel, {"ecosystem": "heron", "package": "libz", "version": "1.9", "day": 0})
        self.release("libz", "2.0", day=0, ecosystem="heron")
        self.release("libz", "2.1", day=0, ecosystem="heron")

        adv_post = self.advisory(
            "A1", "libz", [{"introduced": None, "fixed": "2.0"}],
            severity=80, likelihood=50, day=0, ecosystem="heron",
        ).json()["advisory"]
        self.assert_shape(adv_post, {"advisory_id": "A1", "ecosystem": "heron", "package": "libz"})
        adv_get = self.advisory_get("A1")
        self.assert_shape(adv_get, {"advisory_id": "A1", "ecosystem": "heron", "package": "libz"})

        dep_scan = self.scan(
            "d1", [{"ecosystem": "heron", "package": "libz", "version": "1.9"}], day=0
        ).json()["deployment"]
        self.assert_shape(dep_scan["packages"], [{"ecosystem": "heron", "package": "libz", "version": "1.9"}])
        dep_get = self.deployment("d1")
        self.assert_shape(dep_get["packages"], [{"ecosystem": "heron", "package": "libz", "version": "1.9"}])

        exps = self.exposure_list()
        self.assertEqual(len(exps), 1)
        self.assert_shape(exps[0], {
            "deployment_id": "d1", "advisory_id": "A1",
            "ecosystem": "heron", "package": "libz", "version": "1.9",
        })

        plan = self.plan(day=0, slots=2).json()["plan"]
        self.assertEqual(len(plan["upgrades"]), 1)
        self.assertIn(plan["upgrades"][0]["version"], ("2.0", "2.1"))
        self.assert_shape(plan["upgrades"][0], {
            "deployment_id": "d1", "ecosystem": "heron", "package": "libz",
        })

        yk = self.yank("libz", "2.1", day=0, ecosystem="heron").json()["yank"]
        self.assert_shape(yk, {"ecosystem": "heron", "package": "libz", "version": "2.1", "day": 0})

    def test_s2_r12_deployment_packages_sorted_ecosystem_then_package(self):
        """Deployment packages are sorted by ecosystem string, then package name string."""
        pkgs = [
            ("wren", "alpha", "1.0.0"),
            ("plain", "zeta", "1.0.0"),
            ("crane", "beta", "1.0-1"),
            ("heron", "alpha", "1.0"),
            ("crane", "alpha", "1.0-1"),
            ("plain", "alpha", "1.0.0"),
            ("wren", "beta", "1.0.0"),
            ("heron", "beta", "1.0"),
        ]
        for eco, pkg, ver in pkgs:
            self.release(pkg, ver, day=0, ecosystem=eco)
        scan_resp = self.scan("d1", [
            {"ecosystem": eco, "package": pkg, "version": ver}
            for eco, pkg, ver in pkgs
        ], day=0).json()["deployment"]
        expected_order = sorted((eco, pkg) for eco, pkg, _ in pkgs)
        self.assertEqual([(p["ecosystem"], p["package"]) for p in scan_resp["packages"]], expected_order)
        dep = self.deployment("d1")
        self.assertEqual([(p["ecosystem"], p["package"]) for p in dep["packages"]], expected_order)

    def test_s2_r13_exposures_ecosystem_filter_and_validation(self):
        """GET /exposures?ecosystem=<eco> filters to that ecosystem and rejects unknown values with 422."""
        for idx, (eco, v_bad, v_fix) in enumerate([
            ("plain", "1.0.0", "1.1.0"),
            ("wren", "1.0.0", "1.1.0"),
            ("heron", "1.0", "2.0"),
            ("crane", "1.0-1", "1.0-2"),
        ]):
            self.release("libz", v_bad, day=0, ecosystem=eco)
            self.release("libz", v_fix, day=0, ecosystem=eco)
            self.advisory(
                f"A{idx + 1}", "libz", [{"introduced": None, "fixed": v_fix}],
                severity=60, day=0, ecosystem=eco,
            )
        self.scan("d1", [
            {"ecosystem": "plain", "package": "libz", "version": "1.0.0"},
            {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
            {"ecosystem": "heron", "package": "libz", "version": "1.0"},
            {"ecosystem": "crane", "package": "libz", "version": "1.0-1"},
        ], day=0)
        self.scan("d2", [
            {"ecosystem": "heron", "package": "libz", "version": "1.0"},
        ], day=0)

        # Unfiltered: 5 exposures
        self.assertEqual(len(self.exposure_list()), 5)
        # Filter each ecosystem
        heron_exps = self.exposure_list(query="ecosystem=heron")
        self.assertEqual([(e["deployment_id"], e["ecosystem"]) for e in heron_exps],
                         [("d1", "heron"), ("d2", "heron")])
        # Combine with deployment_id and team scoping
        t1_heron = self.exposure_list(token=sp.TEAM1, query="ecosystem=heron")
        self.assertEqual([e["deployment_id"] for e in t1_heron], ["d1"])
        d1_wren = self.exposure_list(query="deployment_id=d1&ecosystem=wren")
        self.assertEqual([(e["deployment_id"], e["ecosystem"]) for e in d1_wren], [("d1", "wren")])
        # Pagination with ecosystem filter
        p1 = self.exposures_page(ecosystem="heron", limit=1)
        self.assertTrue(p1["has_more"])
        self.assertEqual(len(p1["exposures"]), 1)
        p2 = self.exposures_page(ecosystem="heron", limit=1, after="d1/A3")
        self.assertFalse(p2["has_more"])
        self.assertEqual([e["deployment_id"] for e in p2["exposures"]], ["d2"])

        # Invalid ecosystem query values -> 422
        for bad_q in ("ecosystem=pip", "ecosystem=", "ecosystem=HERON", "ecosystem=plain&ecosystem=wren"):
            self.err(self.exposures(query=bad_q), 422, "validation_failed")

    def test_s2_r91_stage1_contract_regression(self):
        """Stage-1 rules (auth, team isolation, stale_time, changes, summary, kill-restart) hold in stage 2."""
        self.release("libz", "1.0", day=2, ecosystem="heron")
        self.release("libz", "2.0", day=2, ecosystem="heron")
        self.advisory("A1", "libz", [{"introduced": None, "fixed": "2.0"}],
                      severity=95, likelihood=500, day=2, ecosystem="heron")
        self.scan("d1", [{"ecosystem": "heron", "package": "libz", "version": "1.0"}], day=2)
        self.yank("libz", "2.0", day=3, ecosystem="heron")
        self.freeze("d1", from_day=5, until_day=6, day=3, token=sp.TEAM1)
        # Team isolation: t2 cannot see d1
        self.err(self.s.get("/deployments/d1", token=sp.TEAM2), 404, "not_found")
        # Stale time refused
        self.err(self.s.post("/yanks", {
            "ecosystem": "heron", "package": "libz", "version": "1.0", "day": 2,
        }, token=sp.FEED), 409, "stale_time")
        # Change criticality on day 4, check summary risk (crit 5 * sev 95 = 475)
        self.change("d1", day=4, criticality=5)
        summ = self.summary()
        self.assertEqual(summ, {
            "day": 4, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 475,
        })
        # State (ecosystems, yanks, freezes) survives SIGKILL restart when managed
        if self.s.managed:
            self.s.kill_restart()
            self.assertEqual(self.summary(), summ)
            # Yank still remembered after restart
            self.err(self.s.post("/yanks", {
                "ecosystem": "heron", "package": "libz", "version": "2.0", "day": 4,
            }, token=sp.FEED), 409, "already_yanked")
            # Freeze still remembered on day 5 (release non-yanked 3.0 first)
            self.release("libz", "3.0", day=5, ecosystem="heron")
            self.change("d1", day=5, windows=[0, 1, 2, 3, 4, 5, 6])
            plan5 = self.plan(day=5, slots=5).json()["plan"]
            self.assertEqual(plan5["upgrades"], [])
