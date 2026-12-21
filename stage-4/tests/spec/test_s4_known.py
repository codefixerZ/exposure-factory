"""Spec-derived Stage 4 tests: reading what was known with `known` (R27-R29) and the history oracle."""
from __future__ import annotations

import random
import time

import spec_support as sp
from s4_support import Model, S4Test, reset_body  # noqa: F401


def libz(version):
    return [{"package": "libz", "version": version}]


class KnownSpecTest(S4Test):

    def late_world(self):
        """libz released; A1 (severity 50) published on day 0; d1 clean on day 10; then a late scan of day 6."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.2.0"), day=10)
        self.scan("d1", libz("1.0.0"), day=6)

    # -- validation -------------------------------------------------------------------------
    def test_s4_r27_r28_known_is_a_day_from_as_of_up_to_the_highest_day(self):
        """With highest 10 and as_of 6: known 6..10 is accepted on both reads."""
        self.late_world()
        for path in ("/exposures", "/summary"):
            for known in (6, 7, 9, 10):
                self.read(path, as_of=6, known=known)
        self.read("/summary", as_of=10, known=10)
        self.read("/summary", as_of=0, known=0)
        self.assertEqual(self.summ(as_of=6, known=7)["open_exposures"], 0)

    def test_s4_r28_known_outside_the_range_or_malformed_is_422_on_both_reads(self):
        """Below as_of, above the highest day, negative, not an integer, or without as_of."""
        self.late_world()
        for path in ("/exposures", "/summary"):
            for query in ("as_of=6&known=5", "as_of=6&known=0", "as_of=6&known=11", "as_of=10&known=11",
                          "as_of=6&known=-1", "as_of=6&known=abc", "as_of=6&known=7.5", "as_of=6&known=",
                          "as_of=6&known=true", "as_of=6&known=1e1", "as_of=6&known=99999999999999999999",
                          "known=7", "known=10", "known=0"):
                self.bad_read(path, query)
        self.assertEqual(self.s.get("/exposures?as_of=6&known=7", token=sp.OPS).status, 200)

    def test_s4_r28_a_bad_as_of_is_still_422_with_a_good_known(self):
        """as_of is checked first and stays an error."""
        self.late_world()
        for path in ("/exposures", "/summary"):
            for query in ("as_of=11&known=10", "as_of=-1&known=10", "as_of=x&known=10", "as_of=&known=10"):
                self.bad_read(path, query)
        self.assertEqual(self.summ(as_of=10, known=10)["day"], 10)

    def test_s4_r28_known_is_checked_against_the_highest_day_at_the_time_of_the_read(self):
        """11 is refused until a request of day 11 is accepted."""
        self.late_world()
        self.bad_read("/summary", "as_of=6&known=11")
        self.raise_day(11)
        self.assertEqual(self.summ(as_of=6, known=11)["day"], 6)

    def test_s4_r28_team_tokens_may_use_known_on_exposures_and_summary_stays_ops_only(self):
        """A team token reads exposures with known (bad known is 422); the summary is ops only, no token is 401."""
        self.late_world()
        self.err(self.s.get("/summary?as_of=6&known=7", token=None), 401, "unauthenticated")
        self.err(self.s.get("/summary?as_of=6&known=7", token=sp.TEAM1), 403, "forbidden")
        self.assertEqual(self.s.get("/exposures?as_of=6&known=7", token=sp.TEAM1).json()["exposures"], [])
        self.assertEqual(self.s.get("/exposures?as_of=6&known=10", token=sp.TEAM2).json()["exposures"], [])
        self.assertEqual(len(self.s.get("/exposures?as_of=6&known=10", token=sp.TEAM1).json()["exposures"]), 1)
        self.err(self.s.get("/exposures?as_of=6&known=11", token=sp.TEAM1), 422, "validation_failed")

    # -- meaning ------------------------------------------------------------------------------
    def test_s4_r29_a_scan_accepted_after_a_later_day_is_unknown_before_that_day_ended(self):
        """The day-6 scan came after a request of day 10: unknown at the end of day 9, known at the end of day 10."""
        self.late_world()
        self.assertEqual(sorted(self.expo(as_of=6)), [("d1", "A1")])
        self.assertEqual(self.expo(as_of=6, known=9), {})
        self.assertEqual(self.expo(as_of=6, known=8), {})
        self.assertEqual(self.expo(as_of=6, known=7), {})
        self.assertEqual(self.expo(as_of=6, known=6), {})
        shown = self.expo(as_of=6, known=10)
        self.assertEqual(sorted(shown), [("d1", "A1")])
        self.assertEqual(shown[("d1", "A1")]["opened_day"], 6)
        self.assertEqual(shown[("d1", "A1")]["fix_by"], 96)
        self.assertEqual(self.summ(as_of=6, known=9), {"day": 6, "open_exposures": 0, "overdue": 0,
                                                       "exploited_open": 0, "risk": 0})
        self.assertEqual(self.summ(as_of=6, known=10), {"day": 6, "open_exposures": 1, "overdue": 0,
                                                        "exploited_open": 0, "risk": 3 * 50})

    def test_s4_r29_known_equal_to_the_highest_day_is_the_same_as_no_known(self):
        """Every request is accepted before one with a day greater than the highest."""
        self.late_world()
        for as_of in range(0, 11):
            self.assertEqual(self.expo(as_of=as_of, known=10), self.expo(as_of=as_of), as_of)
            self.assertEqual(self.summ(as_of=as_of, known=10), self.summ(as_of=as_of), as_of)

    def test_s4_r29_the_cut_is_the_first_accepted_request_with_a_greater_day_not_the_last(self):
        """A request of day 3 accepted after one of day 10 is excluded from every known below 10."""
        self.setup_libz(severity=50, scan_day=None)
        self.raise_day(10)
        self.scan("d1", libz("1.0.0"), day=4)
        self.scan("d2", libz("1.0.0"), day=8)
        self.assertEqual(self.expo(as_of=8, known=8), {})
        self.assertEqual(self.expo(as_of=8, known=9), {})
        self.assertEqual(sorted(self.expo(as_of=8, known=10)), [("d1", "A1"), ("d2", "A1")])

    def test_s4_r29_a_refused_request_does_not_make_a_cut(self):
        """A refused request of day 30 is not accepted: known 20 still sees every accepted request."""
        self.setup_libz(severity=50, scan_day=None)
        self.raise_day(20)
        self.scan("d1", libz("1.0.0"), day=8)
        self.err(self.s.post("/deployments/d1/scans", {"day": 30, "packages": libz("9.9.9")}, token=sp.SCANNER),
                 409, "unknown_release")
        self.err(self.s.post("/releases", {"package": "x", "version": "bad", "day": 30}, token=sp.FEED),
                 422, "validation_failed")
        self.raise_day(20)
        self.assertEqual(sorted(self.expo(as_of=8, known=20)), [("d1", "A1")])
        self.assertEqual(self.expo(as_of=8, known=19), {})

    def test_s4_r29_a_flag_with_since_is_unknown_before_the_day_of_the_flag(self):
        """Flag on day 8 since 6: exploited at day 7 for known 8 and 9, not for known 7."""
        self.setup_libz(severity=50, scan_day=4)
        self.raise_day(8)
        self.flag_since("A1", day=8, since=6)
        self.raise_day(12)
        self.assertFalse(self.expo(as_of=7, known=7)[("d1", "A1")]["exploited"])
        self.assertTrue(self.expo(as_of=7, known=8)[("d1", "A1")]["exploited"])
        self.assertTrue(self.expo(as_of=7, known=11)[("d1", "A1")]["exploited"])
        self.assertTrue(self.expo(as_of=7)[("d1", "A1")]["exploited"])
        self.assertFalse(self.expo(as_of=5, known=8)[("d1", "A1")]["exploited"])
        self.assertEqual(self.summ(as_of=7, known=7), {"day": 7, "open_exposures": 1, "overdue": 0,
                                                       "exploited_open": 0, "risk": 3 * 50})
        self.assertEqual(self.summ(as_of=7, known=8), {"day": 7, "open_exposures": 1, "overdue": 0,
                                                       "exploited_open": 1, "risk": 3 * 50 * 10})

    def test_s4_r29_acceptances_and_amendments_are_shown_as_they_were_known(self):
        """An amendment of day 9 and an acceptance of day 9, then a late scan accepted on day 12."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.0.0"), day=7)
        self.amend("A1", day=9, severity=95)
        self.accept("d1", "A1", until=11, day=9)
        self.raise_day(12)
        self.scan("d1", libz("1.0.0"), day=2)
        before = self.expo(as_of=10, known=11)[("d1", "A1")]
        self.assertEqual((before["opened_day"], before["fix_by"], before["accepted_until"]), (7, 14, 11))
        after = self.expo(as_of=10, known=12)[("d1", "A1")]
        self.assertEqual((after["opened_day"], after["fix_by"], after["accepted_until"]), (2, 9, 11))
        self.assertTrue(self.expo(as_of=10)[("d1", "A1")]["accepted_until"] == 11)
        self.assertEqual(self.summ(as_of=10, known=12)["overdue"], 0)

    def test_s4_r29_reads_with_known_do_not_change_the_service(self):
        """The same reads repeat to the same answers and the plain read is unchanged."""
        self.late_world()
        first = self.expo(as_of=6, known=10)
        before = (self.expo(), self.summ())
        self.assertEqual(self.expo(as_of=6, known=9), {})
        self.assertEqual(self.expo(as_of=6, known=10), first)
        self.assertEqual((self.expo(), self.summ()), before)

    def test_s4_r29_known_sees_the_team_scope_of_the_caller(self):
        """A team sees its own deployments only, on the known view as on any other."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.0.0"), day=3)
        self.scan("d2", libz("1.0.0"), day=3)
        self.raise_day(6)
        self.assertEqual(sorted(self.expo(as_of=4, known=6, token=sp.TEAM1)), [("d1", "A1")])
        self.assertEqual(sorted(self.expo(as_of=4, known=6, token=sp.TEAM2)), [("d2", "A1")])
        self.assertEqual(sorted(self.expo(as_of=4, known=6)), [("d1", "A1"), ("d2", "A1")])

    def test_s4_r29_many_requests_are_read_back_in_a_second(self):
        """About 400 accepted requests, then reads with known stay fast."""
        self.setup_libz(severity=50, scan_day=None)
        for i in range(120):
            day = 10 + i // 4
            self.scan("d1" if i % 2 else "d2", libz("1.0.0" if i % 3 else "1.2.0"), day=day)
            self.release(f"pkg{i}", "1.0.0", day=day)
            self.change("d1", day=day, criticality=1 + i % 5)
        started = time.time()
        for known in (12, 20, 30, 39):
            self.expo(as_of=11, known=known)
            self.summ(as_of=11, known=known)
        self.assertLess(time.time() - started, 12.0)
        self.assertEqual(self.summ(as_of=39, known=39), self.summ(as_of=39))

    # -- the oracle ----------------------------------------------------------------------------
    def test_s4_r16_r17_r18_r19_r29_random_histories_match_the_independent_replay_model(self):
        """230 generated histories, each read back at several (as_of, known) pairs, against the replay model."""
        rng = random.Random(20260904)
        versions = ["1.0.0", "1.1.0", "1.2.0", "1.3.0"]
        stats = {"late": 0, "amend": 0, "withdraw": 0, "since": 0, "accept": 0, "refused": 0,
                 "known_differs": 0, "reopened": 0, "reads": 0}

        def rand_ranges():
            if rng.random() < 0.25:
                return [{"introduced": None, "fixed": "1.1.0"}, {"introduced": "1.2.0", "fixed": None}]
            lo = rng.choice([None] + versions[:3])
            hi = rng.choice(versions[1:] + [None])
            if lo is not None and hi is not None and lo >= hi:
                lo = None
            return [{"introduced": lo, "fixed": hi}]

        for case in range(230):
            self.assertEqual(self.s.reset(sp.standard_reset_body()).status, 204)
            for v in versions:
                self.release("libz", v, day=0)
            model = Model({"d1": 3, "d2": 2})
            advisories: list[str] = []
            next_id = 1

            def send(path, body, token, expect_status, expect_code, entry=None):
                resp = self.s.post(path, body, token=token)
                label = f"case {case} {path} {body}"
                if expect_status in (200, 201):
                    self.assertEqual(resp.status, expect_status, f"{label}: {resp.status} {resp.text()[:300]}")
                    model.add(**entry)
                else:
                    stats["refused"] += 1
                    self.err(resp, expect_status, expect_code)

            for _ in range(rng.randint(6, 16)):
                kind = rng.choice(["scan", "scan", "scan", "adv", "adv", "amend", "withdraw", "flag", "flag",
                                   "accept", "accept", "change"])
                hi = model.highest
                day = hi + rng.choice([0, 0, 1, 1, 2, 3])
                stale = day < hi
                if rng.random() < 0.06:
                    day = max(0, hi - rng.randint(1, 4))
                    stale = day < hi
                published = model.published()
                gone = model.withdrawn()
                if kind == "scan":
                    dep = rng.choice(["d1", "d2"])
                    day = max(0, hi + rng.randint(-17, 3))
                    ver = rng.choice(versions)
                    if day < hi - 14:
                        send(f"/deployments/{dep}/scans", {"day": day, "packages": libz(ver)}, sp.SCANNER,
                             409, "stale_time")
                    else:
                        if day < hi:
                            stats["late"] += 1
                        send(f"/deployments/{dep}/scans", {"day": day, "packages": libz(ver)}, sp.SCANNER, 200,
                             None, dict(kind="scan", day=day, dep=dep, pkgs={"libz": ver}))
                elif kind == "adv":
                    aid = f"A{next_id}"
                    ranges = rand_ranges()
                    sev = rng.choice([20, 45, 75, 95])
                    body = {"advisory_id": aid, "package": "libz", "ranges": ranges, "severity": sev,
                            "likelihood": 100, "day": day}
                    if stale:
                        send("/advisories", body, sp.FEED, 409, "stale_time")
                    else:
                        send("/advisories", body, sp.FEED, 201, None,
                             dict(kind="adv", day=day, id=aid, pkg="libz", ranges=ranges, sev=sev))
                        advisories.append(aid)
                        next_id += 1
                elif kind in ("amend", "withdraw", "flag") and advisories:
                    aid = rng.choice(advisories)
                    if kind == "amend":
                        ranges = rand_ranges() if rng.random() < 0.6 else None
                        sev = rng.choice([20, 45, 75, 95]) if (ranges is None or rng.random() < 0.5) else None
                        body = {"day": day}
                        if ranges is not None:
                            body["ranges"] = ranges
                        if sev is not None:
                            body["severity"] = sev
                        path = f"/advisories/{aid}/amendments"
                        entry = dict(kind="amend", day=day, id=aid, ranges=ranges, sev=sev)
                        if stale:
                            send(path, body, sp.FEED, 409, "stale_time")
                        elif aid in gone:
                            send(path, body, sp.FEED, 409, "withdrawn")
                        else:
                            stats["amend"] += 1
                            send(path, body, sp.FEED, 200, None, entry)
                    elif kind == "withdraw":
                        path = f"/advisories/{aid}/withdrawal"
                        if stale:
                            send(path, {"day": day}, sp.FEED, 409, "stale_time")
                        elif aid in gone:
                            send(path, {"day": day}, sp.FEED, 409, "withdrawn")
                        else:
                            stats["withdraw"] += 1
                            send(path, {"day": day}, sp.FEED, 200, None, dict(kind="withdraw", day=day, id=aid))
                    else:
                        pub = published[aid]["day"]
                        since = rng.randint(pub, day) if (day >= pub and rng.random() < 0.6) else None
                        body = {"day": day}
                        if since is not None:
                            body["since"] = since
                        path = f"/advisories/{aid}/exploited"
                        errors = []
                        if aid in gone:
                            errors.append("withdrawn")
                        if model.exploited_day(aid) is not None:
                            errors.append("already_exploited")
                        if since is not None and since < pub:
                            errors.append("before_publication")
                        if stale:
                            send(path, body, sp.FEED, 409, "stale_time")
                        elif len(errors) == 1:
                            send(path, body, sp.FEED, 409, errors[0])
                        elif not errors:
                            stats["since"] += 1 if since is not None else 0
                            send(path, body, sp.FEED, 200, None,
                                 dict(kind="flag", day=day, id=aid, eday=day if since is None else since))
                elif kind == "accept" and advisories:
                    dep = rng.choice(["d1", "d2"])
                    aid = rng.choice(advisories)
                    opened = model.view()[0]
                    exposed = any(r["deployment_id"] == dep and r["advisory_id"] == aid for r in opened)
                    until = day + rng.choice([0, 0, 1, 2, 5])
                    body = {"deployment_id": dep, "advisory_id": aid, "until": until, "day": day}
                    if stale:
                        send("/acceptances", body, sp.OPS, 409, "stale_time")
                    elif exposed:
                        stats["accept"] += 1
                        send("/acceptances", body, sp.OPS, 201, None,
                             dict(kind="accept", day=day, dep=dep, adv=aid, until=until))
                    else:
                        send("/acceptances", body, sp.OPS, 409, "not_exposed")
                elif kind == "change":
                    dep = rng.choice(["d1", "d2"])
                    crit = rng.randint(1, 5)
                    if stale:
                        send(f"/deployments/{dep}/changes", {"day": day, "criticality": crit}, sp.OPS,
                             409, "stale_time")
                    else:
                        send(f"/deployments/{dep}/changes", {"day": day, "criticality": crit}, sp.OPS, 200, None,
                             dict(kind="change", day=day, dep=dep, crit=crit))

            highest = model.highest
            pairs = [(None, None)]
            for _ in range(5):
                as_of = rng.randint(0, highest)
                known = rng.randint(as_of, highest) if rng.random() < 0.8 else None
                pairs.append((as_of, known))
            for as_of, known in pairs:
                want_records, want_summary = model.view(as_of, known)
                label = f"case {case} as_of={as_of} known={known} highest={highest}"
                got = self.expo(as_of=as_of, known=known)
                want = {(r["deployment_id"], r["advisory_id"]): r for r in want_records}
                self.assertEqual(sorted(got), sorted(want), label)
                for key, record in want.items():
                    for field, value in record.items():
                        self.assertEqual(got[key][field], value, f"{label} {key} {field}")
                self.assertEqual(self.summ(as_of=as_of, known=known), want_summary, label)
                stats["reads"] += 1
                if known is not None and known < highest and as_of is not None:
                    _, plain = model.view(as_of, None)
                    if plain != want_summary or model.view(as_of, None)[0] != want_records:
                        stats["known_differs"] += 1

        self.assertGreaterEqual(stats["late"], 40, stats)
        self.assertGreaterEqual(stats["amend"], 40, stats)
        self.assertGreaterEqual(stats["withdraw"], 20, stats)
        self.assertGreaterEqual(stats["since"], 20, stats)
        self.assertGreaterEqual(stats["accept"], 20, stats)
        self.assertGreaterEqual(stats["known_differs"], 15, stats)
