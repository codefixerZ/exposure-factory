"""Unit tests for item 3-graph: package dependency graph helpers (R9-R12, R38)."""
from __future__ import annotations

import pathlib
import sys

STAGE_DIR = pathlib.Path(__file__).resolve().parents[2]
if str(STAGE_DIR) not in sys.path:
    sys.path.insert(0, str(STAGE_DIR))

import graph  # noqa: E402
import versions  # noqa: E402


def make_requires(table):
    """Build a requires_of callable from {(ecosystem, package, version): [...]}."""
    def requires_of(ecosystem, package, version):
        return list(table.get((ecosystem, package, version), []))
    return requires_of


def req(package, introduced=None, fixed=None):
    return {"package": package,
            "range": {"introduced": introduced, "fixed": fixed}}


def covered(ecosystem, version, ranges):
    return versions.covered(ecosystem, version, ranges)


# -- R10, R11, R38: top-level packages and via --------------------------------

def test_r10_r11_r12_diamond_via_is_sorted_without_repeats():
    running = {
        ("wren", "api"): "2.0.0",
        ("wren", "worker"): "2.0.0",
        ("wren", "shared"): "1.0.0",
        ("wren", "libz"): "1.4.0",
    }
    requires = make_requires({
        ("wren", "api", "2.0.0"): [req("shared"), req("libz")],
        ("wren", "worker", "2.0.0"): [req("shared"), req("libz")],
        ("wren", "shared", "1.0.0"): [req("libz")],
        ("wren", "libz", "1.4.0"): [],
    })
    result = graph.via_map(running, requires)
    assert result == {
        ("wren", "api"): ["api"],
        ("wren", "worker"): ["worker"],
        ("wren", "shared"): ["api", "worker"],
        ("wren", "libz"): ["api", "worker"],
    }
    assert result[("wren", "libz")] == ["api", "worker"]
    assert len(result[("wren", "libz")]) == len(set(result[("wren", "libz")]))


def test_r38_top_level_when_no_other_running_package_requires_it():
    running = {
        ("wren", "app"): "1.0.0",
        ("wren", "libz"): "1.0.0",
        ("wren", "orphan"): "1.0.0",
    }
    requires = make_requires({
        ("wren", "app", "1.0.0"): [req("libz")],
    })
    result = graph.via_map(running, requires)
    assert result[("wren", "app")] == ["app"]
    assert result[("wren", "orphan")] == ["orphan"]
    assert result[("wren", "libz")] == ["app"]


def test_r10_edge_exists_even_when_requirement_does_not_hold():
    # libz 1.0.0 is outside app's range, but app still lists it: libz is not
    # top-level and app is its only via.
    running = {
        ("wren", "app"): "1.0.0",
        ("wren", "libz"): "1.0.0",
    }
    requires = make_requires({
        ("wren", "app", "1.0.0"): [req("libz", "2.0.0", "3.0.0")],
    })
    result = graph.via_map(running, requires)
    assert result[("wren", "libz")] == ["app"]
    assert result[("wren", "app")] == ["app"]


def test_r10_cycle_without_top_level_has_empty_via():
    running = {
        ("wren", "alpha"): "1.0.0",
        ("wren", "beta"): "1.0.0",
    }
    requires = make_requires({
        ("wren", "alpha", "1.0.0"): [req("beta")],
        ("wren", "beta", "1.0.0"): [req("alpha")],
    })
    result = graph.via_map(running, requires)
    assert result == {("wren", "alpha"): [], ("wren", "beta"): []}


def test_r10_top_level_reaches_into_cycle():
    running = {
        ("wren", "root"): "1.0.0",
        ("wren", "alpha"): "1.0.0",
        ("wren", "beta"): "1.0.0",
    }
    requires = make_requires({
        ("wren", "root", "1.0.0"): [req("alpha")],
        ("wren", "alpha", "1.0.0"): [req("beta")],
        ("wren", "beta", "1.0.0"): [req("alpha")],
    })
    result = graph.via_map(running, requires)
    assert result[("wren", "root")] == ["root"]
    assert result[("wren", "alpha")] == ["root"]
    assert result[("wren", "beta")] == ["root"]


def test_r11_order_is_by_package_name_not_insertion_order():
    running = {
        ("wren", "zeta"): "1.0.0",
        ("wren", "alpha"): "1.0.0",
        ("wren", "mid"): "1.0.0",
        ("wren", "libz"): "1.0.0",
    }
    requires = make_requires({
        ("wren", "zeta", "1.0.0"): [req("mid")],
        ("wren", "alpha", "1.0.0"): [req("mid")],
        ("wren", "mid", "1.0.0"): [req("libz")],
    })
    result = graph.via_map(running, requires)
    assert result[("wren", "libz")] == ["alpha", "zeta"]
    assert result[("wren", "mid")] == ["alpha", "zeta"]


def test_r10_ecosystems_do_not_link_same_named_package():
    running = {
        ("wren", "app"): "1.0.0",
        ("wren", "libz"): "1.0.0",
        ("crane", "libz"): "1.0",
    }
    requires = make_requires({
        ("wren", "app", "1.0.0"): [req("libz")],
    })
    result = graph.via_map(running, requires)
    assert result[("wren", "libz")] == ["app"]
    assert result[("crane", "libz")] == ["libz"]


def test_r10_requirement_on_package_not_run_adds_no_edge():
    running = {
        ("wren", "app"): "1.0.0",
    }
    requires = make_requires({
        ("wren", "app", "1.0.0"): [req("missing")],
    })
    result = graph.via_map(running, requires)
    assert result == {("wren", "app"): ["app"]}


def test_r10_empty_deployment_returns_empty_map():
    assert graph.via_map({}, make_requires({})) == {}


# -- R9: requirements hold ----------------------------------------------------

def test_r9_requirement_holds_when_required_package_in_range():
    running = {
        ("wren", "app"): "2.0.0",
        ("wren", "libz"): "1.5.0",
    }
    requires = make_requires({
        ("wren", "app", "2.0.0"): [req("libz", "1.0.0", "2.0.0")],
    })
    assert graph.requirements_hold(
        running, requires, covered, {("wren", "app")}) is True


def test_r9_requirement_does_not_hold_outside_range():
    running = {
        ("wren", "app"): "2.0.0",
        ("wren", "libz"): "2.0.0",
    }
    requires = make_requires({
        ("wren", "app", "2.0.0"): [req("libz", "1.0.0", "2.0.0")],
    })
    assert graph.requirements_hold(
        running, requires, covered, {("wren", "app")}) is False


def test_r9_requirement_does_not_hold_when_package_not_run():
    running = {("wren", "app"): "2.0.0"}
    requires = make_requires({
        ("wren", "app", "2.0.0"): [req("libz", "1.0.0", None)],
    })
    assert graph.requirements_hold(
        running, requires, covered, {("wren", "app")}) is False


def test_r9_unchecked_requirement_is_ignored():
    running = {
        ("wren", "app"): "1.0.0",
        ("wren", "libz"): "1.0.0",
    }
    requires = make_requires({
        ("wren", "app", "1.0.0"): [req("libz", "9.0.0", None)],
    })
    assert graph.requirements_hold(
        running, requires, covered, set()) is True
    assert graph.requirements_hold(
        running, requires, covered, {("wren", "other")}) is True


def test_r9_requirement_on_upgraded_package_is_checked():
    # app was not upgraded, but libz was: app's requirement on libz is checked.
    running = {
        ("wren", "app"): "1.0.0",
        ("wren", "libz"): "1.0.0",
    }
    requires = make_requires({
        ("wren", "app", "1.0.0"): [req("libz", "1.0.0", "2.0.0")],
    })
    assert graph.requirements_hold(
        running, requires, covered, {("wren", "libz")}) is True
    running_bad = {
        ("wren", "app"): "1.0.0",
        ("wren", "libz"): "2.0.0",
    }
    assert graph.requirements_hold(
        running_bad, requires, covered, {("wren", "libz")}) is False


def test_r9_multiple_requirements_all_must_hold():
    running = {
        ("wren", "app"): "2.0.0",
        ("wren", "libz"): "1.5.0",
        ("wren", "util"): "3.0.0",
    }
    requires = make_requires({
        ("wren", "app", "2.0.0"): [
            req("libz", "1.0.0", "2.0.0"),
            req("util", "1.0.0", "2.0.0"),
        ],
    })
    assert graph.requirements_hold(
        running, requires, covered, {("wren", "app")}) is False
    running[("wren", "util")] = "1.9.0"
    assert graph.requirements_hold(
        running, requires, covered, {("wren", "app")}) is True


def test_r9_uses_ecosystem_specific_ordering():
    running = {
        ("crane", "app"): "1.0-1",
        ("crane", "libz"): "1.10+dfsg.1",
    }
    requires = make_requires({
        ("crane", "app", "1.0-1"): [req("libz", "1.2", "1.11")],
    })
    assert graph.requirements_hold(
        running, requires, covered, {("crane", "app")}) is True


def test_r9_no_requirements_always_holds():
    running = {("plain", "app"): "1.0.0"}
    assert graph.requirements_hold(
        running, make_requires({}), covered, {("plain", "app")}) is True
