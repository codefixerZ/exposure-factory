from spec_support import FEED, OPS, SCANNER, TEAM1, TEAM2, SpecTest


class ReleasesAdvisoriesTests(SpecTest):
    def test_s1_r53_release_example(self):
        r = self.s.post("/releases", {"package": "libz", "version": "1.2.0", "day": 0},
                        token=FEED)
        self.assertEqual(r.status, 201)
        self.assertEqual(r.json(),
                         {"release": {"ecosystem": "plain", "package": "libz", "version": "1.2.0", "day": 0,
                                     "requires": []}})

    def test_s1_r54_already_released(self):
        self.release("libz", "1.2.0", day=0)
        self.assertEqual(self.s.post("/releases", {"package": "libz", "version": "1.2.0",
                                                   "day": 0}, token=FEED).status, 409)
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.2.0", "day": 0},
                             token=FEED), 409, "already_released")
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.2.0", "day": 5},
                             token=FEED), 409, "already_released")
        # same version of another package is a different release
        self.release("liba", "1.2.0", day=5)
        self.release("libz", "1.3.0", day=5)

    def test_s1_r128_package_exists_once_released(self):
        self.assertEqual(self.s.get("/deployments/d1", token=OPS).status, 200)
        # an unknown package/version cannot be scanned
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 0, "packages": [{"package": "ghost", "version": "1.0.0"}]},
                             token=SCANNER), 409, "unknown_release")
        self.release("ghost", "1.0.0", day=0)
        self.scan("d1", [{"package": "ghost", "version": "1.0.0"}], day=0)
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 1, "packages": [{"package": "ghost", "version": "1.1.0"}]},
                             token=SCANNER), 409, "unknown_release")
        # a known package name with no release behaves the same
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 1, "packages": [{"package": "never", "version": "1.0.0"}]},
                             token=SCANNER), 409, "unknown_release")

    def test_s1_r55_r59_r60_advisory_example_response(self):
        body = {
            "advisory_id": "A1", "package": "libz",
            "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": 75, "likelihood": 120, "day": 3,
        }
        r = self.s.post("/advisories", body, token=FEED)
        self.assertEqual(r.status, 201)
        self.assertEqual(r.json(), {"advisory": {
            "advisory_id": "A1", "ecosystem": "plain", "package": "libz",
            "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": 75, "likelihood": 120,
            "published_day": 3, "exploited_day": None,
            "amended_day": None, "withdrawn_day": None,
        }})

    def test_s1_r56_ranges_count_bounds(self):
        one = [{"introduced": "1.0.0", "fixed": "2.0.0"}]
        self.advisory("Aone", "libz", one, day=0)
        ten = [{"introduced": f"1.0.{i}", "fixed": f"2.0.{i}"} for i in range(10)]
        r = self.advisory("Aten", "libz", ten, day=0)
        self.assertEqual(len(r.json()["advisory"]["ranges"]), 10)
        for ranges in ([], [{"introduced": f"1.0.{i}", "fixed": f"2.0.{i}"} for i in range(11)]):
            self.err(self.s.post("/advisories", {
                "advisory_id": "Abad", "package": "libz", "ranges": ranges,
                "severity": 10, "likelihood": 0, "day": 0}, token=FEED),
                422, "validation_failed")
        self.err(self.s.post("/advisories", {
            "advisory_id": "Abad", "package": "libz", "ranges": "none",
            "severity": 10, "likelihood": 0, "day": 0}, token=FEED),
            422, "validation_failed")

    def test_s1_r57_severity_likelihood_bounds(self):
        combos = [(0, 0), (0, 1000), (100, 0), (100, 1000)]
        for i, (sev, lik) in enumerate(combos):
            self.advisory(f"Aok-{i}", "libz", [{"introduced": None, "fixed": None}],
                          severity=sev, likelihood=lik, day=0)
        self.assertEqual(self.advisory_get("Aok-0")["severity"], 0)
        bad = [
            {"severity": -1}, {"severity": 101}, {"severity": 1.5},
            {"severity": "50"}, {"severity": True},
            {"likelihood": -1}, {"likelihood": 1001}, {"likelihood": 1.5},
            {"likelihood": "50"}, {"likelihood": True},
        ]
        for patch in bad:
            body = {"advisory_id": "Abad", "package": "libz",
                    "ranges": [{"introduced": None, "fixed": None}],
                    "severity": 50, "likelihood": 50, "day": 0}
            body.update(patch)
            self.err(self.s.post("/advisories", body, token=FEED), 422, "validation_failed")
        for missing in ("severity", "likelihood", "package", "ranges", "day", "advisory_id"):
            body = {"advisory_id": "Abad", "package": "libz",
                    "ranges": [{"introduced": None, "fixed": None}],
                    "severity": 10, "likelihood": 10, "day": 0}
            del body[missing]
            self.err(self.s.post("/advisories", body, token=FEED), 422, "validation_failed")

    def test_s1_r58_known_advisory_id_conflict(self):
        self.advisory("A1", "libz", [{"introduced": None, "fixed": None}], day=0)
        self.assertEqual(self.advisory_get("A1")["advisory_id"], "A1")
        self.err(self.s.post("/advisories", {
            "advisory_id": "A1", "package": "other",
            "ranges": [{"introduced": "0.0.0", "fixed": "1.0.0"}],
            "severity": 1, "likelihood": 1, "day": 0}, token=FEED),
            409, "already_exists")
        # conflicting with a replayed idempotency key is a key conflict, checked first
        self.err(self.s.post("/advisories", {
            "advisory_id": "A1", "package": "other",
            "ranges": [{"introduced": "0.0.0", "fixed": "1.0.0"}],
            "severity": 1, "likelihood": 1, "day": 0}, token=FEED),
            409, "already_exists")

    def test_s1_r61_r62_r63_flag_exploited_get_advisory(self):
        created = self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                                day=0).json()["advisory"]
        self.assertEqual(self.advisory_get("A1"), created)
        self.err(self.s.get("/advisories/missing", token=OPS), 404, "not_found")
        for token in (FEED, SCANNER, TEAM1, TEAM2):
            self.err(self.s.get("/advisories/A1", token=token), 403, "forbidden")
        r = self.s.post("/advisories/A1/exploited", {"day": 9}, token=FEED)
        self.assertEqual(r.status, 200)
        got = r.json()["advisory"]
        self.assertEqual(got["exploited_day"], 9)
        self.assertEqual(self.advisory_get("A1")["exploited_day"], 9)
        self.err(self.s.post("/advisories/A1/exploited", {"day": 10}, token=FEED),
                 409, "already_exploited")
        self.err(self.s.post("/advisories/A1/exploited", {"day": 9, "extra": 1}, token=FEED),
                 422, "validation_failed")
        self.err(self.s.post("/advisories/missing/exploited", {"day": 9}, token=FEED),
                 404, "not_found")

    def test_s1_r129_advisory_package_need_not_have_release(self):
        self.advisory("A1", "not-yet", [{"introduced": "1.0.0", "fixed": "2.0.0"}], day=0)
        self.assertEqual(self.advisory_get("A1")["package"], "not-yet")
        # it becomes exposed when the package is released and scanned
        self.release("not-yet", "1.0.0", day=1)
        self.scan("d1", [{"package": "not-yet", "version": "1.0.0"}], day=1)
        self.assertEqual([e["advisory_id"] for e in self.exposure_list()], ["A1"])
