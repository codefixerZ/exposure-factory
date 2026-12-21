from spec_support import FEED, OPS, SCANNER, TEAM1, TEAM2, SpecTest, new_key


class DeploymentsScansTests(SpecTest):
    def test_s1_r64_r67_scan_example_and_deployment_shape(self):
        self.release("libz", "1.0.0", day=0)
        r = self.s.post("/deployments/d1/scans",
                        {"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]},
                        token=SCANNER)
        self.assertEqual(r.status, 200)
        expected = {
            "deployment_id": "d1", "team_id": "t1", "criticality": 3,
            "windows": [0, 3],
            "packages": [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}],
            "last_scan_day": 4,
        }
        self.assertEqual(r.json(), {"deployment": expected})
        self.assertEqual(self.s.get("/deployments/d1", token=TEAM1).json(),
                         {"deployment": expected})
        self.assertEqual(self.s.get("/deployments/d1", token=OPS).json(),
                         {"deployment": expected})

    def test_s1_r65_duplicate_package_in_scan_is_422(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.1.0", day=0)
        self.release("liba", "1.0.0", day=0)
        for packages in (
            [{"package": "libz", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}],
            [{"package": "libz", "version": "1.0.0"}, {"package": "libz", "version": "1.1.0"}],
        ):
            self.err(self.s.post("/deployments/d1/scans",
                                 {"day": 0, "packages": packages}, token=SCANNER),
                     422, "validation_failed")
        dep = self.deployment("d1")
        self.assertEqual(dep["packages"], [])
        self.assertIsNone(dep["last_scan_day"])
        self.scan("d1", [{"package": "liba", "version": "1.0.0"},
                         {"package": "libz", "version": "1.0.0"}], day=0)

    def test_s1_r66_unknown_release_scan(self):
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 0, "packages": [{"package": "unreleased", "version": "1.0.0"}]},
                             token=SCANNER), 409, "unknown_release")
        self.release("libz", "1.0.0", day=0)
        self.release("liba", "1.0.0", day=0)
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 0, "packages": [{"package": "libz", "version": "1.0.1"}]},
                             token=SCANNER), 409, "unknown_release")
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 0, "packages": [{"package": "libz", "version": "2.0.0"}]},
                             token=SCANNER), 409, "unknown_release")
        # one valid and one unknown: nothing is applied
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=1)
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 2, "packages": [
                                 {"package": "liba", "version": "1.0.0"},
                                 {"package": "libz", "version": "9.9.9"}]},
                             token=SCANNER), 409, "unknown_release")
        dep = self.deployment("d1")
        self.assertEqual(dep["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
        self.assertEqual(dep["last_scan_day"], 1)

    def test_s1_r68_packages_response_order(self):
        for name in ("zeta", "alpha", "beta"):
            self.release(name, "1.0.0", day=0)
        r = self.scan("d1", [{"package": "zeta", "version": "1.0.0"},
                             {"package": "alpha", "version": "1.0.0"},
                             {"package": "beta", "version": "1.0.0"}], day=0)
        self.assertEqual([p["package"] for p in r.json()["deployment"]["packages"]],
                         ["alpha", "beta", "zeta"])

    def test_s1_r69_last_scan_day_null_before_first_scan(self):
        dep = self.deployment("d1")
        self.assertIsNone(dep["last_scan_day"])
        self.scan("d1", [], day=4)
        self.assertEqual(self.deployment("d1")["last_scan_day"], 4)

    def test_s1_r70_r71_change_example_and_validation(self):
        r = self.s.post("/deployments/d1/changes",
                        {"day": 20, "criticality": 5, "windows": [1, 4]}, token=OPS)
        self.assertEqual(r.status, 200)
        dep = r.json()["deployment"]
        self.assertEqual((dep["deployment_id"], dep["team_id"], dep["criticality"],
                          dep["windows"], dep["packages"], dep["last_scan_day"]),
                         ("d1", "t1", 5, [1, 4], [], None))
        self.assertEqual(self.s.post("/deployments/d1/changes",
                                     {"day": 21, "criticality": 2}, token=OPS).status, 200)
        self.assertEqual(self.s.post("/deployments/d1/changes",
                                     {"day": 22, "windows": [0, 2]}, token=OPS).status, 200)
        for body in (
            {"day": 23},
            {"criticality": 2},
            {"day": 23, "criticality": 2, "extra": 1},
            {"day": 23, "windows": []},
            {"day": 23, "windows": [0, 0]},
            {"day": 23, "windows": [7]},
            {"day": 23, "criticality": 0},
            {"day": 23, "criticality": 6},
            {"day": 23, "criticality": "2"},
            {"day": 23, "windows": "0"},
            {"criticality": 2, "windows": [0]},
            {"day": -1, "criticality": 2},
        ):
            self.err(self.s.post("/deployments/d1/changes", body, token=OPS),
                     422, "validation_failed")
        self.err(self.s.post("/deployments/missing/changes", {"day": 23, "criticality": 2},
                             token=OPS), 404, "not_found")
        self.err(self.s.post("/deployments/d1/changes", {"day": 23, "criticality": 2},
                             token=SCANNER), 403, "forbidden")

    def test_s1_r72_change_affects_record_weight_and_plan(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=50, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=4)
        self.assertEqual(self.summary()["risk"], 3 * 50)
        self.change("d1", day=10, criticality=5, windows=[1, 4])
        dep = self.deployment("d1")
        self.assertEqual((dep["criticality"], dep["windows"]), (5, [1, 4]))
        self.assertEqual(self.summary()["risk"], 5 * 50)
        # day 11 mod 7 = 4 is in the new windows, not in the old [0,3]
        p = self.plan(11, 5).json()["plan"]
        self.assertIn({"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.2.0"},
                      p["upgrades"])

    def test_s1_r73_change_keeps_open_exposure_fix_by(self):
        self.release("libz", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=50, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=4)
        exp = self.exposure_list()[0]
        self.assertEqual(exp["fix_by"], 94)
        self.change("d1", day=5, criticality=5, windows=[1, 4])
        exp = self.exposure_list()[0]
        self.assertEqual((exp["opened_day"], exp["fix_by"]), (4, 94))
        self.assertEqual(self.summary()["risk"], 5 * 50)

    def test_s1_r6_only_a_scan_changes_what_runs(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=50, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.change("d1", day=0, criticality=4, windows=[0, 3])
        self.plan(0, 5)
        self.release("zeta", "1.0.0", day=0)
        self.flag("A1", day=0)
        dep = self.deployment("d1")
        self.assertEqual(dep["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
        self.assertEqual(dep["last_scan_day"], 0)
        self.scan("d1", [{"package": "libz", "version": "1.2.0"}], day=1)
        dep = self.deployment("d1")
        self.assertEqual(dep["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.2.0"}])
        self.assertEqual(dep["last_scan_day"], 1)

    def test_s1_r77_exposure_version_follows_current_run(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.1.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=50, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=4)
        exp = self.exposure_list()[0]
        self.assertEqual((exp["version"], exp["opened_day"], exp["fix_by"]),
                         ("1.0.0", 4, 94))
        self.scan("d1", [{"package": "libz", "version": "1.1.0"}], day=5)
        exps = self.exposure_list()
        self.assertEqual(len(exps), 1)
        self.assertEqual((exps[0]["version"], exps[0]["opened_day"], exps[0]["fix_by"]),
                         ("1.1.0", 4, 94))

    def test_s1_r10_fix_by_set_at_open_and_never_changes(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.1.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=95, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=4)
        self.assertEqual(self.exposure_list()[0]["fix_by"], 11)
        self.scan("d1", [{"package": "libz", "version": "1.1.0"}], day=5)
        self.change("d1", day=6, criticality=5, windows=[1, 4])
        self.assertEqual(self.exposure_list()[0]["fix_by"], 11)
        self.scan("d1", [{"package": "libz", "version": "1.2.0"}], day=7)
        self.assertEqual(self.exposure_list(), [])

    def test_s1_r130_r131_r132_r133_scan_replaces_and_reopen(self):
        for package in ("liba", "libb", "libc"):
            self.release(package, "1.0.0", day=0)
        self.scan("d1", [{"package": "liba", "version": "1.0.0"},
                         {"package": "libb", "version": "1.0.0"}], day=0)
        dep = self.deployment("d1")
        self.assertEqual([p["package"] for p in dep["packages"]], ["liba", "libb"])
        self.assertEqual(dep["last_scan_day"], 0)
        # same list on day 1: scan still reports it; last_scan_day follows request
        self.scan("d1", [{"package": "liba", "version": "1.0.0"},
                         {"package": "libb", "version": "1.0.0"}], day=1)
        dep = self.deployment("d1")
        self.assertEqual(dep["last_scan_day"], 1)
        self.scan("d1", [{"package": "libc", "version": "1.0.0"}], day=2)
        dep = self.deployment("d1")
        self.assertEqual(dep["packages"], [{"ecosystem": "plain", "package": "libc", "version": "1.0.0"}])
        # empty scan means runs nothing
        self.scan("d1", [], day=3)
        self.assertEqual(self.deployment("d1")["packages"], [])
        # exposure closes and later reopens as a new exposure
        self.release("libz", "1.0.0", day=3)
        self.release("libz", "1.2.0", day=3)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=75, day=3)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=4)
        exp = self.exposure_list()[0]
        self.assertEqual((exp["opened_day"], exp["fix_by"]), (4, 34))
        self.scan("d1", [{"package": "libz", "version": "1.2.0"}], day=5)
        self.assertEqual(self.exposure_list(), [])
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=6)
        exp = self.exposure_list()[0]
        self.assertEqual((exp["opened_day"], exp["fix_by"]), (6, 36))
        # an upgrade reported by the scanner (team's own deploy) changes runs
        self.scan("d1", [{"package": "libz", "version": "1.2.0"}], day=7)
        self.assertEqual(self.exposure_list(), [])

    def test_s1_r16_r114_concurrent_scans_and_writes_not_lost(self):
        import threading
        for i in range(20):
            self.release("libz", f"1.0.{i}", day=0)
        errors = []
        lock = threading.Lock()

        def scan_one(i):
            try:
                resp = self.s.post("/deployments/d1/scans",
                                   {"day": 0, "packages": [{"package": "libz", "version": f"1.0.{i}"}]},
                                   token=SCANNER, key=new_key())
                with lock:
                    errors.append(resp.status)
            except Exception as exc:
                with lock:
                    errors.append(repr(exc))

        threads = [threading.Thread(target=scan_one, args=(i,)) for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)
        self.assertEqual(errors, [200] * 20)
        self.assertEqual(len(self.deployment("d1")["packages"]), 1)
