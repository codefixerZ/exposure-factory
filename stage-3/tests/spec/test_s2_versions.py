"""Spec-derived Stage 2 tests: Version syntax, equivalence, and ordering (R14-R46, R87-R88)."""
from __future__ import annotations

import spec_support as sp


class VersionsSpecTest(sp.SpecTest):

    def _assert_strictly_ordered(self, ecosystem: str, versions: list[str]) -> None:
        """Verify v[0] < v[1] < ... < v[n-1] via advisory range bounds and exposure checks."""
        for v in versions:
            self.release("ordpkg", v, day=0, ecosystem=ecosystem)
        for idx in range(len(versions) - 1):
            older, newer = versions[idx], versions[idx + 1]
            aid = f"ORD-{ecosystem}-{idx}"
            # introduced=older, fixed=newer must be accepted (proves older < newer)
            self.advisory(
                aid, "ordpkg", [{"introduced": older, "fixed": newer}],
                severity=50, day=0, ecosystem=ecosystem,
            )
            # Reversed range (introduced=newer, fixed=older) must be rejected with 422
            bad = self.s.post("/advisories", {
                "advisory_id": f"REV-{ecosystem}-{idx}", "ecosystem": ecosystem,
                "package": "ordpkg",
                "ranges": [{"introduced": newer, "fixed": older}],
                "severity": 50, "likelihood": 0, "day": 0,
            }, token=sp.FEED)
            self.err(bad, 422, "validation_failed")
            # Scanning older exposes d1 to aid; scanning newer does not
            self.scan("d1", [{"ecosystem": ecosystem, "package": "ordpkg", "version": older}], day=0)
            self.scan("d2", [{"ecosystem": ecosystem, "package": "ordpkg", "version": newer}], day=0)
            exps_d1 = {e["advisory_id"] for e in self.exposure_list(query="deployment_id=d1")}
            exps_d2 = {e["advisory_id"] for e in self.exposure_list(query="deployment_id=d2")}
            self.assertIn(aid, exps_d1, f"{ecosystem}: expected {older} inside [{older}, {newer})")
            self.assertNotIn(aid, exps_d2, f"{ecosystem}: expected {newer} outside [{older}, {newer})")

    def test_s2_r14_r15_r19_r20_version_validation_length_64_and_numbers(self):
        """Max 64 chars, ASCII only, numbers <= 9 digits with no leading zeros (except 0)."""
        # Exactly 64 chars valid in wren; 65 chars rejected
        v64 = "1.0.0+" + ("a" * 58)
        self.assertEqual(len(v64), 64)
        self.release("lenpkg", v64, day=0, ecosystem="wren")

        v65 = "1.0.0+" + ("a" * 59)
        self.assertEqual(len(v65), 65)
        self.err(self.s.post("/releases", {
            "ecosystem": "wren", "package": "lenpkg", "version": v65, "day": 0,
        }, token=sp.FEED), 422, "validation_failed")

        # 65-char version also rejected in advisory range and scan
        self.err(self.s.post("/advisories", {
            "advisory_id": "A-LEN", "ecosystem": "wren", "package": "lenpkg",
            "ranges": [{"introduced": None, "fixed": v65}],
            "severity": 50, "likelihood": 0, "day": 0,
        }, token=sp.FEED), 422, "validation_failed")
        self.err(self.s.post("/deployments/d1/scans", {
            "day": 0, "packages": [{"ecosystem": "wren", "package": "lenpkg", "version": v65}],
        }, token=sp.SCANNER), 422, "validation_failed")

        # 9-digit number accepted; 10-digit number rejected; leading zero rejected; non-ASCII rejected
        self.release("numpkg", "999999999.0.0", day=0, ecosystem="plain")
        for eco, bad_v in [
            ("plain", "1000000000.0.0"),
            ("plain", "01.0.0"),
            ("plain", "1.00.0"),
            ("wren", "1.0.0-01"),
            ("wren", "1.0.0-1000000000"),
            ("wren", "1.0.0-\u00e9"),
            ("heron", "01!1.0"),
            ("heron", "1.00"),
            ("heron", "1000000000.0"),
            ("crane", "01:1.0"),
            ("crane", "1000000000:1.0"),
            ("crane", "1.1234567890"),
        ]:
            r = self.s.post("/releases", {
                "ecosystem": eco, "package": "badnum", "version": bad_v, "day": 0,
            }, token=sp.FEED)
            self.err(r, 422, "validation_failed")

    def test_s2_r16_r17_r18_same_version_and_verbatim_storage(self):
        """Equivalent spellings are the same version, while records preserve each request's exact text."""
        # Heron: 2.0 == 2.0.0 == 0!2.0.0.0
        self.release("libh", "2.0", day=0, ecosystem="heron")
        self.release("libh", "3.0", day=0, ecosystem="heron")
        self.err(self.s.post("/releases", {
            "ecosystem": "heron", "package": "libh", "version": "2.0.0", "day": 0,
        }, token=sp.FEED), 409, "already_released")
        self.err(self.s.post("/releases", {
            "ecosystem": "heron", "package": "libh", "version": "0!2.0.0.0", "day": 0,
        }, token=sp.FEED), 409, "already_released")

        # Advisory keeps range text as published ("0!2.0.0", "3.0.0")
        adv = self.advisory(
            "AH", "libh", [{"introduced": "0!2.0.0", "fixed": "3.0.0"}],
            severity=70, day=0, ecosystem="heron",
        ).json()["advisory"]
        self.assertEqual(adv["ranges"], [{"introduced": "0!2.0.0", "fixed": "3.0.0"}])

        # Scan with alternate spelling "2.0.0" is accepted (matches released "2.0") and stored verbatim
        sc = self.scan("d1", [{"ecosystem": "heron", "package": "libh", "version": "2.0.0"}], day=0).json()
        self.assertEqual(sc["deployment"]["packages"][0]["version"], "2.0.0")
        exps = self.exposure_list(query="ecosystem=heron")
        self.assertEqual(len(exps), 1)
        self.assertEqual(exps[0]["version"], "2.0.0")

        # Plan upgrades to the release text ("3.0")
        plan = self.plan(day=0, slots=5).json()["plan"]
        self.assertEqual(plan["upgrades"][0]["version"], "3.0")

        # Wren: build metadata ignored for equality (1.4.0 == 1.4.0+exp.7)
        self.release("libw", "1.4.0+exp.1", day=0, ecosystem="wren")
        self.err(self.s.post("/releases", {
            "ecosystem": "wren", "package": "libw", "version": "1.4.0+exp.9", "day": 0,
        }, token=sp.FEED), 409, "already_released")
        sc_w = self.scan("d2", [{"ecosystem": "wren", "package": "libw", "version": "1.4.0"}], day=0).json()
        self.assertEqual(sc_w["deployment"]["packages"][0]["version"], "1.4.0")

        # Crane: 1.2 == 0:1.2-0 == 1.02-00
        self.release("libc", "1.2", day=0, ecosystem="crane")
        self.err(self.s.post("/releases", {
            "ecosystem": "crane", "package": "libc", "version": "0:1.02-00", "day": 0,
        }, token=sp.FEED), 409, "already_released")

    def test_s2_r21_r87_plain_versions_and_range_bounds_in_advisory_ecosystem(self):
        """Plain uses MAJOR.MINOR.PATCH; advisory range bounds are validated in the advisory's ecosystem."""
        self._assert_strictly_ordered("plain", ["0.0.0", "0.9.9", "1.9.0", "1.10.0", "2.0.0"])
        # Non-plain syntax rejected in plain advisory range
        for bad in ("1.0", "1.0.0-rc.1", "1!1.0.0", "1.0-1"):
            self.err(self.s.post("/advisories", {
                "advisory_id": f"BP-{bad}", "ecosystem": "plain", "package": "libz",
                "ranges": [{"introduced": None, "fixed": bad}],
                "severity": 50, "likelihood": 0, "day": 0,
            }, token=sp.FEED), 422, "validation_failed")
        # Equal-but-differently-written bounds (introduced == fixed) rejected with 422 (R87 + §3)
        for eco, lo, hi in [
            ("wren", "1.0.0+a", "1.0.0+b"),
            ("heron", "2.0", "0!2.0.0"),
            ("crane", "1.2", "0:1.02-0"),
        ]:
            self.err(self.s.post("/advisories", {
                "advisory_id": f"EQ-{eco}", "ecosystem": eco, "package": "libz",
                "ranges": [{"introduced": lo, "fixed": hi}],
                "severity": 50, "likelihood": 0, "day": 0,
            }, token=sp.FEED), 422, "validation_failed")

    def test_s2_r22_r23_r24_r25_wren_syntax(self):
        """Wren syntax: MAJOR.MINOR.PATCH[-pre][+build], numeric pre-release must be a number."""
        valid = [
            "0.0.0",
            "1.4.0",
            "1.4.0-rc.2",
            "1.4.0+exp.7",
            "1.4.0-rc.2+exp.7",
            "2.0.0-0.alpha-1.00a+001.build-99",
        ]
        for idx, v in enumerate(valid):
            got = self.release(f"wsyn-{idx}", v, day=0, ecosystem="wren").json()["release"]
            self.assertEqual(got["version"], v)
        invalid = [
            "1.4",
            "1.4.0.0",
            "1.4.0-",
            "1.4.0+",
            "1.4.0-a..b",
            "1.4.0+a..b",
            "1.4.0-01",
            "1.4.0-alpha.00",
            "1.4.0-a_b",
            "1.4.0+a_b",
            "1.4.0~rc1",
            "01.4.0",
        ]
        for bad in invalid:
            self.err(self.s.post("/releases", {
                "ecosystem": "wren", "package": "wsyn-bad", "version": bad, "day": 0,
            }, token=sp.FEED), 422, "validation_failed")

    def test_s2_r26_r27_r28_r29_r30_wren_ordering(self):
        """Wren ordering: core, no-pre > pre, left-to-right ids (numeric > alphanumeric), build ignored."""
        self._assert_strictly_ordered("wren", [
            "1.0.0-A",
            "1.0.0-alpha",
            "1.0.0-alpha.beta",
            "1.0.0-alpha.1",
            "1.0.0-beta",
            "1.0.0-beta.2",
            "1.0.0-beta.11",
            "1.0.0-rc.1",
            "1.0.0-0",
            "1.0.0-1",
            "1.0.0-2",
            "1.0.0-10",
            "1.0.0+build.1",
            "1.0.1-0",
            "1.0.1",
        ])

    def test_s2_r31_r32_r33_r34_heron_syntax(self):
        """Heron syntax: [epoch!]1..5 numbers[a|b|rc|.post|.dev + number]."""
        valid = [
            "1",
            "2.0",
            "1.4.2",
            "1.2.3.4.5",
            "0!1.0",
            "1!0.3",
            "2.0a0",
            "2.0b1",
            "2.0rc1",
            "2.0.post3",
            "3.1.dev0",
        ]
        for idx, v in enumerate(valid):
            got = self.release(f"hsyn-{idx}", v, day=0, ecosystem="heron").json()["release"]
            self.assertEqual(got["version"], v)
        invalid = [
            "1.2.3.4.5.6",
            "2.0a1.post1",
            "2.0.dev0a1",
            "2.0-rc1",
            "2.0.a1",
            "2.0post1",
            "2.0dev0",
            "2.0rc01",
            "01!2.0",
            "!2.0",
            "2.0+local",
        ]
        for bad in invalid:
            self.err(self.s.post("/releases", {
                "ecosystem": "heron", "package": "hsyn-bad", "version": bad, "day": 0,
            }, token=sp.FEED), 422, "validation_failed")

    def test_s2_r35_r36_r37_r38_r39_heron_ordering(self):
        """Heron ordering: epoch, zero-padded release, suffix (.dev < a < b < rc < none < .post), suffix num."""
        self._assert_strictly_ordered("heron", [
            "0.9",
            "1.0.dev0",
            "1.0.dev2",
            "1.0.dev10",
            "1.0a0",
            "1.0a2",
            "1.0a10",
            "1.0b1",
            "1.0rc1",
            "1.0",
            "1.0.post0",
            "1.0.post2",
            "1.0.post10",
            "1.0.0.1",
            "9.0",
            "1!0.1",
        ])

    def test_s2_r40_r41_r42_crane_syntax(self):
        """Crane syntax: [epoch:]upstream[-revision], upstream starts with digit, digit runs <= 9."""
        valid = [
            "1.2",
            "1.2-3",
            "2:0.9~rc1-1",
            "1.10+dfsg.1",
            "0:001.002-003",
            "9:1.0+a~b.c-d+e~f09",
        ]
        for idx, v in enumerate(valid):
            got = self.release(f"csyn-{idx}", v, day=0, ecosystem="crane").json()["release"]
            self.assertEqual(got["version"], v)
        invalid = [
            "a1.0",
            "~1.0",
            "01:1.0",
            ":1.0",
            "1.0-",
            "1.0-1-2",
            "1.0_1",
            "1.0!1",
            "1.1234567890",
            "1.0-1234567890",
        ]
        for bad in invalid:
            self.err(self.s.post("/releases", {
                "ecosystem": "crane", "package": "csyn-bad", "version": bad, "day": 0,
            }, token=sp.FEED), 422, "validation_failed")

    def test_s2_r43_r44_r45_r46_r88_crane_ordering(self):
        """Crane ordering: epoch, alternating non-digit/digit runs, ~ < end < letters < . < +."""
        self._assert_strictly_ordered("crane", [
            "1.0~~",
            "1.0~",
            "1.0~rc1-1",
            "1.0~rc2-1",
            "1.0",
            "1.0-1",
            "1.0-2",
            "1.0-10",
            "1.0A",
            "1.0a",
            "1.0z",
            "1.0.0",
            "1.0+0",
            "1.2",
            "1.10",
            "1:0.1",
        ])
