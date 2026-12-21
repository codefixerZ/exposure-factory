from spec_support import (
    FEED, OPS, SCANNER, TEAM1, TEAM2, SpecTest, new_key, standard_reset_body,
)


class RetriesStateTests(SpecTest):
    def test_s1_r100_idempotency_key_header_rules(self):
        endpoints = [
            ("/releases", {"package": "libz", "version": "1.0.0", "day": 0}, FEED),
            ("/advisories", {"advisory_id": "A1", "package": "libz",
                             "ranges": [{"introduced": None, "fixed": None}],
                             "severity": 1, "likelihood": 0, "day": 0}, FEED),
            ("/tokens", {"team_id": "t1", "token": "new-1", "day": 0}, OPS),
            ("/plans", {"day": 0, "slots": 0}, OPS),
        ]
        for path, body, token in endpoints:
            for key in (None, "", "k" * 201):
                resp = self.s.post(path, body, token=token, key=key)
                self.err(resp, 422, "validation_failed")
        # 1 and 200 are valid
        self.assertEqual(self.s.post("/releases", {"package": "libz", "version": "1.0.0",
                                                   "day": 0}, token=FEED, key="k").status, 201)
        self.assertEqual(self.s.post("/releases", {"package": "libz", "version": "1.0.1",
                                                   "day": 0}, token=FEED,
                                     key="k" * 200).status, 201)
        # endpoints that exist after state is created also enforce the header
        self.release("liby", "1.0.0", day=0)
        self.advisory("A1", "libz", [{"introduced": None, "fixed": None}], day=0)
        for path, body, token in (
            ("/advisories/A1/exploited", {"day": 0}, FEED),
            ("/deployments/d1/scans", {"day": 0, "packages": []}, SCANNER),
            ("/deployments/d1/changes", {"day": 0, "criticality": 2}, OPS),
        ):
            self.err(self.s.post(path, body, token=token, key=None),
                     422, "validation_failed")
            self.err(self.s.post(path, body, token=token, key=""), 422, "validation_failed")
            self.err(self.s.post(path, body, token=token, key="x" * 201),
                     422, "validation_failed")

    def test_s1_r101_r136_replay_same_key_and_body_returns_first_response(self):
        key = new_key()
        body = {"package": "libz", "version": "1.0.0", "day": 0}
        first = self.release("libz", "1.0.0", day=0, key=key)
        again = self.s.post("/releases", body, token=FEED, key=key)
        self.assertEqual((again.status, again.json()), (first.status, first.json()))
        # nothing changed: releasing again with a new key is a conflict
        self.err(self.s.post("/releases", body, token=FEED), 409, "already_released")
        # advisory replay
        key_a = new_key()
        adv_body = {"advisory_id": "A1", "package": "libz",
                    "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                    "severity": 10, "likelihood": 0, "day": 0}
        first_a = self.s.post("/advisories", adv_body, token=FEED, key=key_a)
        self.assertEqual(first_a.status, 201)
        again_a = self.s.post("/advisories", adv_body, token=FEED, key=key_a)
        self.assertEqual((again_a.status, again_a.json()), (first_a.status, first_a.json()))
        # scan replay does not produce a second scan
        key_s = new_key()
        scan_body = {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]}
        first_s = self.s.post("/deployments/d1/scans", scan_body, token=SCANNER, key=key_s)
        self.assertEqual(first_s.status, 200)
        again_s = self.s.post("/deployments/d1/scans", scan_body, token=SCANNER, key=key_s)
        self.assertEqual((again_s.status, again_s.json()), (first_s.status, first_s.json()))
        # plan replay: only one plan for day 0
        key_p = new_key()
        p1 = self.s.post("/plans", {"day": 0, "slots": 0}, token=OPS, key=key_p)
        self.assertEqual(p1.status, 201)
        p2 = self.s.post("/plans", {"day": 0, "slots": 0}, token=OPS, key=key_p)
        self.assertEqual((p2.status, p2.json()), (p1.status, p1.json()))
        # change replay
        key_c = new_key()
        c1 = self.s.post("/deployments/d1/changes", {"day": 0, "criticality": 5}, token=OPS, key=key_c)
        c2 = self.s.post("/deployments/d1/changes", {"day": 0, "criticality": 5}, token=OPS, key=key_c)
        self.assertEqual((c2.status, c2.json()), (c1.status, c1.json()))
        # token replay: second token not issued, response identical
        key_t = new_key()
        t1 = self.s.post("/tokens", {"team_id": "t1", "token": "team1-rot", "day": 0}, token=OPS, key=key_t)
        t2 = self.s.post("/tokens", {"team_id": "t1", "token": "team1-rot", "day": 0}, token=OPS, key=key_t)
        self.assertEqual(t1.status, 200)
        self.assertEqual((t2.status, t2.json()), (t1.status, t1.json()))
        # a first response that was a refusal is also replayed
        key_r = new_key()
        conflict_body = {"package": "libz", "version": "1.0.0", "day": 0}
        r1 = self.s.post("/releases", conflict_body, token=FEED, key=key_r)
        self.err(r1, 409, "already_released")
        r2 = self.s.post("/releases", conflict_body, token=FEED, key=key_r)
        self.assertEqual((r2.status, r2.json()), (r1.status, r1.json()))

    def test_s1_r102_same_key_different_body_or_path(self):
        key = new_key()
        self.release("libz", "1.0.0", day=0, key=key)
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.1.0", "day": 0},
                             token=FEED, key=key), 409, "idempotency_key_reuse")
        self.err(self.s.post("/advisories", {
            "advisory_id": "A1", "package": "libz",
            "ranges": [{"introduced": None, "fixed": None}],
            "severity": 1, "likelihood": 0, "day": 0}, token=FEED, key=key),
            409, "idempotency_key_reuse")
        # same body/path from another caller is a fresh key scope
        p_ops = self.s.post("/plans", {"day": 0, "slots": 0}, token=OPS, key=key)
        self.assertEqual(p_ops.status, 201)
        # a different body on the same key is still body validation first
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.0.0",
                                           "day": 0, "extra": 1}, token=FEED, key=key),
                 422, "validation_failed")

    def test_s1_r103_replay_recognised_before_stale_time(self):
        key = new_key()
        first = self.release("libz", "1.0.0", day=0, key=key)
        self.raise_day(10)
        again = self.s.post("/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                            token=FEED, key=key)
        self.assertEqual(again.status, first.status)
        self.assertEqual(again.json(), first.json())
        # new key at day 0 is stale
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.1.0", "day": 0},
                             token=FEED), 409, "stale_time")

    def test_s1_r135_keys_scoped_to_caller_not_token(self):
        key = new_key()
        first = self.release("libz", "1.0.0", day=0, key=key)
        self.rotate({"role": "feed", "token": "feed-rotated", "day": 0})
        again = self.s.post("/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                            token="feed-rotated", key=key)
        self.assertEqual(again.status, first.status)
        self.assertEqual(again.json(), first.json())
        # another caller's key with same name is separate
        ops_key = key
        p1 = self.s.post("/plans", {"day": 0, "slots": 0}, token=OPS, key=ops_key)
        self.assertEqual(p1.status, 201)
        self.release("libz", "1.1.0", day=0, key=new_key(), token="feed-rotated")

    def test_s1_r104_replay_recognised_after_restart(self):
        key = new_key()
        first = self.release("libz", "1.0.0", day=0, key=key)
        self.s.kill_restart()
        again = self.s.post("/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                            token=FEED, key=key)
        self.assertEqual((again.status, again.json()), (first.status, first.json()))
        # restart keeps the key map: same key different body is still reuse
        self.err(self.s.post("/releases", {"package": "libz", "version": "1.1.0", "day": 0},
                             token=FEED, key=key), 409, "idempotency_key_reuse")

    def test_s1_r105_r106_r137_r138_export_import_roundtrip(self):
        self.release("libz", "1.0.0", day=0)
        self.release("libz", "1.2.0", day=0)
        self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=75, likelihood=10, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=1)
        self.change("d1", day=2, criticality=5, windows=[0, 2])
        self.plan(3, 2)
        self.rotate({"team_id": "t1", "token": "team1-after-export", "day": 3})
        self.flag("A1", day=3)
        exported = self.s.export()
        self.assertEqual(exported.status, 200)
        doc = exported.json()
        self.assertIsInstance(doc, (dict, list))
        # mutate before import: replace with a fresh reset
        self.s.reset(standard_reset_body())
        self.assertEqual(self.summary()["day"], 0)
        imported = self.s.import_doc(doc)
        self.assertEqual(imported.status, 204)
        # after import, the service behaves as the exporting one would have
        self.assertEqual(self.summary()["day"], 3)
        self.assertEqual(len(self.exposure_list()), 1)
        self.assertEqual(self.deployment("d1", token="team1-after-export")["criticality"], 5)
        self.assertEqual(self.advisory_get("A1")["exploited_day"], 3)
        # plans, tokens and idempotency responses survive
        self.err(self.s.post("/plans", {"day": 3, "slots": 2}, token=OPS),
                 409, "already_planned")
        self.assertEqual(self.s.post("/plans", {"day": 6, "slots": 2}, token=OPS).status, 201)

    def test_s1_r105_r135_export_import_keeps_idempotency_responses(self):
        key = new_key()
        first = self.release("libz", "1.0.0", day=0, key=key)
        doc = self.s.export().json()
        self.s.reset(standard_reset_body())
        self.assertEqual(self.s.import_doc(doc).status, 204)
        again = self.s.post("/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                            token=FEED, key=key)
        self.assertEqual((again.status, again.json()), (first.status, first.json()))

    def test_s1_r107_import_invalid_document_changes_nothing(self):
        self.release("libz", "1.0.0", day=0)
        before = self.summary()
        bad_docs = [b"{not json", b"[]", "string",
                    '{"totally":"unknown"}', '{"version":"bogus"}']
        for doc in bad_docs:
            self.err(self.s.import_doc(doc), 422, "validation_failed")
        self.assertEqual(self.summary(), before)
        self.assertEqual(self.deployment("d1")["packages"], [])

    def test_s1_r105_r106_export_import_empty_state(self):
        doc = self.s.export().json()
        self.s.reset(standard_reset_body())
        self.assertEqual(self.s.import_doc(doc).status, 204)
        self.assertEqual(self.exposure_list(), [])
        self.assertEqual(self.summary()["day"], 0)
