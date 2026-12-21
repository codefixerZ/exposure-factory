"""Spec-derived Stage 4 tests: amendments and withdrawals (R5-R10, R46, R47)."""
from __future__ import annotations

import spec_support as sp
from s4_support import S4Test

OLD = [{"introduced": "1.0.0", "fixed": "1.2.0"}]
NEW = [{"introduced": "1.0.0", "fixed": "1.3.0"}]


def record(advisory_id="A1", ranges=OLD, severity=50, likelihood=100, published_day=0,
           exploited_day=None, amended_day=None, withdrawn_day=None):
    return {"advisory_id": advisory_id, "ecosystem": "plain", "package": "libz", "ranges": ranges,
            "severity": severity, "likelihood": likelihood, "published_day": published_day,
            "exploited_day": exploited_day, "amended_day": amended_day, "withdrawn_day": withdrawn_day}


class AmendmentSpecTest(S4Test):

    def test_s4_r5_r6_r10_r46_spec_example_amendment_shows_new_values(self):
        """The example of the spec: day 12, new ranges and severity 85; the record shows them and `amended_day`."""
        self.setup_libz(severity=50)
        resp = self.amend("A1", day=12, ranges=NEW, severity=85)
        self.assertEqual(resp.json(), {"advisory": record(ranges=NEW, severity=85, amended_day=12)})
        self.assertEqual(self.advisory_get("A1"), record(ranges=NEW, severity=85, amended_day=12))

    def test_s4_r6_r10_ranges_only_keeps_severity_and_severity_only_keeps_ranges(self):
        """Each of `ranges` and `severity` alone is an amendment; what is not given stays; `amended_day` is the last one."""
        self.setup_libz(severity=50, scan_day=None)
        self.amend("A1", day=3, ranges=NEW)
        self.assertEqual(self.advisory_get("A1"), record(ranges=NEW, severity=50, amended_day=3))
        self.amend("A1", day=5, severity=95)
        self.assertEqual(self.advisory_get("A1"), record(ranges=NEW, severity=95, amended_day=5))
        self.amend("A1", day=5, severity=0)
        self.assertEqual(self.advisory_get("A1"), record(ranges=NEW, severity=0, amended_day=5))
        self.amend("A1", day=9, ranges=OLD)
        self.assertEqual(self.advisory_get("A1"), record(ranges=OLD, severity=0, amended_day=9))

    def test_s4_r10_every_advisory_record_carries_amended_day_and_withdrawn_day(self):
        """The record of a new advisory, of a flag, of a read and of a withdrawal always has both fields."""
        self.release("libz", "1.0.0", day=0)
        created = self.advisory("A1", "libz", OLD, severity=50, likelihood=100, day=2).json()["advisory"]
        self.assertEqual(created, record(published_day=2))
        flagged = self.flag("A1", day=3).json()["advisory"]
        self.assertEqual(flagged, record(published_day=2, exploited_day=3))
        self.assertEqual(self.advisory_get("A1"), record(published_day=2, exploited_day=3))
        gone = self.withdraw("A1", day=6).json()["advisory"]
        self.assertEqual(gone, record(published_day=2, exploited_day=3, withdrawn_day=6))
        self.assertEqual(self.advisory_get("A1"), gone)

    def test_s4_r7_r10_r47_withdrawal_sets_withdrawn_day_and_keeps_the_rest(self):
        """A withdrawal carries `day` only and leaves ranges, severity and `amended_day` as they were."""
        self.setup_libz(severity=60, scan_day=None)
        self.amend("A1", day=2, severity=61)
        resp = self.withdraw("A1", day=14)
        self.assertEqual(resp.json(), {"advisory": record(severity=61, amended_day=2, withdrawn_day=14)})
        self.assertEqual(self.advisory_get("A1"), resp.json()["advisory"])

    def test_s4_r5_r6_r7_amendment_and_withdrawal_bodies_are_validated(self):
        """Bad bodies are 422; nothing changes."""
        self.setup_libz(scan_day=None)
        url = "/advisories/A1/amendments"
        bad_amend = [
            {}, {"day": 3}, {"ranges": NEW}, {"severity": 40}, {"day": -1, "severity": 40},
            {"day": "3", "severity": 40}, {"day": 3.5, "severity": 40}, {"day": True, "severity": 40},
            {"day": 3, "severity": 101}, {"day": 3, "severity": -1}, {"day": 3, "severity": 50.5},
            {"day": 3, "severity": "50"}, {"day": 3, "severity": True},
            {"day": 3, "ranges": []},
            {"day": 3, "ranges": [{"introduced": "1.0.0", "fixed": "1.0.0"}]},
            {"day": 3, "ranges": [{"introduced": "2.0.0", "fixed": "1.0.0"}]},
            {"day": 3, "ranges": [{"introduced": "1.0", "fixed": "1.2.0"}]},
            {"day": 3, "ranges": [{"introduced": "01.0.0", "fixed": "1.2.0"}]},
            {"day": 3, "ranges": [{"introduced": "1.0.0"}]},
            {"day": 3, "ranges": [{"introduced": None, "fixed": None, "extra": 1}]},
            {"day": 3, "ranges": "1.0.0"}, {"day": 3, "ranges": NEW * 11},
            {"day": 3, "severity": 40, "likelihood": 5},
            {"day": 3, "severity": 40, "package": "other"},
        ]
        for body in bad_amend:
            self.err(self.s.post(url, body, token=sp.FEED), 422, "validation_failed")
        self.amend("A1", day=3, ranges=NEW * 10)
        self.assertEqual(self.advisory_get("A1")["amended_day"], 3)
        for body in ({}, {"day": -1}, {"day": "7"}, {"day": 7.5}, {"day": 7, "severity": 5},
                     {"day": 7, "ranges": OLD}, {"day": None}):
            self.err(self.s.post("/advisories/A1/withdrawal", body, token=sp.FEED), 422, "validation_failed")
        self.assertIsNone(self.advisory_get("A1")["withdrawn_day"])
        self.assertEqual(self.advisory_get("A1")["severity"], 50)

    def test_s4_r5_r6_amendment_ranges_follow_the_ecosystem_order(self):
        """Ranges of an amendment are in the advisory's ecosystem: a heron epoch is a version, a plain one is not."""
        self.release("libz", "1.0", day=0, ecosystem="heron")
        self.advisory("H1", "libz", [{"introduced": None, "fixed": "2.0"}], ecosystem="heron", day=0)
        self.amend("H1", day=1, ranges=[{"introduced": "1!0.1", "fixed": "1!2.0rc1"}])
        self.assertEqual(self.advisory_get("H1")["ranges"], [{"introduced": "1!0.1", "fixed": "1!2.0rc1"}])
        self.err(self.s.post("/advisories/H1/amendments", {"day": 2, "ranges": [
            {"introduced": "1.0.0", "fixed": "1.0.1.1.1.1"}]}, token=sp.FEED), 422, "validation_failed")
        self.err(self.s.post("/advisories/H1/amendments", {"day": 2, "ranges": [
            {"introduced": "2.0", "fixed": "1.0"}]}, token=sp.FEED), 422, "validation_failed")

    def test_s4_r5_amendments_and_withdrawals_belong_to_the_feed(self):
        """401 without a known token, 403 for every other caller, 404 for an unknown advisory."""
        self.setup_libz(scan_day=None)
        for url, body in (("/advisories/A1/amendments", {"day": 1, "severity": 10}),
                          ("/advisories/A1/withdrawal", {"day": 1})):
            self.err(self.s.post(url, body, token=None), 401, "unauthenticated")
            self.err(self.s.post(url, body, token="nobody"), 401, "unauthenticated")
            for token in (sp.OPS, sp.SCANNER, sp.TEAM1):
                self.err(self.s.post(url, body, token=token), 403, "forbidden")
        self.err(self.s.post("/advisories/NOPE/amendments", {"day": 1, "severity": 10}, token=sp.FEED),
                 404, "not_found")
        self.err(self.s.post("/advisories/NOPE/withdrawal", {"day": 1}, token=sp.FEED), 404, "not_found")
        self.err(self.s.post("/advisories/NOPE/amendments", {"day": -1}, token=sp.FEED), 404, "not_found")
        self.assertEqual(self.advisory_get("A1"), record())

    def test_s4_r5_r24_amendment_and_withdrawal_keep_the_day_rule(self):
        """A day lower than the highest accepted day is `409 stale_time`, changing nothing; equal is accepted."""
        self.setup_libz(scan_day=None)
        self.raise_day(10)
        self.err(self.s.post("/advisories/A1/amendments", {"day": 9, "severity": 10}, token=sp.FEED),
                 409, "stale_time")
        self.err(self.s.post("/advisories/A1/withdrawal", {"day": 9}, token=sp.FEED), 409, "stale_time")
        self.assertEqual(self.advisory_get("A1"), record())
        self.amend("A1", day=10, severity=10)
        self.withdraw("A1", day=10)
        self.assertEqual(self.advisory_get("A1"), record(severity=10, amended_day=10, withdrawn_day=10))

    def test_s4_r8_amendment_and_withdrawal_need_an_idempotency_key(self):
        """No key, an empty key and a 201-character key are 422; 200 characters are fine."""
        self.setup_libz(scan_day=None)
        for url, body in (("/advisories/A1/amendments", {"day": 1, "severity": 10}),
                          ("/advisories/A1/withdrawal", {"day": 1})):
            self.err(self.s.post(url, body, token=sp.FEED, key=None), 422, "validation_failed")
            self.err(self.s.post(url, body, token=sp.FEED, key=""), 422, "validation_failed")
            self.err(self.s.post(url, body, token=sp.FEED, key="k" * 201), 422, "validation_failed")
        self.assertEqual(self.advisory_get("A1"), record())
        self.amend("A1", day=1, severity=10, key="k" * 200)
        self.assertEqual(self.advisory_get("A1")["severity"], 10)

    def test_s4_r8_a_repeated_amendment_returns_the_first_answer_and_changes_nothing(self):
        """Same key and body: the first status and body, even after other amendments and later days."""
        self.setup_libz(scan_day=None)
        first = self.amend("A1", day=2, severity=70, key="K-amend")
        self.amend("A1", day=3, severity=20)
        self.raise_day(30)
        again = self.s.post("/advisories/A1/amendments", {"day": 2, "severity": 70}, token=sp.FEED, key="K-amend")
        self.assertEqual(again.status, 200)
        self.assertEqual(again.json(), first.json())
        self.assertEqual(self.advisory_get("A1"), record(severity=20, amended_day=3))
        self.err(self.s.post("/advisories/A1/amendments", {"day": 2, "severity": 71}, token=sp.FEED,
                             key="K-amend"), 409, "idempotency_key_reuse")
        self.err(self.s.post("/advisories/A1/withdrawal", {"day": 2}, token=sp.FEED, key="K-amend"),
                 409, "idempotency_key_reuse")
        self.assertEqual(self.advisory_get("A1")["withdrawn_day"], None)

    def test_s4_r8_a_repeated_withdrawal_returns_the_first_answer(self):
        """The second request with the same key is not a second withdrawal (which would be 409 withdrawn)."""
        self.setup_libz(scan_day=None)
        first = self.withdraw("A1", day=4, key="K-wd")
        self.raise_day(9)
        again = self.s.post("/advisories/A1/withdrawal", {"day": 4}, token=sp.FEED, key="K-wd")
        self.assertEqual((again.status, again.json()), (200, first.json()))
        self.assertEqual(self.advisory_get("A1")["withdrawn_day"], 4)
        self.err(self.s.post("/advisories/A1/withdrawal", {"day": 10}, token=sp.FEED, key="other"),
                 409, "withdrawn")

    def test_s4_r8_r9_a_refusal_is_repeated_too(self):
        """A first response that was a refusal is the answer to every repeat, even when the state changed."""
        self.setup_libz(scan_day=None)
        self.withdraw("A1", day=3)
        first = self.s.post("/advisories/A1/amendments", {"day": 4, "severity": 10}, token=sp.FEED, key="K-ref")
        self.err(first, 409, "withdrawn")
        again = self.s.post("/advisories/A1/amendments", {"day": 4, "severity": 10}, token=sp.FEED, key="K-ref")
        self.assertEqual((again.status, again.json()), (first.status, first.json()))

    def test_s4_r9_a_withdrawn_advisory_refuses_amendment_withdrawal_and_flag(self):
        """`409 withdrawn` for all three, whatever the day, and nothing changes."""
        self.setup_libz(scan_day=None)
        self.withdraw("A1", day=3)
        gone = record(withdrawn_day=3)
        self.err(self.s.post("/advisories/A1/amendments", {"day": 4, "severity": 10}, token=sp.FEED),
                 409, "withdrawn")
        self.err(self.s.post("/advisories/A1/amendments", {"day": 4, "ranges": NEW}, token=sp.FEED),
                 409, "withdrawn")
        self.err(self.s.post("/advisories/A1/withdrawal", {"day": 4}, token=sp.FEED), 409, "withdrawn")
        self.err(self.s.post("/advisories/A1/exploited", {"day": 4}, token=sp.FEED), 409, "withdrawn")
        self.err(self.s.post("/advisories/A1/exploited", {"day": 4, "since": 3}, token=sp.FEED),
                 409, "withdrawn")
        self.assertEqual(self.advisory_get("A1"), gone)
        # an advisory that is only amended is not withdrawn, and can still be flagged
        self.advisory("A2", "libz", OLD, day=4)
        self.amend("A2", day=5, severity=80)
        self.flag("A2", day=6)

    def test_s4_r9_a_flagged_advisory_can_still_be_amended_and_withdrawn(self):
        """Exploited and withdrawn are independent; only withdrawn refuses."""
        self.setup_libz(scan_day=None)
        self.flag("A1", day=2)
        self.amend("A1", day=3, severity=90)
        self.assertEqual(self.advisory_get("A1"), record(severity=90, exploited_day=2, amended_day=3))
        self.withdraw("A1", day=4)
        self.assertEqual(self.advisory_get("A1")["exploited_day"], 2)

    def test_s4_r46_amendment_moves_fix_by_and_changes_what_is_exposed_from_its_day(self):
        """Values by day: the old values before day 12 and the new from day 12 on."""
        self.setup_libz(severity=50, scan_day=4)
        self.scan("d2", [{"package": "libz", "version": "1.2.0"}], day=5)
        self.assertEqual(sorted(self.expo()), [("d1", "A1")])
        before = self.expo()[("d1", "A1")]
        self.assertEqual((before["opened_day"], before["fix_by"]), (4, 94))
        self.amend("A1", day=12, ranges=NEW, severity=85)
        self.raise_day(13)
        now = self.expo()
        self.assertEqual(sorted(now), [("d1", "A1"), ("d2", "A1")])
        self.assertEqual((now[("d1", "A1")]["opened_day"], now[("d1", "A1")]["fix_by"]), (4, 34))
        self.assertEqual((now[("d2", "A1")]["opened_day"], now[("d2", "A1")]["fix_by"]), (12, 42))
        at11 = self.expo(as_of=11)
        self.assertEqual(sorted(at11), [("d1", "A1")])
        self.assertEqual(at11[("d1", "A1")]["fix_by"], 94)
        at12 = self.expo(as_of=12)
        self.assertEqual(sorted(at12), [("d1", "A1"), ("d2", "A1")])
        self.assertEqual(at12[("d1", "A1")]["fix_by"], 34)

    def test_s4_r46_narrowing_the_ranges_closes_the_exposure_from_that_day(self):
        """An amendment whose ranges no longer hold the running version closes the exposure on its day."""
        self.setup_libz(severity=50, scan_day=4)
        self.amend("A1", day=12, ranges=[{"introduced": "1.1.0", "fixed": "1.2.0"}])
        self.raise_day(13)
        self.assertEqual(self.expo(), {})
        self.assertEqual(sorted(self.expo(as_of=11)), [("d1", "A1")])
        self.assertEqual(self.expo(as_of=12), {})
        self.assertEqual(self.summ(), {"day": 13, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0})
        self.assertEqual(self.summ(as_of=11)["open_exposures"], 1)
        # widening again later is a new exposure
        self.amend("A1", day=15, ranges=OLD)
        again = self.expo()[("d1", "A1")]
        self.assertEqual((again["opened_day"], again["fix_by"]), (15, 105))

    def test_s4_r47_withdrawal_exposes_nothing_from_its_day_on(self):
        """The exposure is open on day 13 and gone on day 14, in the list, the summary and for later scans."""
        self.setup_libz(severity=95, scan_day=4)
        self.withdraw("A1", day=14)
        self.assertEqual(self.expo(), {})
        self.assertEqual(sorted(self.expo(as_of=13)), [("d1", "A1")])
        self.assertEqual(self.expo(as_of=14), {})
        self.assertEqual(self.summ(as_of=13)["risk"], 3 * 95 * 5)
        self.assertEqual(self.summ(as_of=14), {"day": 14, "open_exposures": 0, "overdue": 0,
                                               "exploited_open": 0, "risk": 0})
        self.scan("d2", [{"package": "libz", "version": "1.0.0"}], day=15)
        self.scan("d1", [{"package": "libz", "version": "1.1.0"}], day=16)
        self.assertEqual(self.expo(), {})

    def test_s4_r18_r47_an_advisory_covers_nothing_before_its_publication(self):
        """A scan before the publication opens nothing; the exposure opens on the publication day."""
        for v in ("1.0.0", "1.2.0"):
            self.release("libz", v, day=0)
        self.scan("d1", [{"package": "libz", "version": "1.0.0"}], day=1)
        self.advisory("A1", "libz", OLD, severity=50, day=5)
        self.assertEqual(self.expo(as_of=4), {})
        got = self.expo(as_of=5)[("d1", "A1")]
        self.assertEqual((got["opened_day"], got["fix_by"]), (5, 95))
        self.assertEqual(self.expo()[("d1", "A1")]["opened_day"], 5)
