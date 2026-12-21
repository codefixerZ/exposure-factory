"""Spec-derived Stage 4 tests: exposures by moment, late scans (R16-R26, R48)."""
from __future__ import annotations

import spec_support as sp
from s4_support import S4Test

OLD = [{"introduced": "1.0.0", "fixed": "1.2.0"}]


def libz(version):
    return [{"package": "libz", "version": version}]


def run(version):
    return [{"ecosystem": "plain", "package": "libz", "version": version}]


def brief(e):
    return (e["opened_day"], e["fix_by"], e["version"])


class MomentsSpecTest(S4Test):

    # -- late scans change earlier days ------------------------------------------
    def test_s4_r16_r19_r21_r25_r48_a_late_scan_that_is_still_vulnerable_moves_opened_day_back(self):
        """Day 5 reports 1.0.0; a scan of day 3 accepted later reports 1.1.0: the exposure runs from day 3."""
        self.setup_libz(severity=50, scan_day=5)
        self.assertEqual(brief(self.expo()[("d1", "A1")]), (5, 95, "1.0.0"))
        self.scan("d1", libz("1.1.0"), day=3)
        self.assertEqual(self.expo(as_of=2), {})
        self.assertEqual(brief(self.expo(as_of=3)[("d1", "A1")]), (3, 93, "1.1.0"))
        self.assertEqual(brief(self.expo(as_of=4)[("d1", "A1")]), (3, 93, "1.1.0"))
        self.assertEqual(brief(self.expo(as_of=5)[("d1", "A1")]), (3, 93, "1.0.0"))
        self.assertEqual(brief(self.expo()[("d1", "A1")]), (3, 93, "1.0.0"))
        self.assertEqual(self.summ(as_of=3)["open_exposures"], 1)

    def test_s4_r19_r25_r48_a_late_clean_scan_between_two_vulnerable_ones_makes_two_exposures(self):
        """Day 2 and day 6 report 1.0.0, a scan of day 4 accepted last reports 1.2.0: exposed on 2-3, again from 6."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.0.0"), day=2)
        self.scan("d1", libz("1.0.0"), day=6)
        self.assertEqual(brief(self.expo(as_of=5)[("d1", "A1")]), (2, 92, "1.0.0"))
        self.scan("d1", libz("1.2.0"), day=4)
        self.assertEqual(brief(self.expo(as_of=3)[("d1", "A1")]), (2, 92, "1.0.0"))
        self.assertEqual(self.expo(as_of=4), {})
        self.assertEqual(self.expo(as_of=5), {})
        self.assertEqual(brief(self.expo(as_of=6)[("d1", "A1")]), (6, 96, "1.0.0"))
        self.assertEqual(brief(self.expo()[("d1", "A1")]), (6, 96, "1.0.0"))

    def test_s4_r21_r25_r48_a_late_vulnerable_scan_before_a_clean_one_shows_a_closed_past_exposure(self):
        """Day 5 clean, day 3 vulnerable (accepted later): exposed on days 3-4, not from day 5, nothing now."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.2.0"), day=5)
        self.assertEqual(self.expo(as_of=4), {})
        self.scan("d1", libz("1.0.0"), day=3)
        self.assertEqual(self.expo(), {})
        self.assertEqual(self.expo(as_of=5), {})
        self.assertEqual(brief(self.expo(as_of=3)[("d1", "A1")]), (3, 93, "1.0.0"))
        self.assertEqual(brief(self.expo(as_of=4)[("d1", "A1")]), (3, 93, "1.0.0"))
        self.assertEqual(self.summ(as_of=4), {"day": 4, "open_exposures": 1, "overdue": 0,
                                              "exploited_open": 0, "risk": 150})
        self.assertEqual(self.summ()["open_exposures"], 0)
        self.assertEqual(self.summ(as_of=5)["open_exposures"], 0)

    def test_s4_r17_r19_two_scans_of_one_day_are_ordered_by_acceptance(self):
        """The one accepted last is what the deployment runs at the end of the day."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.0.0"), day=6)
        self.scan("d1", libz("1.2.0"), day=6)
        self.assertEqual(self.expo(), {})
        self.scan("d2", libz("1.2.0"), day=6)
        self.scan("d2", libz("1.1.0"), day=6)
        got = self.expo()
        self.assertEqual(sorted(got), [("d2", "A1")])
        self.assertEqual(brief(got[("d2", "A1")]), (6, 96, "1.1.0"))
        self.assertEqual(self.deployment("d1")["packages"], run("1.2.0"))
        self.assertEqual(self.deployment("d2")["packages"], run("1.1.0"))

    def test_s4_r17_r19_an_exposure_that_stops_and_holds_again_within_a_day_is_a_new_one(self):
        """Two amendments of day 6: first leaves the version outside, second brings it back: opened_day 6."""
        self.setup_libz(severity=50, scan_day=4)
        self.amend("A1", day=6, ranges=[{"introduced": "1.1.0", "fixed": "1.2.0"}])
        self.amend("A1", day=6, ranges=OLD)
        self.assertEqual(brief(self.expo()[("d1", "A1")]), (6, 96, "1.0.0"))
        self.assertEqual(brief(self.expo(as_of=5)[("d1", "A1")]), (4, 94, "1.0.0"))

    def test_s4_r17_r19_the_other_order_keeps_one_exposure(self):
        """The first amendment of day 6 widens, the second narrows back: held at every moment, opened_day 4."""
        self.setup_libz(severity=50, scan_day=4)
        self.amend("A1", day=6, ranges=[{"introduced": "1.0.0", "fixed": "1.3.0"}])
        self.amend("A1", day=6, ranges=OLD)
        self.assertEqual(brief(self.expo()[("d1", "A1")]), (4, 94, "1.0.0"))

    def test_s4_r18_r19_an_amendment_that_still_covers_the_version_keeps_the_exposure_open_since(self):
        """Widening the range of an advisory the deployment is already exposed to keeps `opened_day`."""
        self.setup_libz(severity=50, scan_day=4)
        self.amend("A1", day=8, ranges=[{"introduced": None, "fixed": "2.0.0"}])
        self.assertEqual(brief(self.expo()[("d1", "A1")]), (4, 94, "1.0.0"))

    def test_s4_r18_r19_a_scan_that_repeats_the_running_version_keeps_opened_day(self):
        """A later scan reporting the same vulnerable version does not reopen the exposure."""
        self.setup_libz(severity=50, scan_day=4)
        self.scan("d1", libz("1.0.0"), day=9)
        self.scan("d1", libz("1.0.0"), day=11)
        self.assertEqual(brief(self.expo()[("d1", "A1")]), (4, 94, "1.0.0"))

    def test_s4_r19_a_closed_exposure_that_holds_again_is_new(self):
        """Fixed on day 6, vulnerable again on day 9: opened_day 9; day 5 still shows the first."""
        self.setup_libz(severity=50, scan_day=4)
        self.scan("d1", libz("1.2.0"), day=6)
        self.scan("d1", libz("1.1.0"), day=9)
        self.assertEqual(brief(self.expo()[("d1", "A1")]), (9, 99, "1.1.0"))
        self.assertEqual(brief(self.expo(as_of=5)[("d1", "A1")]), (4, 94, "1.0.0"))
        self.assertEqual(self.expo(as_of=7), {})

    # -- rule 5 by the day read -----------------------------------------------
    def test_s4_r20_fix_by_uses_the_severity_on_the_day_read_at_every_boundary(self):
        """opened_day stays 4; fix_by is 4 plus 7, 30, 90 or 180 by the severity at the day read."""
        self.setup_libz(severity=50, scan_day=4)
        steps = [(10, 90, 7), (11, 89, 30), (12, 70, 30), (13, 69, 90), (14, 40, 90),
                 (15, 39, 180), (16, 0, 180), (17, 100, 7)]
        for day, severity, days in steps:
            self.amend("A1", day=day, severity=severity)
        self.assertEqual(self.expo(as_of=9)[("d1", "A1")]["fix_by"], 94)
        for day, severity, days in steps:
            got = self.expo(as_of=day)[("d1", "A1")]
            self.assertEqual((got["opened_day"], got["fix_by"]), (4, 4 + days), f"as_of {day} severity {severity}")
        self.assertEqual(self.expo()[("d1", "A1")]["fix_by"], 11)
        self.assertTrue(self.expo()[("d1", "A1")]["overdue"])

    def test_s4_r20_overdue_is_the_day_read_above_fix_by_not_equal(self):
        """Opened day 4 with severity 95: fix_by 11. Day 11 is not overdue, day 12 is."""
        self.setup_libz(severity=95, scan_day=4)
        self.raise_day(12)
        at11, at12 = self.expo(as_of=11)[("d1", "A1")], self.expo(as_of=12)[("d1", "A1")]
        self.assertEqual((at11["fix_by"], at11["overdue"]), (11, False))
        self.assertEqual((at12["fix_by"], at12["overdue"]), (11, True))
        self.assertEqual(self.summ(as_of=11), {"day": 11, "open_exposures": 1, "overdue": 0,
                                               "exploited_open": 0, "risk": 3 * 95})
        self.assertEqual(self.summ(), {"day": 12, "open_exposures": 1, "overdue": 1,
                                       "exploited_open": 0, "risk": 3 * 95 * 5})

    def test_s4_r20_an_amendment_to_a_higher_severity_makes_an_old_exposure_overdue(self):
        """Opened day 4 at severity 50 (fix_by 94); severity 95 on day 12 gives fix_by 11, overdue on day 12."""
        self.setup_libz(severity=50, scan_day=4)
        self.amend("A1", day=12, severity=95)
        before, after = self.expo(as_of=11)[("d1", "A1")], self.expo(as_of=12)[("d1", "A1")]
        self.assertEqual((before["fix_by"], before["overdue"]), (94, False))
        self.assertEqual((after["fix_by"], after["overdue"]), (11, True))
        self.assertEqual(self.summ(as_of=12)["risk"], 3 * 95 * 5)
        self.assertEqual(self.summ(as_of=11)["risk"], 3 * 50)

    def test_s4_r16_r20_an_amendment_to_a_lower_severity_gives_more_time(self):
        """Opened day 4 at severity 95: fix_by 11 and overdue on day 12; severity 10 on day 13 gives fix_by 184."""
        self.setup_libz(severity=95, scan_day=4)
        self.amend("A1", day=13, severity=10)
        self.assertTrue(self.expo(as_of=12)[("d1", "A1")]["overdue"])
        now = self.expo()[("d1", "A1")]
        self.assertEqual((now["fix_by"], now["overdue"]), (184, False))
        self.assertEqual(self.summ()["risk"], 3 * 10)
        self.assertEqual(self.summ(as_of=12)["risk"], 3 * 95 * 5)

    def test_s4_r16_weights_use_criticality_and_severity_of_the_day_read(self):
        """Criticality changes (stage 1) and severity amendments both apply by day in `risk`."""
        self.setup_libz(severity=50, scan_day=4)
        self.change("d1", day=6, criticality=5)
        self.amend("A1", day=8, severity=85)
        self.raise_day(40)
        self.assertEqual(self.summ(as_of=5)["risk"], 3 * 50)
        self.assertEqual(self.summ(as_of=6)["risk"], 5 * 50)
        self.assertEqual(self.summ(as_of=8)["risk"], 5 * 85)
        self.assertEqual(self.summ(as_of=34)["risk"], 5 * 85)
        self.assertEqual(self.summ(as_of=35)["risk"], 5 * 85 * 5)
        self.assertEqual(self.summ()["risk"], 5 * 85 * 5)

    def test_s4_r16_r21_now_is_the_same_as_reading_the_highest_day(self):
        """GET without `as_of` equals `as_of` set to the highest accepted day, for exposures and summary."""
        self.setup_libz(severity=50, scan_day=4)
        self.scan("d2", libz("1.1.0"), day=7)
        self.scan("d1", libz("1.1.0"), day=9)
        self.scan("d2", libz("1.0.0"), day=2)
        self.flag_since("A1", day=10, since=5)
        self.assertEqual(self.read("/exposures", extra="limit=500"), self.read("/exposures", as_of=10, extra="limit=500"))
        self.assertEqual(self.summ(), self.summ(as_of=10))
        self.assertEqual(self.summ()["day"], 10)

    # -- deployments as they run -----------------------------------------------
    def test_s4_r25_r26_r48_deployment_reads_follow_the_last_scan_up_to_the_day(self):
        """Late scan of day 4 after the scan of day 6: current record is day 6's; as_of 5 shows day 4's."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.0.0"), day=2)
        self.scan("d1", libz("1.2.0"), day=6)
        late = self.scan("d1", libz("1.1.0"), day=4)
        shown = late.json()["deployment"]
        self.assertEqual((shown["packages"], shown["last_scan_day"]), (run("1.2.0"), 6))
        now = self.deployment("d1")
        self.assertEqual((now["packages"], now["last_scan_day"]), (run("1.2.0"), 6))
        for as_of, packages, last in ((1, [], None), (2, run("1.0.0"), 2), (3, run("1.0.0"), 2),
                                      (4, run("1.1.0"), 4), (5, run("1.1.0"), 4), (6, run("1.2.0"), 6)):
            got = self.read("/deployments/d1", as_of=as_of)["deployment"]
            self.assertEqual((got["packages"], got["last_scan_day"]), (packages, last), f"as_of {as_of}")

    def test_s4_r26_last_scan_day_is_the_highest_scan_day_of_the_deployment(self):
        """A late scan never lowers it; a late first scan sets it."""
        self.setup_libz(severity=50, scan_day=None)
        self.assertIsNone(self.deployment("d1")["last_scan_day"])
        self.raise_day(20)
        self.scan("d1", libz("1.0.0"), day=8)
        self.assertEqual(self.deployment("d1")["last_scan_day"], 8)
        self.scan("d1", libz("1.1.0"), day=12)
        self.scan("d1", libz("1.0.0"), day=9)
        self.assertEqual(self.deployment("d1")["last_scan_day"], 12)
        self.scan("d1", libz("1.0.0"), day=12)
        self.assertEqual(self.deployment("d1")["last_scan_day"], 12)
        self.assertEqual(self.deployment("d2")["last_scan_day"], None)
        self.assertEqual(self.deployment("d1")["packages"], run("1.0.0"))

    def test_s4_r25_r48_a_late_scan_changes_the_deployment_only_until_the_later_scan(self):
        """A late empty list: the deployment runs nothing on days 3 and 4, and again 1.0.0 from day 5."""
        self.setup_libz(severity=50, scan_day=None)
        self.scan("d1", libz("1.0.0"), day=2)
        self.scan("d1", libz("1.0.0"), day=5)
        self.scan("d1", [], day=3)
        self.assertEqual(self.deployment("d1")["packages"], run("1.0.0"))
        self.assertEqual(self.expo(as_of=2)[("d1", "A1")]["opened_day"], 2)
        self.assertEqual(self.expo(as_of=3), {})
        self.assertEqual(self.expo(as_of=4), {})
        got = self.expo(as_of=5)[("d1", "A1")]
        self.assertEqual(brief(got), (5, 95, "1.0.0"))
        self.assertEqual(brief(self.expo()[("d1", "A1")]), (5, 95, "1.0.0"))
