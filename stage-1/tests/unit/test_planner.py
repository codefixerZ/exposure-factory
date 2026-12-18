"""Unit tests for the stage-1 planner (R8, R9, R88, R90, R108-R112, R134)."""
from __future__ import annotations

import importlib.util
import pathlib
import sys

import pytest

PLANNER_PATH = pathlib.Path(__file__).resolve().parents[2] / "planner.py"
SPEC = importlib.util.spec_from_file_location("stage1_planner", PLANNER_PATH)
planner = importlib.util.module_from_spec(SPEC)
sys.modules["stage1_planner"] = planner
SPEC.loader.exec_module(planner)


def version_tuple(value: str) -> tuple[int, int, int]:
    return tuple(int(part) for part in value.split("."))


class FakeStore:
    """Read-only Store matching the planner helpers in decisions.md."""

    def __init__(self, deployments=None, advisories=None, releases=None,
                 exposures=None, running=None):
        self.deployments = deployments or {}
        self.advisories = advisories or {}
        self._releases = releases or {}
        self._exposures = exposures or []
        self._running = running or {}

    def released_versions(self, package):
        return list(self._releases.get(package, []))

    def version_older(self, left, right):
        return version_tuple(left) < version_tuple(right)

    def covered(self, version, ranges):
        value = version_tuple(version)
        for one in ranges:
            introduced, fixed = one.get("introduced"), one.get("fixed")
            if introduced is not None and value < version_tuple(introduced):
                continue
            if fixed is not None and value >= version_tuple(fixed):
                continue
            return True
        return False

    def open_exposure_rows(self):
        return list(self._exposures)

    def windowed(self, deployment_id, day):
        return day % 7 in self.deployments[deployment_id]["windows"]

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


def exposure(deployment_id, advisory_id, package, version, fix_by=30):
    return {
        "deployment_id": deployment_id,
        "advisory_id": advisory_id,
        "package": package,
        "version": version,
        "opened_day": 0,
        "fix_by": fix_by,
        "exploited": False,
        "overdue": False,
    }


def test_reference_policy_ranks_by_weight_and_uses_oldest_closer():
    store = FakeStore(
        deployments={
            "d1": {"criticality": 3, "windows": [0]},
            "d2": {"criticality": 5, "windows": [0]},
        },
        advisories={
            "A1": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
            "A2": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 80, "likelihood": 0, "exploited_day": None},
        },
        releases={"libz": ["1.0.0", "1.1.0", "1.2.0", "1.3.0"]},
        exposures=[
            exposure("d1", "A1", "libz", "1.0.0"),
            exposure("d2", "A2", "libz", "1.0.0"),
        ],
        running={"d1": {"libz": "1.0.0"}, "d2": {"libz": "1.0.0"}},
    )
    plan = planner.build_plan(store, 0, 1, policy="reference")
    assert plan == [{"deployment_id": "d2", "package": "libz", "version": "1.2.0"}]


def test_reference_tie_breaks_by_deployment_then_advisory():
    store = FakeStore(
        deployments={
            "d2": {"criticality": 3, "windows": [0]},
            "d1": {"criticality": 3, "windows": [0]},
        },
        advisories={
            "A1": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={"libz": ["1.0.0", "1.2.0"]},
        exposures=[
            exposure("d2", "A1", "libz", "1.0.0"),
            exposure("d1", "A1", "libz", "1.0.0"),
        ],
        running={"d1": {"libz": "1.0.0"}, "d2": {"libz": "1.0.0"}},
    )
    plan = planner.build_plan(store, 0, 2, policy="reference")
    assert [upgrade["deployment_id"] for upgrade in plan] == ["d1", "d2"]


def test_reference_skips_deployment_outside_window_and_uses_zero_slots():
    store = FakeStore(
        deployments={"d1": {"criticality": 3, "windows": [1]}},
        advisories={
            "A1": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={"libz": ["1.0.0", "1.2.0"]},
        exposures=[exposure("d1", "A1", "libz", "1.0.0")],
        running={"d1": {"libz": "1.0.0"}},
    )
    assert planner.build_plan(store, 0, 10, policy="reference") == []
    assert planner.build_plan(store, 1, 0, policy="reference") == []


def test_improved_policy_closes_multiple_advisories_with_one_version():
    store = FakeStore(
        deployments={"d1": {"criticality": 3, "windows": [0]}},
        advisories={
            "A1": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
            "A2": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.3.0"}],
                   "severity": 40, "likelihood": 0, "exploited_day": None},
            "A3": {"package": "libz", "ranges": [{"introduced": "1.2.0", "fixed": "1.4.0"}],
                   "severity": 70, "likelihood": 0, "exploited_day": None},
        },
        releases={"libz": ["1.0.0", "1.2.0", "1.3.0", "1.4.0"]},
        exposures=[
            exposure("d1", "A1", "libz", "1.0.0"),
            exposure("d1", "A2", "libz", "1.0.0"),
        ],
        running={"d1": {"libz": "1.0.0"}},
    )
    plan = planner.build_plan(store, 0, 5, policy="improved")
    assert plan == [{"deployment_id": "d1", "package": "libz", "version": "1.4.0"}]


def test_improved_policy_spends_spare_slots_on_rule3_upgrades():
    store = FakeStore(
        deployments={
            "d1": {"criticality": 3, "windows": [0]},
            "d2": {"criticality": 2, "windows": [0]},
        },
        advisories={
            "A1": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
            "A2": {"package": "libq", "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={"libz": ["1.0.0", "1.2.0", "1.3.0"], "libq": ["1.0.0", "2.0.0", "2.1.0"]},
        exposures=[exposure("d1", "A1", "libz", "1.0.0")],
        running={"d1": {"libz": "1.0.0", "libq": "2.0.0"},
                 "d2": {"libz": "1.2.0"}},
    )
    plan = planner.build_plan(store, 0, 4, policy="improved")
    pairs = {(upgrade["deployment_id"], upgrade["package"]): upgrade["version"]
             for upgrade in plan}
    assert pairs[("d1", "libz")] == "1.3.0"
    assert pairs[("d1", "libq")] == "2.1.0"
    assert pairs[("d2", "libz")] == "1.3.0"
    assert len(plan) == 3


def test_improved_policy_falls_back_when_guard_sees_a_broken_candidate(monkeypatch):
    store = FakeStore(
        deployments={"d1": {"criticality": 3, "windows": [0]}},
        advisories={
            "A1": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={"libz": ["1.0.0", "1.2.0"]},
        exposures=[exposure("d1", "A1", "libz", "1.0.0")],
        running={"d1": {"libz": "1.0.0"}},
    )
    monkeypatch.setattr(planner, "_improved_plan",
                        lambda store, day, slots: [{"deployment_id": "d1",
                                                    "package": "libz", "version": "0.9.0"}])
    plan = planner.build_plan(store, 0, 1, policy="improved")
    assert plan == [{"deployment_id": "d1", "package": "libz", "version": "1.2.0"}]


def test_guard_rejects_rules_3_and_4_violations():
    store = FakeStore(
        deployments={"d1": {"criticality": 3, "windows": [0]}},
        advisories={
            "A1": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={"libz": ["1.0.0", "1.2.0"]},
        exposures=[exposure("d1", "A1", "libz", "1.0.0")],
        running={"d1": {"libz": "1.0.0"}},
    )
    assert not planner._valid_plan(store, 0, 1, [])
    assert not planner._valid_plan(store, 0, 1, [
        {"deployment_id": "d1", "package": "libz", "version": "1.2.0"},
        {"deployment_id": "d1", "package": "libz", "version": "1.2.0"},
    ])
    assert not planner._valid_plan(store, 0, 1, [
        {"deployment_id": "d1", "package": "libz", "version": "1.1.0"},
    ])


def test_improved_policy_is_default(monkeypatch):
    store = FakeStore(
        deployments={"d1": {"criticality": 3, "windows": [0]}},
        advisories={
            "A1": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={"libz": ["1.0.0", "1.2.0", "1.3.0"]},
        exposures=[exposure("d1", "A1", "libz", "1.0.0")],
        running={"d1": {"libz": "1.0.0"}},
    )
    monkeypatch.delenv("EXPOSURE_PLANNER", raising=False)
    assert planner.build_plan(store, 0, 1)[0]["version"] == "1.3.0"


def test_policy_selection_is_switchable(monkeypatch):
    store = FakeStore(
        deployments={"d1": {"criticality": 3, "windows": [0]}},
        advisories={
            "A1": {"package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                   "severity": 50, "likelihood": 0, "exploited_day": None},
        },
        releases={"libz": ["1.0.0", "1.2.0", "1.3.0"]},
        exposures=[exposure("d1", "A1", "libz", "1.0.0")],
        running={"d1": {"libz": "1.0.0"}},
    )
    monkeypatch.setenv("EXPOSURE_PLANNER", "reference")
    assert planner.build_plan(store, 0, 1)[0]["version"] == "1.2.0"
    monkeypatch.setenv("EXPOSURE_PLANNER", "improved")
    assert planner.build_plan(store, 0, 1)[0]["version"] == "1.3.0"
