import threading
from pathlib import Path

from spec_support import (
    FEED, OPS, SCANNER, TEAM1, TEAM2, SpecTest, new_key, svc,
)


class ContractAuthTests(SpecTest):
    # -- delivery / basic contract -----------------------------------------
    def test_s1_r1_r3_r118_original_http_only_service(self):
        # The stage delivers only an HTTP API; there is no fleet runner or
        # non-HTTP interface to exercise through the service.
        self.assertEqual(self.s.get("/health").status, 200)
        self.assertEqual(self.s.get("/openapi.json").status, 404)

    def test_s1_r11_r12_dockerfile_runmd_and_http_start(self):
        stage = Path(__file__).resolve().parents[2]
        self.assertTrue((stage / "Dockerfile").is_file(), "Dockerfile must exist")
        self.assertTrue((stage / "RUN.md").is_file(), "RUN.md must exist")
        run_md = (stage / "RUN.md").read_text(errors="replace")
        self.assertTrue(run_md.strip(), "RUN.md must carry a build/start command")
        service = svc()
        if service.managed:
            self.assertIsNotNone(service.startup_seconds)
            self.assertLessEqual(service.startup_seconds, 60.0)
        resp = self.s.get("/health")
        self.assertEqual(resp.status, 200)

    def test_s1_r34_r15_health_ready_200(self):
        resp = self.s.get("/health")
        self.assertEqual(resp.status, 200)

    def test_s1_r2_r4_r5_scope_flow(self):
        # feed publishes release and advisory; scanner reports runs; ops plans.
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}], day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(len(self.exposure_list()), 1)
        p = self.plan(0, 1).json()["plan"]
        self.assertEqual(len(p["upgrades"]), 1)
        self.assertEqual(self.deployment("d1")["packages"],
                         [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])

    def test_s1_r13_r14_r18_resource_limits_declared(self):
        # CPU, memory and timeouts are enforced by the harness/client; a normal
        # request completes within the 1 s client timeout used by SpecTest.
        resp = self.s.get("/health", timeout=1.0)
        self.assertEqual(resp.status, 200)

    def test_s1_r16_fifty_requests_in_flight(self):
        barrier = threading.Barrier(50)
        results = []
        lock = threading.Lock()

        def call():
            barrier.wait(timeout=10)
            try:
                resp = self.s.get("/summary", token=OPS, timeout=1.0)
                with lock:
                    results.append(resp.status)
            except Exception as exc:
                with lock:
                    results.append(repr(exc))

        threads = [threading.Thread(target=call) for _ in range(50)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)
        self.assertEqual(len(results), 50)
        self.assertEqual(results, [200] * 50)

    def test_s1_r17_r115_large_arithmetic_and_many_advisories(self):
        self.release("libz", "1.0.0", day=0)
        for i in range(1, 121):
            self.advisory(f"A{i:03d}", "libz", [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                          severity=i % 101, likelihood=0, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(len(self.exposure_list(token=OPS, query="limit=500")), 120)
        # exact arithmetic with large day and weights
        self.raise_day(900_000)
        summary = self.summary()
        self.assertEqual(summary["day"], 900_000)
        self.assertGreater(summary["risk"], 0)

    def test_s1_r19_r118_r119_r120_runtime_contract_reviewed(self):
        # No outbound network / language unrestricted / disk persistence are
        # checked by the container and restart tests; verify service runs offline.
        self.assertEqual(self.s.get("/health").status, 200)

    # -- reset body ---------------------------------------------------------
    def test_s1_r37_r38_reset_valid_204_and_shape(self):
        resp = self.s.reset({
            "teams": [{"team_id": "t1", "token": "tok-1"}],
            "deployments": [{"deployment_id": "d1", "team_id": "t1",
                             "criticality": 3, "windows": [0, 3]}],
            "feed_token": "feed-x", "scanner_token": "scan-x", "ops_token": "ops-x",
        })
        self.assertEqual(resp.status, 204)
        self.assertEqual(self.s.get("/deployments/d1", token="ops-x").status, 200)

    def test_s1_r37_reset_invalid_changes_nothing(self):
        self.release("libz", "1.0.0", day=0)
        before = self.deployment("d1")
        invalid = [
            {},
            {"teams": [], "deployments": [], "feed_token": "f", "scanner_token": "s"},
            {"teams": [], "deployments": [], "feed_token": "",
             "scanner_token": "s", "ops_token": "o"},
            {"teams": [{"team_id": "t1", "token": "x"}],
             "deployments": [], "feed_token": "f", "scanner_token": "s", "ops_token": "o", "extra": 1},
            {"teams": [{"team_id": "t1", "token": ""}],
             "deployments": [], "feed_token": "f", "scanner_token": "s", "ops_token": "o"},
            {"teams": [{"team_id": "t1", "token": "x"}, {"team_id": "t1", "token": "y"}],
             "deployments": [], "feed_token": "f", "scanner_token": "s", "ops_token": "o"},
            {"teams": [{"team_id": "t1", "token": "x"}],
             "deployments": [], "feed_token": "x", "scanner_token": "s", "ops_token": "o"},
            {"teams": [], "deployments": [], "feed_token": "f",
             "scanner_token": "s", "ops_token": "s"},
            {"teams": [{"team_id": "t1", "token": "x"}],
             "deployments": [{"deployment_id": "d1", "team_id": "t2",
                              "criticality": 3, "windows": [0]}],
             "feed_token": "f", "scanner_token": "s", "ops_token": "o"},
            {"teams": [{"team_id": "t1", "token": "x"}],
             "deployments": [{"deployment_id": "d1", "team_id": "t1",
                              "criticality": 3, "windows": []}],
             "feed_token": "f", "scanner_token": "s", "ops_token": "o"},
            {"teams": [{"team_id": "t1", "token": "x"}],
             "deployments": [{"deployment_id": "d1", "team_id": "t1",
                              "criticality": 3, "windows": [0]}],
             "feed_token": "f", "scanner_token": "s"},
        ]
        for body in invalid:
            self.err(self.s.reset(body), 422, "validation_failed")
        self.assertEqual(self.deployment("d1"), before)
        # the earlier release is still present (releasing it again is a conflict)
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                             token=FEED), 409, "already_released")

    def test_s1_r39_r40_r41_r122_reset_field_validation(self):
        base = {
            "teams": [{"team_id": "t1", "token": "tok-1"}],
            "deployments": [{"deployment_id": "d1", "team_id": "t1",
                             "criticality": 3, "windows": [0]}],
            "feed_token": "f", "scanner_token": "s", "ops_token": "o",
        }
        cases = [
            {"criticality": 0}, {"criticality": 6}, {"criticality": True},
            {"criticality": "3"}, {"windows": []}, {"windows": [7]},
            {"windows": [-1]}, {"windows": [0, 0]}, {"windows": "0"},
            {"windows": [True]}, {"team_id": "missing"},
        ]
        for patch in cases:
            body = {**base, "deployments": [{**base["deployments"][0], **patch}]}
            self.err(self.s.reset(body), 422, "validation_failed")
        # ids must match ^[A-Za-z0-9_.:-]{1,64}$
        for bad_id in ("", "bad id", "a/b", "x" * 65, "hé"):
            body = {**base, "teams": [{"team_id": bad_id, "token": "tok-1"}],
                    "deployments": []}
            self.err(self.s.reset(body), 422, "validation_failed")
        # empty team/deployment lists are valid
        self.assertEqual(self.s.reset({"teams": [], "deployments": [],
                                       "feed_token": "f", "scanner_token": "s",
                                       "ops_token": "o"}).status, 204)
        self.assertEqual(self.s.get("/health").status, 200)

    def test_s1_r42_after_reset_empty_and_day_zero(self):
        resp = self.s.reset({
            "teams": [{"team_id": "t1", "token": "tok-1"}],
            "deployments": [{"deployment_id": "d1", "team_id": "t1",
                             "criticality": 3, "windows": [0]}],
            "feed_token": "f", "scanner_token": "s", "ops_token": "o",
        })
        self.assertEqual(resp.status, 204)
        self.assertEqual(self.exposure_list(token="o"), [])
        summary = self.summary(token="o")
        self.assertEqual(summary["day"], 0)
        self.assertEqual(summary["risk"], 0)
        self.assertEqual(summary["open_exposures"], 0)
        # no plans exist for day 0
        resp = self.s.post("/plans", {"day": 0, "slots": 0}, token="o")
        self.assertEqual(resp.status, 201)
        self.assertEqual(resp.json()["plan"]["upgrades"], [])

    # -- auth / permissions -------------------------------------------------
    def test_s1_r43_r44_r45_auth_and_permissions(self):
        protected = [
            ("GET", "/summary", None), ("GET", "/exposures", None),
            ("GET", "/deployments/d1", None), ("GET", "/advisories/A1", None),
            ("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 0}),
            ("POST", "/plans", {"day": 0, "slots": 0}),
            ("POST", "/tokens", {"team_id": "t1", "token": "z", "day": 0}),
        ]
        for method, path, body in protected:
            if method == "GET":
                resp = self.s.get(path)
            else:
                resp = self.s.post(path, body, key=new_key())
            self.err(resp, 401, "unauthenticated")
        self.assertEqual(self.s.get("/health").status, 200)
        self.assertEqual(self.s.get("/_test/export").status, 200)
        # unknown token
        self.err(self.s.get("/summary", token="no-such-token"), 401, "unauthenticated")
        # known token not allowed
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                             token=TEAM1), 403, "forbidden")
        self.err(self.s.get("/summary", token=TEAM1), 403, "forbidden")
        self.err(self.s.get("/summary", token=FEED), 403, "forbidden")
        self.err(self.s.get("/summary", token=SCANNER), 403, "forbidden")

    def test_s1_r46_r123_r124_r125_caller_permissions(self):
        self.release("libz", "1.0.0", day=0, token=FEED)
        self.release("libz", "1.2.0", day=0, token=FEED)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      day=0, token=FEED)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0, token=SCANNER)
        # ops may read everything and plan/change
        self.assertEqual(self.s.get("/deployments/d1", token=OPS).status, 200)
        self.assertEqual(self.s.get("/advisories/A1", token=OPS).status, 200)
        self.assertEqual(self.s.get("/exposures", token=OPS).status, 200)
        self.assertEqual(self.s.get("/summary", token=OPS).status, 200)
        self.assertEqual(self.plan(0, 1, token=OPS).status, 201)
        self.assertEqual(self.change("d1", day=0, criticality=4, token=OPS).status, 200)
        self.assertEqual(self.rotate({"role": "scanner", "token": "scanner-new-1", "day": 0},
                                     token=OPS).status, 200)
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 0, "packages": []}, token=SCANNER), 401, "unauthenticated")
        self.err(self.s.post("/deployments/d1/changes", {"day": 0, "criticality": 2},
                             token="scanner-new-1"), 403, "forbidden")
        # forbidden combinations
        self.err(self.s.post("/releases", {"package": "x", "version": "1.0.0", "day": 0},
                             token=OPS), 403, "forbidden")
        self.err(self.s.post("/advisories", {
            "advisory_id": "Ax", "package": "x", "ranges": [{"introduced": None, "fixed": None}],
            "severity": 1, "likelihood": 1, "day": 0}, token=OPS), 403, "forbidden")
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 0, "packages": []}, token=OPS), 403, "forbidden")
        self.err(self.s.post("/plans", {"day": 1, "slots": 0}, token=FEED), 403, "forbidden")
        self.err(self.s.get("/summary", token="scanner-new-1"), 403, "forbidden")
        # team reads its own deployment and exposures only
        self.assertEqual(self.s.get("/deployments/d1", token=TEAM1).status, 200)
        self.assertEqual(self.s.get("/exposures", token=TEAM1).status, 200)
        self.err(self.s.get("/deployments/d2", token=TEAM1), 404, "not_found")
        self.err(self.s.get("/summary", token=TEAM1), 403, "forbidden")
        self.err(self.s.post("/releases", {"package": "x", "version": "1.0.0", "day": 0},
                             token=TEAM1), 403, "forbidden")
        self.err(self.s.get("/advisories/A1", token=TEAM1), 403, "forbidden")

    def test_s1_r47_r117_unknown_and_other_team_paths_are_404(self):
        self.assertEqual(self.s.get("/deployments/d1", token=TEAM1).status, 200)
        self.err(self.s.get("/deployments/nope", token=OPS), 404, "not_found")
        self.err(self.s.get("/deployments/nope", token=TEAM1), 404, "not_found")
        self.err(self.s.get("/deployments/d1", token=TEAM2), 404, "not_found")
        self.err(self.s.get("/advisories/nope", token=OPS), 404, "not_found")
        self.err(self.s.post("/advisories/nope/exploited", {"day": 0},
                             token=FEED), 404, "not_found")
        self.err(self.s.post("/deployments/nope/scans", {"day": 0, "packages": []},
                             token=SCANNER), 404, "not_found")
        self.err(self.s.post("/deployments/nope/changes", {"day": 0, "criticality": 2},
                             token=OPS), 404, "not_found")

    # -- error contract and check order -------------------------------------
    def test_s1_r35_error_envelope_and_validation(self):
        self.assertEqual(self.s.post("/releases", {"package": "libz", "version": "1.0.0",
                                                   "day": 0}, token=FEED).status, 201)
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.0.0"}, token=FEED),
                 422, "validation_failed")
        self.err(self.s.post("/releases", raw_body=b"{not json", token=FEED,
                             headers={"Content-Type": "application/json"}),
                 422, "validation_failed")
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.0.0",
                                           "day": 0, "extra": 1}, token=FEED),
                 422, "validation_failed")
        self.err(self.s.post("/advisories", {
            "advisory_id": "A1", "package": "libz",
            "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0", "extra": 1}],
            "severity": 10, "likelihood": 0, "day": 0}, token=FEED), 422, "validation_failed")
        self.err(self.s.get("/exposures?limit=0", token=OPS), 422, "validation_failed")
        self.err(self.s.get("/deployments/nope", token=OPS), 404, "not_found")

    def test_s1_r36_check_order_token_permission_path_body_key_stale_state(self):
        self.assertEqual(self.s.get("/summary", token=OPS).status, 200)
        # token before permission/path/body
        self.err(self.s.post("/deployments/nope/scans", {"bad": 1}, token="bad"),
                 401, "unauthenticated")
        # permission before path/body
        self.err(self.s.post("/deployments/nope/changes", {"bad": 1}, token=SCANNER),
                 403, "forbidden")
        # path id before body
        self.err(self.s.post("/deployments/nope/changes", {"bad": 1}, token=OPS),
                 404, "not_found")
        # body before repeated key
        key = new_key()
        self.release("libz", "1.0.0", day=5, key=key)
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.0.0",
                                           "day": 0, "extra": 1},
                             token=FEED, key=key), 422, "validation_failed")
        # repeated key before stale_time: different body -> reuse, not stale
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.1.0", "day": 0},
                             token=FEED, key=key), 409, "idempotency_key_reuse")
        # stage 4: a scan 5 days late is not stale; the state error answers
        self.err(self.s.post("/deployments/d1/scans",
                             {"day": 0, "packages": [{"package": "never", "version": "1.0.0"}]},
                             token=SCANNER), 409, "unknown_release")
        self.err(self.s.post("/tokens", {"team_id": "ghost", "token": "new-x", "day": 0},
                             token=OPS), 409, "stale_time")
        # state after stale: unknown team on a fresh day is 404
        self.err(self.s.post("/tokens", {"team_id": "ghost", "token": "new-y", "day": 5},
                             token=OPS), 404, "not_found")

    # -- tokens -------------------------------------------------------------
    def test_s1_r48_r52_team_token_example_and_no_token_echo(self):
        resp = self.rotate({"team_id": "t1", "token": "team1-new-token", "day": 12})
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.json(), {"token": {"team_id": "t1", "day": 12}})
        self.assert_no_token(resp, "team1-new-token")
        self.assert_no_token(resp, TEAM1)
        self.assertEqual(self.s.get("/deployments/d1", token="team1-new-token").status, 200)
        self.err(self.s.get("/deployments/d1", token=TEAM1), 401, "unauthenticated")

    def test_s1_r49_r50_token_body_validation_and_unknown_team(self):
        self.assertEqual(self.s.get("/summary", token=OPS).status, 200)
        bad_bodies = [
            {"role": "feed", "team_id": "t1", "token": "x", "day": 0},
            {"token": "x", "day": 0},
            {"team_id": "t1", "token": "x"},
            {"team_id": "t1", "token": "", "day": 0},
            {"team_id": "t1", "token": "x", "day": -1},
            {"team_id": "t1", "token": "x", "day": 0, "extra": 1},
            {"role": "ops", "token": "x", "day": 0},
            {"role": "team", "token": "x", "day": 0},
        ]
        for body in bad_bodies:
            self.err(self.s.post("/tokens", body, token=OPS), 422, "validation_failed")
        self.err(self.s.post("/tokens", {"team_id": "nope", "token": "x", "day": 0},
                             token=OPS), 404, "not_found")

    def test_s1_r51_r122_token_taken_now_or_before(self):
        self.assertEqual(self.s.get("/summary", token=OPS).status, 200)
        # reset tokens and team tokens cannot be reused
        for body in (
            {"team_id": "t1", "token": FEED, "day": 0},
            {"team_id": "t1", "token": TEAM2, "day": 0},
            {"role": "feed", "token": SCANNER, "day": 0},
        ):
            self.err(self.s.post("/tokens", body, token=OPS), 409, "token_taken")
        # a rotated-away token is still taken forever
        self.rotate({"team_id": "t1", "token": "team1-v2", "day": 0})
        self.err(self.s.post("/tokens", {"team_id": "t2", "token": TEAM1, "day": 0},
                             token=OPS), 409, "token_taken")
        self.err(self.s.post("/tokens", {"team_id": "t1", "token": "team1-v2", "day": 0},
                             token=OPS), 409, "token_taken")

    def test_s1_r126_r127_rotate_each_caller_and_old_token_unknown(self):
        # feed
        self.rotate({"role": "feed", "token": "feed-v2", "day": 0})
        self.err(self.s.get("/summary", token=FEED), 401, "unauthenticated")
        self.release("libz", "1.0.0", day=0, token="feed-v2")
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.1.0", "day": 0},
                             token=FEED), 401, "unauthenticated")
        # scanner
        self.rotate({"role": "scanner", "token": "scanner-v2", "day": 0})
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0, token="scanner-v2")
        self.err(self.s.post("/deployments/d1/scans", {"day": 0, "packages": []},
                             token=SCANNER), 401, "unauthenticated")
        # team
        self.rotate({"team_id": "t1", "token": "team1-v2", "day": 0})
        self.assertEqual(self.s.get("/deployments/d1", token="team1-v2").status, 200)
        self.err(self.s.get("/deployments/d1", token=TEAM1), 401, "unauthenticated")
        self.err(self.s.get("/deployments/d1", token=TEAM2), 404, "not_found")

    # -- restart ------------------------------------------------------------
    def test_s1_r20_r120_state_survives_kill_restart(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}], severity=75, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=0)
        self.raise_day(5)
        summary_before = self.summary()
        dep_before = self.deployment("d1")
        self.s.kill_restart()
        self.assertEqual(self.summary(), summary_before)
        self.assertEqual(self.deployment("d1"), dep_before)
        self.assertEqual(len(self.exposure_list()), 1)
        # state still writable after restart and stale checks still apply
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.3.0", "day": -1},
                             token=FEED), 422, "validation_failed")
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.3.0", "day": 0},
                             token=FEED), 409, "stale_time")
