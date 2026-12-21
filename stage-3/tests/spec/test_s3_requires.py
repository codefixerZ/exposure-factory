"""Spec-derived Stage 3 tests: release `requires` (R3-R8, R36)."""
from __future__ import annotations

import uuid

import spec_support as sp
from s3_support import S3Test, rq


class RequiresSpecTest(S3Test):

    def test_s3_r3_r4_example_release_with_requires_is_shown(self):
        """The release example of the spec is accepted and the record shows `requires` as given."""
        body = {"ecosystem": "wren", "package": "app", "version": "2.1.0", "day": 3,
                "requires": [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}]}
        resp = self.s.post("/releases", body, token=sp.FEED)
        self.assertEqual(resp.status, 201, resp.text())
        self.assertEqual(resp.json(), {"release": body})

    def test_s3_r5_r8_release_without_requires_shows_empty_list(self):
        """A release without `requires` shows `[]`; an explicit empty list is accepted and shows `[]`."""
        r1 = self.rel("libz", "1.0.0").json()["release"]
        self.assertEqual(r1["requires"], [])
        r2 = self.rel("libz", "1.1.0", requires=[]).json()["release"]
        self.assertEqual(r2["requires"], [])
        r3 = self.rel("libw", "1.0.0", ecosystem="wren").json()["release"]
        self.assertEqual(r3, {"ecosystem": "wren", "package": "libw", "version": "1.0.0",
                              "day": 0, "requires": []})

    def test_s3_r3_r6_requirement_ranges_kept_as_published(self):
        """Requirement ranges are shown as published: spelling, null bounds, order of the list."""
        reqs = [rq("zeta", "1.0.0+b1", "2.0.0-rc.1"), rq("alpha", None, "3.0.0+x"),
                rq("mid", "0.1.0", None), rq("any", None, None)]
        rec = self.rel("app", "1.0.0", requires=reqs, ecosystem="wren").json()["release"]
        self.assertEqual(rec["requires"], reqs)

    def test_s3_r3_up_to_ten_requirements(self):
        """Ten requirements are accepted, eleven are `422 validation_failed`."""
        ten = [rq(f"p{i}", "1.0.0", "2.0.0") for i in range(10)]
        rec = self.rel("app", "1.0.0", requires=ten).json()["release"]
        self.assertEqual(rec["requires"], ten)
        eleven = ten + [rq("p10", "1.0.0", "2.0.0")]
        self.err(self.s.post("/releases", {"package": "app", "version": "1.1.0", "day": 0,
                                           "requires": eleven}, token=sp.FEED), 422, "validation_failed")
        self.rel("app", "1.1.0", requires=ten)  # the refusal changed nothing

    def test_s3_r3_r6_r7_invalid_requires_is_422(self):
        """Malformed `requires` bodies are `422 validation_failed` and change nothing."""
        good = rq("libz", "1.0.0", "2.0.0")
        bad_bodies = {
            "string": "libz",
            "object": {"package": "libz"},
            "number": 3,
            "entry not object": ["libz"],
            "entry without range": [{"package": "libz"}],
            "entry without package": [{"range": {"introduced": None, "fixed": None}}],
            "entry extra field": [{"package": "libz", "range": {"introduced": None, "fixed": None},
                                   "note": "x"}],
            "package uppercase": [rq("Libz", "1.0.0", "2.0.0")],
            "package empty": [rq("", "1.0.0", "2.0.0")],
            "package leading dash": [rq("-libz", "1.0.0", "2.0.0")],
            "package 65 chars": [rq("a" * 65, "1.0.0", "2.0.0")],
            "package number": [{"package": 5, "range": {"introduced": None, "fixed": None}}],
            "range not object": [{"package": "libz", "range": "1.0.0"}],
            "range extra field": [{"package": "libz", "range": {"introduced": None, "fixed": None,
                                                                 "x": 1}}],
            "range bound number": [{"package": "libz", "range": {"introduced": 1, "fixed": None}}],
            "bound not a plain version": [rq("libz", "1.0", "2.0.0")],
            "bound leading zero": [rq("libz", "01.0.0", None)],
            "bound 10 digits": [rq("libz", None, "1234567890.0.0")],
            "bounds equal": [rq("libz", "1.0.0", "1.0.0")],
            "introduced newer than fixed": [rq("libz", "2.0.0", "1.0.0")],
            "own package": [rq("app", "1.0.0", "2.0.0")],
            "package twice": [good, rq("libz", "3.0.0", "4.0.0")],
            "package twice identical": [good, good],
        }
        for name, requires in bad_bodies.items():
            resp = self.s.post("/releases", {"package": "app", "version": "1.0.0", "day": 0,
                                             "requires": requires}, token=sp.FEED)
            self.assertEqual(resp.status, 422, f"{name}: {resp.status} {resp.text()[:300]}")
            self.assertEqual(resp.json()["error"]["code"], "validation_failed", name)
        self.rel("app", "1.0.0", requires=[good])  # nothing of the above was stored

    def test_s3_r3_r6_ranges_in_the_ecosystems_order(self):
        """Requirement ranges are written and ordered in the release's ecosystem."""
        def post(eco, lo, hi, version="1.0.0", package="app"):
            body = {"package": package, "version": version, "day": 0,
                    "requires": [rq("libz", lo, hi)]}
            if eco is not None:
                body["ecosystem"] = eco
            return self.s.post("/releases", body, token=sp.FEED)

        # plain: pre-release text is not a version; wren: it is, and orders below the release
        self.err(post(None, "1.0.0-rc.1", "1.0.0"), 422, "validation_failed")
        self.assertEqual(post("wren", "1.0.0-rc.1", "1.0.0").status, 201)
        self.err(post("wren", "1.0.0", "1.0.0-rc.1", package="app2"), 422, "validation_failed")
        self.err(post("wren", "1.0.0+a", "1.0.0+b", package="app3"), 422, "validation_failed")  # same version
        # heron: "1.0" and "1.0.0" are the same version; epoch beats release
        self.err(post("heron", "1.0", "1.0.0"), 422, "validation_failed")
        self.assertEqual(post("heron", "1.0", "1.0.1").status, 201)
        self.assertEqual(post("heron", "1!0.1", None, package="app2").status, 201)
        self.err(post("heron", "1!0.1", "2.0", package="app3"), 422, "validation_failed")
        self.err(post("heron", "1.0-3", None, package="app4"), 422, "validation_failed")
        # crane: epoch and revision
        self.assertEqual(post("crane", "1.2-3", "1.2-4").status, 201)
        self.assertEqual(post("crane", "1:0.1", None, package="app2").status, 201)
        self.err(post("crane", "1.2-4", "1.2-3", package="app3"), 422, "validation_failed")
        self.err(post("crane", "1:0.1", "2.0", package="app4"), 422, "validation_failed")
        # a bound longer than 64 characters is refused
        self.err(post("crane", "1." + "a" * 70, None, package="app6"), 422, "validation_failed")

    def test_s3_r3_r7_bad_requires_refused_before_already_released(self):
        """A body check precedes the state check: a duplicate release with bad `requires` is 422."""
        self.rel("app", "1.0.0")
        resp = self.s.post("/releases", {"package": "app", "version": "1.0.0", "day": 0,
                                         "requires": [rq("app", None, None)]}, token=sp.FEED)
        self.err(resp, 422, "validation_failed")
        self.err(self.s.post("/releases", {"package": "app", "version": "1.0.0", "day": 0,
                                           "requires": [rq("libz", None, None)]}, token=sp.FEED),
                 409, "already_released")
        self.assertEqual(self.s.post("/releases", {"package": "app", "version": "1.1.0", "day": 0,
                                           "requires": [rq("libz", None, None)]}, token=sp.FEED).status, 201)

    def test_s3_r7_requirement_on_own_name_in_other_ecosystem_is_still_own_package(self):
        """A package is its ecosystem and name: a wren release may not require wren `app` itself."""
        self.err(self.s.post("/releases", {"ecosystem": "wren", "package": "app", "version": "1.0.0",
                                           "day": 0, "requires": [rq("app", None, None)]},
                             token=sp.FEED), 422, "validation_failed")
        self.assertEqual(self.s.post("/releases", {"ecosystem": "wren", "package": "app", "version": "1.0.0",
                                                   "day": 0, "requires": [rq("libz", None, None)]},
                                     token=sp.FEED).status, 201)

    def test_s3_r3_r36_requirement_on_unreleased_package_accepted(self):
        """The named package need not have a release: 201, and the record keeps the requirement."""
        reqs = [rq("not-yet-released", "1.0.0", "2.0.0"), rq("never", None, None)]
        rec = self.rel("app", "1.0.0", requires=reqs).json()["release"]
        self.assertEqual(rec["requires"], reqs)
        # and the package it names can be released later, without any effect on the first release
        self.rel("not-yet-released", "1.5.0")
        again = self.s.post("/releases", {"package": "app", "version": "1.0.0", "day": 0},
                            token=sp.FEED)
        self.err(again, 409, "already_released")

    def test_s3_r3_r5_duplicate_release_keeps_the_first_requires(self):
        """A refused duplicate release changes nothing: the first release's requirements stay."""
        self.rel("app", "1.0.0", requires=[rq("libz", None, "2.0.0")])
        self.rel("libz", "1.0.0")
        self.err(self.s.post("/releases", {"package": "app", "version": "1.0.0", "day": 0},
                             token=sp.FEED), 409, "already_released")
        self.advisory("A1", "app", [{"introduced": None, "fixed": "9.0.0"}], day=0)
        self.advisory("A2", "libz", [{"introduced": None, "fixed": "9.0.0"}], day=0)
        self.scan("d1", [{"package": "app", "version": "1.0.0"},
                         {"package": "libz", "version": "1.0.0"}], day=0)
        self.assertEqual(self.via_of("d1"), {("plain", "app"): ["app"], ("plain", "libz"): ["app"]})

    def test_s3_r3_r8_replayed_release_returns_first_response(self):
        """The same request with the same key repeats the first response; a different body is a key reuse."""
        key = uuid.uuid4().hex
        body = {"package": "app", "version": "1.0.0", "day": 2,
                "requires": [rq("libz", "1.0.0", "2.0.0")]}
        first = self.s.post("/releases", body, token=sp.FEED, key=key)
        self.assertEqual(first.status, 201)
        again = self.s.post("/releases", body, token=sp.FEED, key=key)
        self.assertEqual((again.status, again.json()), (201, first.json()))
        other = dict(body, requires=[])
        self.err(self.s.post("/releases", other, token=sp.FEED, key=key), 409, "idempotency_key_reuse")
        # a refused request is repeated as refused
        bad = {"package": "app2", "version": "1.0.0", "day": 2, "requires": [rq("app2", None, None)]}
        k2 = uuid.uuid4().hex
        f = self.s.post("/releases", bad, token=sp.FEED, key=k2)
        self.err(f, 422, "validation_failed")
        g = self.s.post("/releases", bad, token=sp.FEED, key=k2)
        self.assertEqual((g.status, g.json()), (f.status, f.json()))

    def test_s3_r3_requires_release_stays_feed_only(self):
        """Callers other than the feed still cannot publish releases, whatever the body holds."""
        body = {"package": "app", "version": "1.0.0", "day": 0, "requires": [rq("libz", None, None)]}
        for token in (sp.OPS, sp.SCANNER, sp.TEAM1):
            self.err(self.s.post("/releases", body, token=token), 403, "forbidden")
        self.err(self.s.post("/releases", body, token="nope"), 401, "unauthenticated")
        self.err(self.s.post("/releases", body, token=None), 401, "unauthenticated")
        self.assertEqual(self.s.post("/releases", body, token=sp.FEED).status, 201)

    def test_s3_r3_requires_release_day_rules_unchanged(self):
        """A release with `requires` obeys day rules: stale_time refuses and changes nothing."""
        self.rel("clock", "1.0.0", day=5)
        resp = self.s.post("/releases", {"package": "app", "version": "1.0.0", "day": 4,
                                         "requires": [rq("libz", None, None)]}, token=sp.FEED)
        self.err(resp, 409, "stale_time")
        self.rel("app", "1.0.0", day=5, requires=[rq("libz", None, None)])
        self.assertEqual(self.s.post("/releases", {"package": "app", "version": "1.0.0", "day": 5}, token=sp.FEED).status, 409)
