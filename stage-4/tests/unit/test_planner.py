"""Unit tests for the stage-4 planner (R14, R15, R34-R52, R58, R64, R84, R85, R38, R45)."""
from __future__ import annotations

import importlib.util
import pathlib
import sys

import pytest

STAGE2_DIR = pathlib.Path(__file__).resolve().parents[2]
if str(STAGE2_DIR) not in sys.path:
    sys.path.insert(0, str(STAGE2_DIR))

import planner  # noqa: E402
import versions  # noqa: E402


class FakeStore:
    """Read-only Store matching the stage-2 planner helpers in decisions.md."""

    def __init__(self, deployments=None, advisories=None, releases=None,
                 yanked=None, freezes=None, exposures=None, running=None, requires=None,
                 accepted=None):
        self._accepted = accepted or []
        self._requires = requires or {}
        self.deployments = deployments or {}
        self.advisories = advisories or {}
        self._releases = releases or {}
        self._yanked = yanked or {}
        self._freezes = freezes or {}
        self._exposures = exposures or []
        self._running = running or {}

    def accepted_on(self, deployment_id, advisory_id, day):
        return any(d == deployment_id and a == advisory_id and start <= day <= until
                   for d, a, start, until in self._accepted)

    def requires_of(self, ecosystem, package, version):
        return list(self._requires.get((ecosystem, package, version), []))

    def released_versions(self, ecosystem, package):
        raw = list(self._releases.get((ecosystem, package), []))
        gone = self._yanked.get((ecosystem, package), [])
        kept = [v for v in raw
                if not any(versions.same_version(ecosystem, v, y) for y in gone)]
        return versions.sort_versions(ecosystem, kept)

    def version_older(self, ecosystem, left, right):
        return versions.version_older(ecosystem, left, right)

    def same_version(self, ecosystem, left, right):
        return versions.same_version(ecosystem, left, right)

    def covered(self, ecosystem, version, ranges):
        return versions.covered(ecosystem, version, ranges)

    def open_exposure_rows(self):
        return list(self._exposures)

    def windowed(self, deployment_id, day):
        return day % 7 in self.deployments[deployment_id]["windows"]

    def is_frozen(self, deployment_id, day):
        return any(start <= day <= until
                   for start, until in self._freezes.get(deployment_id, ()))

    def eligible(self, deployment_id, day):
        return self.windowed(deployment_id, day) and not self.is_frozen(deployment_id, day)

    def exposure_weight(self, row, day):
        criticality = self.deployments[row["deployment_id"]]["criticality"]
        advisory = self.advisories[row["advisory_id"]]
        weight = criticality * advisory["severity"]
        if advisory.get("exploited_day") is not None and advisory["exploited_day"] <= day:
            weight *= 10
        if day > row.get("fix_by", 10**9):
            weight *= 5
        return weight

    def deployment_packages(self, deployment_id):
        return dict(self._running.get(deployment_id, {}))


def exposure(deployment_id, advisory_id, ecosystem, package, version, fix_by=30):
    return {
        "deployment_id": deployment_id,
        "advisory_id": advisory_id,
        "ecosystem": ecosystem,
        "package": package,
        "version": version,
        "opened_day": 0,
        "fix_by": fix_by,
        "exploited": False,
        "overdue": False,
    }


def test_slot_cost_r47_r48_r52_and_canonical_equivalence():
    """R47, R48, R52: non-plain shares slots by canonical version; plain costs 1 each."""
    upgrades = [
        {"deployment_id": "d1", "ecosystem": "heron", "package": "libz", "version": "2.0"},
        {"deployment_id": "d2", "ecosystem": "heron", "package": "libz", "version": "2.0.0"},
        {"deployment_id": "d3", "ecosystem": "heron", "package": "libz", "version": "0!2.0"},
        {"deployment_id": "d4", "ecosystem": "heron", "package": "libz", "version": "2.1"},
        {"deployment_id": "d5", "ecosystem": "crane", "package": "libz", "version": "2.0"},
    ]
    assert planner.slot_cost(upgrades) == 3

    plain_upgrades = [
        {"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "2.0.0"},
        {"deployment_id": "d2", "ecosystem": "plain", "package": "libz", "version": "2.0.0"},
    ]
    assert planner.slot_cost(plain_upgrades) == 2

    wren_crane = [
        {"deployment_id": "d1", "ecosystem": "wren", "package": "liba", "version": "1.2.0+b1"},
        {"deployment_id": "d2", "ecosystem": "wren", "package": "liba", "version": "1.2.0+b2"},
        {"deployment_id": "d1", "ecosystem": "crane", "package": "libb", "version": "1.0"},
        {"deployment_id": "d2", "ecosystem": "crane", "package": "libb", "version": "0:1.0-0"},
    ]
    assert planner.slot_cost(wren_crane) == 2


def test_reference_policy_ranks_and_shares_slots_when_full_r84_r85():
    """R84, R85: reference walks by weight/dep/adv, shares open slots when slots full, skips unclosable."""
    store = FakeStore(
        deployments={
            "d1": {"criticality": 5, "windows": [0]},
            "d2": {"criticality": 4, "windows": [0]},
            "d3": {"criticality": 3, "windows": [0]},
            "d4": {"criticality": 2, "windows": [0]},
        },
        advisories={
            "A1": {"ecosystem": "heron", "package": "libz",
                   "ranges": [{"introduced": "1.0", "fixed": "2.0"}],
                   "severity": 80, "likelihood": 0, "exploited_day": None},
            "A2": {"ecosystem": "plain", "package": "libp",
                   "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                   "severity": 90, "likelihood": 0, "exploited_day": None},
            "A3": {"ecosystem": "heron", "package": "libz",
                   "ranges": [{"introduced": "1.0", "fixed": "2.0"}],
                   "severity": 60, "likelihood": 0, "exploited_day": None},
        },
        releases={
            ("heron", "libz"): ["1.0", "2.0", "2.1"],
            ("plain", "libp"): ["1.0.0", "2.0.0"],
        },
        exposures=[
            exposure("d1", "A1", "heron", "libz", "1.0"),  # weight 400 -> opens slot (heron, libz, 2.0)
            exposure("d2", "A2", "plain", "libp", "1.0.0"),  # weight 360 -> needs 2nd slot, skipped
            exposure("d3", "A3", "heron", "libz", "1.0"),  # weight 180 -> shares (heron, libz, 2.0)!
            exposure("d4", "A3", "heron", "libz", "1.0"),  # weight 120 -> shares (heron, libz, 2.0)!
        ],
        running={
            "d1": {("heron", "libz"): "1.0"},
            "d2": {("plain", "libp"): "1.0.0"},
            "d3": {("heron", "libz"): "1.0"},
            "d4": {("heron", "libz"): "1.0"},
        },
    )
    plan = planner.build_plan(store, 0, 1, policy="reference")
    assert planner.slot_cost(plan) == 1
    assert plan == [
        {"deployment_id": "d1", "ecosystem": "heron", "package": "libz", "version": "2.0"},
        {"deployment_id": "d3", "ecosystem": "heron", "package": "libz", "version": "2.0"},
        {"deployment_id": "d4", "ecosystem": "heron", "package": "libz", "version": "2.0"},
    ]


def test_reference_tie_breaks_by_deployment_then_advisory_and_uses_oldest_closer():
    store = FakeStore(
        deployments={
            "d2": {"criticality": 3, "windows": [0]},
            "d1": {"criticality": 3, "windows": [0]},
        },
        advisories={
            "A2": {"ecosystem": "wren", "package": "libz",
                   "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
            "A1": {"ecosystem": "wren", "package": "libz",
                   "ranges": [{"introduced": "1.0.0", "fixed": "1.3.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={("wren", "libz"): ["1.0.0", "1.2.0", "1.3.0", "1.4.0"]},
        exposures=[
            exposure("d2", "A2", "wren", "libz", "1.0.0"),
            exposure("d1", "A2", "wren", "libz", "1.0.0"),
            exposure("d1", "A1", "wren", "libz", "1.0.0"),
        ],
        running={
            "d1": {("wren", "libz"): "1.0.0"},
            "d2": {("wren", "libz"): "1.0.0"},
        },
    )
    plan = planner.build_plan(store, 0, 2, policy="reference")
    # d1/A1 comes before d1/A2 and d2/A2; oldest closer for A1 is 1.3.0
    assert plan[0] == {"deployment_id": "d1", "ecosystem": "wren", "package": "libz", "version": "1.3.0"}
    assert plan[1] == {"deployment_id": "d2", "ecosystem": "wren", "package": "libz", "version": "1.2.0"}


@pytest.mark.parametrize("policy", ["reference", "improved"])
def test_yanked_release_never_targeted_r58(policy):
    """R58: neither policy ever targets a yanked release, even if it is the newest or only closer."""
    store = FakeStore(
        deployments={"d1": {"criticality": 4, "windows": [0]}},
        advisories={
            "A1": {"ecosystem": "heron", "package": "libz",
                   "ranges": [{"introduced": "1.0", "fixed": "2.0"}],
                   "severity": 80, "likelihood": 0, "exploited_day": None},
        },
        releases={("heron", "libz"): ["1.0", "2.0", "2.1"]},
        yanked={("heron", "libz"): ["2.1.0"]},  # canonical equivalent of 2.1
        exposures=[exposure("d1", "A1", "heron", "libz", "1.0")],
        running={"d1": {("heron", "libz"): "1.0"}},
    )
    plan = planner.build_plan(store, 0, 5, policy=policy)
    assert plan == [{"deployment_id": "d1", "ecosystem": "heron", "package": "libz", "version": "2.0"}]

    # When ALL closing versions are yanked, plan must be empty (and valid under rule 4).
    store_all_yanked = FakeStore(
        deployments={"d1": {"criticality": 4, "windows": [0]}},
        advisories={
            "A1": {"ecosystem": "heron", "package": "libz",
                   "ranges": [{"introduced": "1.0", "fixed": "2.0"}],
                   "severity": 80, "likelihood": 0, "exploited_day": None},
        },
        releases={("heron", "libz"): ["1.0", "2.0"]},
        yanked={("heron", "libz"): ["0!2.0"]},
        exposures=[exposure("d1", "A1", "heron", "libz", "1.0")],
        running={"d1": {("heron", "libz"): "1.0"}},
    )
    assert planner.build_plan(store_all_yanked, 0, 5, policy=policy) == []


@pytest.mark.parametrize("policy", ["reference", "improved"])
def test_frozen_deployment_excluded_from_plan_r64(policy):
    """R64: a frozen deployment receives no upgrade even when day is in its windows."""
    store = FakeStore(
        deployments={
            "d1": {"criticality": 5, "windows": [0, 1, 2, 3, 4, 5, 6]},
            "d2": {"criticality": 2, "windows": [0, 1, 2, 3, 4, 5, 6]},
        },
        advisories={
            "A1": {"ecosystem": "crane", "package": "libz",
                   "ranges": [{"introduced": "1.0-1", "fixed": "2.0-1"}],
                   "severity": 80, "likelihood": 0, "exploited_day": None},
        },
        releases={("crane", "libz"): ["1.0-1", "2.0-1"]},
        freezes={"d1": [(5, 8)]},
        exposures=[
            exposure("d1", "A1", "crane", "libz", "1.0-1"),
            exposure("d2", "A1", "crane", "libz", "1.0-1"),
        ],
        running={
            "d1": {("crane", "libz"): "1.0-1"},
            "d2": {("crane", "libz"): "1.0-1"},
        },
    )
    # On frozen day 6, only d2 is upgraded.
    plan_frozen = planner.build_plan(store, 6, 2, policy=policy)
    assert [u["deployment_id"] for u in plan_frozen] == ["d2"]

    # After freeze ends on day 9, both d1 and d2 are eligible.
    plan_unfrozen = planner.build_plan(store, 9, 2, policy=policy)
    assert {u["deployment_id"] for u in plan_unfrozen} == {"d1", "d2"}


def test_improved_prefers_shared_slot_over_single_plain_when_slots_scarce():
    """With 1 slot, improved aggregates shared non-plain value across deployments."""
    store = FakeStore(
        deployments={
            "d1": {"criticality": 5, "windows": [0]},
            "d2": {"criticality": 3, "windows": [0]},
            "d3": {"criticality": 3, "windows": [0]},
            "d4": {"criticality": 3, "windows": [0]},
        },
        advisories={
            "A_plain": {"ecosystem": "plain", "package": "libp",
                        "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                        "severity": 80, "likelihood": 0, "exploited_day": None},
            "A_heron": {"ecosystem": "heron", "package": "libh",
                        "ranges": [{"introduced": "1.0", "fixed": "2.0"}],
                        "severity": 70, "likelihood": 0, "exploited_day": None},
        },
        releases={
            ("plain", "libp"): ["1.0.0", "2.0.0"],
            ("heron", "libh"): ["1.0", "2.0"],
        },
        exposures=[
            exposure("d1", "A_plain", "plain", "libp", "1.0.0"),  # weight 400
            exposure("d2", "A_heron", "heron", "libh", "1.0"),    # weight 210
            exposure("d3", "A_heron", "heron", "libh", "1.0"),    # weight 210
            exposure("d4", "A_heron", "heron", "libh", "1.0"),    # weight 210 -> total 630 in 1 slot!
        ],
        running={
            "d1": {("plain", "libp"): "1.0.0"},
            "d2": {("heron", "libh"): "1.0"},
            "d3": {("heron", "libh"): "1.0"},
            "d4": {("heron", "libh"): "1.0"},
        },
    )
    plan = planner.build_plan(store, 0, 1, policy="improved")
    assert planner.slot_cost(plan) == 1
    assert {u["deployment_id"] for u in plan} == {"d2", "d3", "d4"}
    assert all(u["ecosystem"] == "heron" and u["version"] == "2.0" for u in plan)


def test_improved_prioritizes_deployment_about_to_be_frozen():
    """Horizon lookahead prioritizes a deployment that will be frozen tomorrow."""
    store = FakeStore(
        deployments={
            "d_normal": {"criticality": 3, "windows": [0, 1, 2, 3, 4, 5, 6]},
            "d_freeze": {"criticality": 3, "windows": [0, 1, 2, 3, 4, 5, 6]},
        },
        advisories={
            "A1": {"ecosystem": "plain", "package": "libz",
                   "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                   "severity": 70, "likelihood": 0, "exploited_day": None},
        },
        releases={("plain", "libz"): ["1.0.0", "2.0.0"]},
        freezes={"d_freeze": [(1, 10)]},  # frozen for 10 days starting tomorrow
        exposures=[
            exposure("d_normal", "A1", "plain", "libz", "1.0.0"),
            exposure("d_freeze", "A1", "plain", "libz", "1.0.0"),
        ],
        running={
            "d_normal": {("plain", "libz"): "1.0.0"},
            "d_freeze": {("plain", "libz"): "1.0.0"},
        },
    )
    plan = planner.build_plan(store, 0, 1, policy="improved")
    assert plan == [{"deployment_id": "d_freeze", "ecosystem": "plain", "package": "libz", "version": "2.0.0"}]


def test_improved_closes_multiple_advisories_and_avoids_newly_opened():
    store = FakeStore(
        deployments={"d1": {"criticality": 3, "windows": [0]}},
        advisories={
            "A1": {"ecosystem": "wren", "package": "libz",
                   "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
            "A2": {"ecosystem": "wren", "package": "libz",
                   "ranges": [{"introduced": "1.0.0", "fixed": "1.3.0"}],
                   "severity": 40, "likelihood": 0, "exploited_day": None},
            "A3": {"ecosystem": "wren", "package": "libz",
                   "ranges": [{"introduced": "1.2.0", "fixed": "1.4.0"}],
                   "severity": 70, "likelihood": 0, "exploited_day": None},
        },
        releases={("wren", "libz"): ["1.0.0", "1.2.0", "1.3.0", "1.4.0"]},
        exposures=[
            exposure("d1", "A1", "wren", "libz", "1.0.0"),
            exposure("d1", "A2", "wren", "libz", "1.0.0"),
        ],
        running={"d1": {("wren", "libz"): "1.0.0"}},
    )
    plan = planner.build_plan(store, 0, 5, policy="improved")
    assert plan == [{"deployment_id": "d1", "ecosystem": "wren", "package": "libz", "version": "1.4.0"}]


def test_guard_rejects_rules_3_and_4_violations_and_falls_back(monkeypatch):
    """R49, R50, R51: guard enforces slot limits, uniqueness, yanks, freezes, and rule 4."""
    store = FakeStore(
        deployments={
            "d1": {"criticality": 3, "windows": [0]},
            "d2": {"criticality": 3, "windows": [0]},
        },
        advisories={
            "A1": {"ecosystem": "plain", "package": "libz",
                   "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={("plain", "libz"): ["1.0.0", "1.2.0"]},
        yanked={("plain", "libz"): []},
        exposures=[
            exposure("d1", "A1", "plain", "libz", "1.0.0"),
            exposure("d2", "A1", "plain", "libz", "1.0.0"),
        ],
        running={
            "d1": {("plain", "libz"): "1.0.0"},
            "d2": {("plain", "libz"): "1.0.0"},
        },
    )
    # Rule 4 violation: 0 slots used when 1 slot available and closable exposure exists.
    assert not planner._valid_plan(store, 0, 1, [])
    # Rule 3 violation: 2 plain upgrades exceed 1 slot.
    assert not planner._valid_plan(store, 0, 1, [
        {"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.2.0"},
        {"deployment_id": "d2", "ecosystem": "plain", "package": "libz", "version": "1.2.0"},
    ])
    # Rule 3 violation: duplicate (deployment_id, ecosystem, package).
    assert not planner._valid_plan(store, 0, 2, [
        {"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.2.0"},
        {"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.2.0"},
    ])
    # Fallback when _improved_plan returns an invalid plan.
    monkeypatch.setattr(
        planner, "_improved_plan",
        lambda s, d, sl: [{"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "0.9.0"}],
    )
    plan = planner.build_plan(store, 0, 1, policy="improved")
    assert plan == [{"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.2.0"}]


def test_zero_slots_and_policy_switch(monkeypatch):
    store = FakeStore(
        deployments={"d1": {"criticality": 3, "windows": [0]}},
        advisories={
            "A1": {"ecosystem": "plain", "package": "libz",
                   "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={("plain", "libz"): ["1.0.0", "1.2.0", "1.3.0"]},
        exposures=[exposure("d1", "A1", "plain", "libz", "1.0.0")],
        running={"d1": {("plain", "libz"): "1.0.0"}},
    )
    assert planner.build_plan(store, 0, 0, policy="reference") == []
    assert planner.build_plan(store, 0, 0, policy="improved") == []

    monkeypatch.delenv("EXPOSURE_PLANNER", raising=False)
    assert planner.DEFAULT_POLICY == "improved"
    assert planner.build_plan(store, 0, 1) == planner.build_plan(
        store, 0, 1, policy=planner.DEFAULT_POLICY)

    monkeypatch.setenv("EXPOSURE_PLANNER", "reference")
    assert planner.build_plan(store, 0, 1)[0]["version"] == "1.2.0"
    monkeypatch.setenv("EXPOSURE_PLANNER", "improved")
    assert planner.build_plan(store, 0, 1)[0]["version"] == "1.3.0"


def requirement_store(deployments=("d1",), ecosystem="plain"):
    """libz below 1.2.0 is exposed; api 1.0.0 needs libz below 1.2.0, api 1.1.0 needs 1.2.0 up."""
    rows = {}
    running = {}
    exposures = []
    for dep in deployments:
        running[dep] = {(ecosystem, "libz"): "1.0.0", (ecosystem, "api"): "1.0.0"}
        exposures.append(exposure(dep, "A1", ecosystem, "libz", "1.0.0"))
    return FakeStore(
        deployments={dep: {"criticality": 3, "windows": [0]} for dep in deployments},
        advisories={
            "A1": {"ecosystem": ecosystem, "package": "libz",
                   "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={(ecosystem, "libz"): ["1.0.0", "1.2.0"],
                  (ecosystem, "api"): ["1.0.0", "1.1.0"]},
        exposures=exposures,
        running=running,
        requires={
            (ecosystem, "api", "1.0.0"): [
                {"package": "libz", "range": {"introduced": "1.0.0", "fixed": "1.2.0"}}],
            (ecosystem, "api", "1.1.0"): [
                {"package": "libz", "range": {"introduced": "1.2.0", "fixed": None}}],
        },
    )


@pytest.mark.parametrize("policy", planner.POLICIES)
def test_requirements_make_an_upgrade_set_rule_3_r14(policy):
    """R14: libz alone breaks api's requirement; the plan moves api too, and needs both slots."""
    store = requirement_store()
    plan = planner.build_plan(store, 0, 2, policy=policy)
    assert sorted((u["package"], u["version"]) for u in plan) == [
        ("api", "1.1.0"), ("libz", "1.2.0")]


@pytest.mark.parametrize("policy", planner.POLICIES)
def test_rule_4_only_binds_sets_that_fit_the_slots_r15(policy):
    """R15: with one slot the two-upgrade set does not fit, so sending nothing is legal."""
    store = requirement_store()
    assert planner.build_plan(store, 0, 1, policy=policy) == []


@pytest.mark.parametrize("policy", planner.POLICIES)
def test_set_slots_are_shared_across_deployments(policy):
    """R34, R35: wren upgrades of one package to one version share a slot across deployments."""
    store = requirement_store(deployments=("d1", "d2", "d3"), ecosystem="wren")
    plan = planner.build_plan(store, 0, 2, policy=policy)
    assert planner.slot_cost(plan) == 2
    assert {u["deployment_id"] for u in plan} == {"d1", "d2", "d3"}
    assert len(plan) == 6


def test_guard_recounts_requirements_r14():
    store = requirement_store()
    alone = [{"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.2.0"}]
    both = alone + [{"deployment_id": "d1", "ecosystem": "plain", "package": "api",
                     "version": "1.1.0"}]
    assert not planner._valid_plan(store, 0, 2, alone)
    assert planner._valid_plan(store, 0, 2, both)
    assert not planner._valid_plan(store, 0, 1, both)


def test_unsatisfiable_requirement_leaves_exposure_open():
    """No release of api works with libz 1.2.0, so no legal set exists and nothing is sent."""
    store = requirement_store()
    store._requires[("plain", "api", "1.1.0")] = [
        {"package": "libz", "range": {"introduced": "1.0.0", "fixed": "1.2.0"}}]
    for policy in planner.POLICIES:
        assert all(u["package"] != "libz" for u in planner.build_plan(store, 0, 5, policy=policy))
    assert planner._valid_plan(store, 0, 5, [])
    assert planner.build_plan(store, 0, 5, policy="reference") == []


def accepted_store(accepted):
    """Two deployments exposed to A1 on libz (closed by 1.2.0); d2's libz also has a spare upgrade."""
    store = requirement_store(deployments=("d1", "d2"))
    store._accepted = accepted
    store._requires = {}
    return store


@pytest.mark.parametrize("policy", planner.POLICIES)
def test_accepted_exposure_gets_no_slot_r45(policy):
    """R45: d1's exposure is accepted on day 0, so the only slot goes to d2's."""
    store = accepted_store([("d1", "A1", 0, 10)])
    plan = planner.build_plan(store, 0, 1, policy=policy)
    assert [(u["deployment_id"], u["package"]) for u in plan] == [("d2", "libz")]


@pytest.mark.parametrize("policy", planner.POLICIES)
def test_acceptance_outside_the_day_is_ignored_r35(policy):
    """R45: an acceptance that has not started, or has ended, on the plan's day leaves the exposure listed."""
    for window in ((1, 10), (-5, -1)):
        store = accepted_store([("d1", "A1", *window)])
        plan = planner.build_plan(store, 0, 2, policy=policy)
        assert {u["deployment_id"] for u in plan} == {"d1", "d2"}


@pytest.mark.parametrize("policy", planner.POLICIES)
def test_accepted_exposure_does_not_bind_rule_4_r38(policy):
    """R38: with every exposure accepted a slot may stay unused, and the guard agrees."""
    store = accepted_store([("d1", "A1", 0, 0), ("d2", "A1", 0, 0)])
    assert planner.build_plan(store, 0, 3, policy=policy) == []
    assert planner._valid_plan(store, 0, 3, [])
    store._accepted = [("d1", "A1", 0, 0)]
    assert not planner._valid_plan(store, 0, 3, [])


def test_guard_accepts_an_incidental_close_of_an_accepted_exposure_r38():
    """R38: an upgrade chosen for another exposure may close an accepted one without harm."""
    store = accepted_store([("d1", "A1", 0, 0)])
    both = [{"deployment_id": dep, "ecosystem": "plain", "package": "libz", "version": "1.2.0"}
            for dep in ("d1", "d2")]
    assert planner._valid_plan(store, 0, 2, both)
