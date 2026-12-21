"""Spec-derived Stage 3 tests: what a package requires on a deployment, top-level packages, `via` (R9-R12, R37, R38)."""
from __future__ import annotations

import random

import spec_support as sp
from s3_support import S3Test, rq


P = "plain"


class ViaSpecTest(S3Test):

    def world(self, releases, running, scan_day=1):
        """releases: [(eco, pkg, ver, requires)]; running: {dep: [(eco, pkg, ver)]}; one advisory per package."""
        for eco, pkg, ver, requires in releases:
            self.rel(pkg, ver, requires=requires, ecosystem=eco)
        every = {(e, p) for entries in running.values() for e, p, _ in entries}
        self.cover_all(sorted(every))
        for dep, entries in running.items():
            self.scan(dep, [{"ecosystem": e, "package": p, "version": v} for e, p, v in entries],
                      day=scan_day)

    def test_s3_r10_r11_r12_r38_spec_example_via_two_clients(self):
        """libz required by api and worker: libz's via lists both, in package order; clients are top-level."""
        self.world(
            [(P, "libz", "1.4.0", []), (P, "api", "1.0.0", [rq("libz", None, "2.0.0")]),
             (P, "worker", "1.0.0", [rq("libz", "1.0.0", None)])],
            {"d1": [(P, "libz", "1.4.0"), (P, "api", "1.0.0"), (P, "worker", "1.0.0")]})
        exps = self.exposures_by("deployment_id=d1")
        e = exps[("d1", "A-plain-libz")]
        self.assertEqual(e["via"], ["api", "worker"])
        self.assertEqual(e["package"], "libz")
        self.assertEqual(e["version"], "1.4.0")
        self.assertEqual(exps[("d1", "A-plain-api")]["via"], ["api"])
        self.assertEqual(exps[("d1", "A-plain-worker")]["via"], ["worker"])

    def test_s3_r10_r11_top_level_package_without_requirements_reaches_itself(self):
        """A package nobody requires is top-level: its via is itself, even when it requires nothing."""
        self.world([(P, "libz", "1.0.0", [])], {"d1": [(P, "libz", "1.0.0")]})
        self.assertEqual(self.via_of("d1"), {(P, "libz"): ["libz"]})

    def test_s3_r10_r11_chain_diamond_and_names_in_package_order(self):
        """Following requirements transitively; no repeats; sorted as strings, not as numbers."""
        names = ["z", "z-1", "z1", "a2", "a10"]
        rel = [(P, n, "1.0.0", [rq("mid", None, None)]) for n in names]
        rel.append((P, "mid", "1.0.0", [rq("libz", None, None), rq("alt", None, None)]))
        rel.append((P, "alt", "1.0.0", [rq("libz", None, None)]))
        rel.append((P, "libz", "1.0.0", []))
        run = [(P, n, "1.0.0") for n in names + ["mid", "alt", "libz"]]
        self.world(rel, {"d1": run})
        via = self.via_of("d1")
        expected = ["a10", "a2", "z", "z-1", "z1"]
        self.assertEqual(sorted(names), expected)
        self.assertEqual(via[(P, "libz")], expected)
        self.assertEqual(via[(P, "alt")], expected)
        self.assertEqual(via[(P, "mid")], expected)
        for n in names:
            self.assertEqual(via[(P, n)], [n])

    def test_s3_r9_r37_listing_not_holding_makes_a_requirement(self):
        """A package requires another when its release lists it, whether or not the range holds."""
        # api requires libz below 1.1.0 but the deployment runs libz 1.5.0: the requirement does not hold
        self.world(
            [(P, "api", "1.0.0", [rq("libz", None, "1.1.0")]), (P, "libz", "1.5.0", [])],
            {"d1": [(P, "api", "1.0.0"), (P, "libz", "1.5.0")]})
        self.assertEqual(self.via_of("d1"), {(P, "api"): ["api"], (P, "libz"): ["api"]})

    def test_s3_r37_r38_requirement_on_a_package_not_run_is_ignored(self):
        """Requirements between packages the deployment runs only: a missing package makes no edge."""
        self.world(
            [(P, "api", "1.0.0", [rq("ghost", None, None), rq("libz", None, None)]),
             (P, "libz", "1.0.0", []), (P, "ghost", "1.0.0", [rq("libz", None, None)])],
            {"d1": [(P, "api", "1.0.0"), (P, "libz", "1.0.0")],
             "d2": [(P, "libz", "1.0.0")]})
        self.assertEqual(self.via_of("d1"), {(P, "api"): ["api"], (P, "libz"): ["api"]})
        # ghost is released, requires libz, but d2 does not run it; libz alone is top-level on d2
        self.assertEqual(self.via_of("d2"), {(P, "libz"): ["libz"]})

    def test_s3_r10_r11_cycles_and_unreachable_packages_have_empty_via(self):
        """Packages that require each other and are required by nothing outside have no top-level package."""
        self.world(
            [(P, "a", "1.0.0", [rq("b", None, None)]), (P, "b", "1.0.0", [rq("a", None, None)]),
             (P, "c", "1.0.0", [rq("a", None, None)]), (P, "x", "1.0.0", [rq("y", None, None)]),
             (P, "y", "1.0.0", [rq("x", None, None)])],
            {"d1": [(P, "a", "1.0.0"), (P, "b", "1.0.0"), (P, "c", "1.0.0")],
             "d2": [(P, "x", "1.0.0"), (P, "y", "1.0.0")]})
        self.assertEqual(self.via_of("d1"), {(P, "a"): ["c"], (P, "b"): ["c"], (P, "c"): ["c"]})
        resp = self.s.get("/exposures?deployment_id=d2", token=sp.OPS).json()["exposures"]
        self.assertEqual(len(resp), 2)
        for e in resp:
            self.assertEqual(e["via"], [], e)

    def test_s3_r10_r37_via_follows_the_release_the_deployment_runs(self):
        """Requirements belong to the release run: after an upgrade the requirement is gone, so is the edge."""
        self.world(
            [(P, "api", "1.0.0", [rq("libz", None, None)]), (P, "api", "2.0.0", []),
             (P, "libz", "1.0.0", [])],
            {"d1": [(P, "api", "1.0.0"), (P, "libz", "1.0.0")]})
        self.assertEqual(self.via_of("d1")[(P, "libz")], ["api"])
        self.scan("d1", [{"package": "api", "version": "2.0.0"}, {"package": "libz", "version": "1.0.0"}], day=2)
        self.assertEqual(self.via_of("d1")[(P, "libz")], ["libz"])
        self.scan("d1", [{"package": "api", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], day=3)
        self.assertEqual(self.via_of("d1")[(P, "libz")], ["api"])

    def test_s3_r10_r37_via_is_per_deployment(self):
        """The same package has its own via on every deployment, for ops and for the team alike."""
        self.world(
            [(P, "api", "1.0.0", [rq("libz", None, None)]), (P, "libz", "1.0.0", [])],
            {"d1": [(P, "api", "1.0.0"), (P, "libz", "1.0.0")], "d2": [(P, "libz", "1.0.0")]})
        self.assertEqual(self.via_of("d1")[(P, "libz")], ["api"])
        self.assertEqual(self.via_of("d2")[(P, "libz")], ["libz"])
        self.assertEqual(self.via_of("d1", token=sp.TEAM1)[(P, "libz")], ["api"])
        self.assertEqual(self.via_of("d2", token=sp.TEAM2)[(P, "libz")], ["libz"])

    def test_s3_r9_r37_same_version_written_differently_keeps_requirements(self):
        """The release of the version run is found by sameness: wren build metadata, heron trailing zero."""
        self.rel("api", "1.0.0", requires=[rq("libz", None, None)], ecosystem="wren")
        self.rel("libz", "1.0.0", ecosystem="wren")
        self.rel("tool", "2.0", requires=[rq("libz", None, None)], ecosystem="heron")
        self.rel("libz", "1.0", ecosystem="heron")
        self.cover_all([("wren", "api"), ("wren", "libz"), ("heron", "tool"), ("heron", "libz")])
        self.scan("d1", [{"ecosystem": "wren", "package": "api", "version": "1.0.0+local.9"},
                         {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
                         {"ecosystem": "heron", "package": "tool", "version": "2.0.0"},
                         {"ecosystem": "heron", "package": "libz", "version": "1.0.0"}], day=1)
        via = self.via_of("d1")
        self.assertEqual(via[("wren", "libz")], ["api"])
        self.assertEqual(via[("heron", "libz")], ["tool"])

    def test_s3_r10_r11_requirements_stay_inside_the_ecosystem(self):
        """A requirement names a package of the release's own ecosystem; same name elsewhere is another package."""
        self.world(
            [("wren", "app", "1.0.0", [rq("libz", None, None)]), ("wren", "libz", "1.0.0", []),
             ("crane", "libz", "1.0.0", []), ("crane", "tool", "1.0.0", [rq("libz", None, None)])],
            {"d1": [("wren", "app", "1.0.0"), ("crane", "libz", "1.0.0")],
             "d2": [("wren", "app", "1.0.0"), ("wren", "libz", "1.0.0"),
                    ("crane", "libz", "1.0.0"), ("crane", "tool", "1.0.0")]})
        # d1 runs wren app and crane libz: the wren requirement on libz is not on crane libz
        self.assertEqual(self.via_of("d1"), {("wren", "app"): ["app"], ("crane", "libz"): ["libz"]})
        v2 = self.via_of("d2")
        self.assertEqual(v2[("wren", "libz")], ["app"])
        self.assertEqual(v2[("crane", "libz")], ["tool"])
        self.assertEqual(v2[("crane", "tool")], ["tool"])
        self.assertEqual(v2[("wren", "app")], ["app"])

    def test_s3_r10_r12_via_present_on_every_exposure_and_empty_scan(self):
        """Every exposure carries `via` (a list), also on later pages; a deployment running nothing has none."""
        self.world([(P, "libz", "1.0.0", [])], {"d1": [(P, "libz", "1.0.0")], "d2": [(P, "libz", "1.0.0")]})
        page = self.exposures_page(limit=1)
        self.assertEqual(len(page["exposures"]), 1)
        self.assertEqual(page["exposures"][0]["via"], ["libz"])
        page2 = self.exposures_page(limit=1, after="d1/A-plain-libz")
        self.assertEqual(page2["exposures"][0]["deployment_id"], "d2")
        self.assertEqual(page2["exposures"][0]["via"], ["libz"])
        self.scan("d1", [], day=2)
        self.assertEqual(self.exposure_list(query="deployment_id=d1"), [])

    def test_s3_r9_r10_r11_r37_r38_randomized_via_oracle(self):
        """250 generated requirement graphs: `via` equals an independent breadth-first computation."""
        rng = random.Random(20260901)
        names = ["a", "b", "c", "d", "e", "f"]
        for case in range(250):
            self.assertEqual(self.s.reset(sp_reset()).status, 204)
            eco_of = {n: rng.choice(["plain", "wren"]) for n in names}
            versions = {n: sorted(rng.sample(["1.0.0", "2.0.0", "3.0.0"], rng.randint(1, 3))) for n in names}
            lists = {}
            for n in names:
                for v in versions[n]:
                    reqs = []
                    others = [m for m in names if m != n]
                    for m in rng.sample(others, rng.choice([0, 0, 1, 1, 2, 3])):
                        lo = rng.choice([None, "1.0.0", "2.0.0"])
                        hi = rng.choice([None, "3.0.0", "9.0.0"]) if lo is None else rng.choice(["3.0.0", "9.0.0"])
                        reqs.append(rq(m, lo, hi))
                    lists[(n, v)] = [r["package"] for r in reqs]
                    self.rel(n, v, requires=reqs, ecosystem=eco_of[n])
            running = {}
            for d in ("d1", "d2"):
                run = {n: rng.choice(versions[n]) for n in names if rng.random() < 0.7}
                running[d] = run
            self.cover_all([(eco_of[n], n) for d in running for n in running[d]])
            for d, run in running.items():
                self.scan(d, [{"ecosystem": eco_of[n], "package": n, "version": v}
                              for n, v in sorted(run.items())], day=1)
            for d, run in running.items():
                # oracle written from the spec sentences: edge P -> Q when P's release run lists Q, both run
                # (same ecosystem: Q is named in P's ecosystem, so Q must run in that ecosystem)
                edges = {n: [q for q in lists[(n, run[n])] if q in run and eco_of[q] == eco_of[n]]
                         for n in run}
                required = {q for n in run for q in edges[n]}
                tops = sorted(n for n in run if n not in required)
                got = self.via_of(d)
                self.assertEqual(sorted(p for _, p in got), sorted(run), f"case {case} {d}")
                for n in run:
                    reach = set()
                    for t in tops:
                        seen, todo = {t}, [t]
                        while todo:
                            x = todo.pop()
                            for y in edges[x]:
                                if y not in seen:
                                    seen.add(y)
                                    todo.append(y)
                        if n in seen:
                            reach.add(t)
                    self.assertEqual(got[(eco_of[n], n)], sorted(reach),
                                     f"case {case} {d} {n}: running={run} lists="
                                     f"{ {k: lists[(k, run[k])] for k in run} } eco={eco_of}")


def sp_reset():
    from s3_support import reset_body
    return reset_body()
