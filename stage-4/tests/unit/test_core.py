"""Unit tests for item 2-core: stage-2 domain store, ecosystems, versions,
strict validation, exposures, risk summary, yanks, freezes, persistence
(snapshot + WAL), idempotency records, reset, and export/import (including
stage-1 import compatibility).

Covers R1-R10, R12-R20, R26-R46, R53-R56, R59-R61, R63, R65-R67, R86-R89, R91.
"""
from __future__ import annotations

import json
import pathlib
import sys
import threading
import types

import pytest

STAGE_DIR = pathlib.Path(__file__).resolve().parents[2]
if str(STAGE_DIR) not in sys.path:
    sys.path.insert(0, str(STAGE_DIR))

import core  # noqa: E402
import versions  # noqa: E402

FEED = "feed-token"
SCANNER = "scanner-token"
OPS = "ops-token"
TEAM1 = "team1-token"
TEAM2 = "team2-token"


def fixture_body():
    return {
        "teams": [
            {"team_id": "t1", "token": TEAM1},
            {"team_id": "t2", "token": TEAM2},
        ],
        "deployments": [
            {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
            {"deployment_id": "d2", "team_id": "t2", "criticality": 5, "windows": [1, 4]},
        ],
        "feed_token": FEED,
        "scanner_token": SCANNER,
        "ops_token": OPS,
    }


@pytest.fixture()
def store(tmp_path):
    return core.Store(str(tmp_path / "data"))


def reset(store):
    store.reset(fixture_body())


def stage3(store):
    """The document the stage-3 service would export for this store's current state."""
    payload = store._baseline_payload()
    return {"format": core.STAGE3_FORMAT, "checksum": core._canonical_hash(payload),
            "payload": payload}


def to_stage2(doc):
    """Translate a stage-3 export into the document the stage-2 service wrote."""
    payload = {k: v for k, v in doc["payload"].items() if k not in ("history", "import_floor")}
    payload["releases"] = [{k: v for k, v in r.items() if k != "requires"}
                           for r in payload["releases"]]
    return {"format": core.STAGE2_FORMAT, "checksum": core._canonical_hash(payload),
            "payload": payload}


def release(store, package="libz", version="1.0.0", day=0, ecosystem="plain"):
    return store.add_release({"ecosystem": ecosystem, "package": package,
                              "version": version, "day": day})


def advisory(store, advisory_id="A1", package="libz", ranges=None, severity=75,
             likelihood=120, day=0, ecosystem="plain"):
    if ranges is None:
        ranges = [{"introduced": "1.0.0", "fixed": "1.2.0"}]
    return store.add_advisory({
        "advisory_id": advisory_id, "ecosystem": ecosystem, "package": package,
        "ranges": ranges, "severity": severity, "likelihood": likelihood, "day": day,
    })


def scan(store, deployment_id="d1", packages=None, day=0):
    if packages is None:
        packages = [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}]
    return store.scan(deployment_id, {"day": day, "packages": packages})


def ops():
    return {"kind": "ops"}


def yank(store, package="libz", version="1.2.0", day=0, ecosystem="plain"):
    return store.create_yank({"ecosystem": ecosystem, "package": package,
                              "version": version, "day": day})


def stub_planner(monkeypatch):
    """Install a minimal planner module so 2-core unit tests run standalone."""
    def build_plan(store, day, slots):
        upgrades = []
        seen = set()
        for exp in store.open_exposure_rows():
            if len(upgrades) >= slots:
                break
            dep_id = exp["deployment_id"]
            if not store.eligible(dep_id, day):
                continue
            eco, pkg = exp["ecosystem"], exp["package"]
            if (dep_id, eco, pkg) in seen:
                continue
            adv = store.advisories[exp["advisory_id"]]
            running = exp["version"]
            for candidate in store.released_versions(eco, pkg):
                if store.version_older(eco, running, candidate) and not store.covered(
                        eco, candidate, adv["ranges"]):
                    upgrades.append({"deployment_id": dep_id, "ecosystem": eco,
                                     "package": pkg, "version": candidate})
                    seen.add((dep_id, eco, pkg))
                    break
        return upgrades

    mod = types.ModuleType("planner")
    mod.build_plan = build_plan
    monkeypatch.setitem(sys.modules, "planner", mod)
    return mod


# -- R1-R10, R12-R13, R86, R91: ecosystems -------------------------------------

def test_r1_r4_r5_r6_r7_r9_r10_r11_records_carry_ecosystem(store):
    reset(store)
    rel = release(store, ecosystem="heron", version="2.0")
    assert rel == {"release": {"ecosystem": "heron", "package": "libz",
                               "version": "2.0", "day": 0, "requires": []}}
    adv = advisory(store, ecosystem="heron", ranges=[
        {"introduced": "1.0", "fixed": "2.0"}], day=0)
    assert adv["advisory"]["ecosystem"] == "heron"
    assert adv["advisory"]["package"] == "libz"

    # same package name in two ecosystems is two packages
    release(store, ecosystem="wren", version="1.0.0")
    release(store, ecosystem="heron", version="1.9")
    res = scan(store, packages=[
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
        {"ecosystem": "heron", "package": "libz", "version": "1.9"},
    ], day=0)
    rows = res["deployment"]["packages"]
    # R12: sorted by (ecosystem, package) string order
    assert [(r["ecosystem"], r["package"]) for r in rows] == [("heron", "libz"), ("wren", "libz")]
    assert rows[0] == {"ecosystem": "heron", "package": "libz", "version": "1.9"}

    # default ecosystem plain
    reset(store)
    release(store, version="1.0.0", day=0)
    adv = advisory(store, range=None) if False else advisory(store)
    assert adv["advisory"]["ecosystem"] == "plain"
    # R7: missing ecosystem defaults to plain
    body = core.validate_release_body({"package": "libz", "version": "1.0.0", "day": 0})
    assert body["ecosystem"] == "plain"
    body = core.validate_advisory_body({
        "advisory_id": "A1", "package": "libz",
        "ranges": [{"introduced": None, "fixed": None}],
        "severity": 1, "likelihood": 1, "day": 0})
    assert body["ecosystem"] == "plain"
    body = core.validate_scan_body({"day": 0, "packages": [
        {"package": "libz", "version": "1.0.0"}]})
    assert body["packages"][0]["ecosystem"] == "plain"

    # R8: unknown ecosystem rejected
    for bad in ("npm", "", None, 1, "PLAIN"):
        with pytest.raises(core.ApiError) as exc:
            core.validate_ecosystem(bad)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")
        with pytest.raises(core.ApiError):
            core.validate_release_body({"ecosystem": bad, "package": "libz",
                                        "version": "1.0.0", "day": 0})
    # R86: deployment may run both ecosystems of the same name
    reset(store)
    release(store, ecosystem="wren", version="1.0.0")
    release(store, ecosystem="crane", version="1.0")
    assert len(scan(store, packages=[
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
        {"ecosystem": "crane", "package": "libz", "version": "1.0"},
    ])["deployment"]["packages"]) == 2
    # R87: range bounds are in the advisory's ecosystem
    advisory(store, ecosystem="heron", ranges=[{"introduced": "1.0", "fixed": "2.0"}], day=0)
    # a heron-only version is invalid for a plain advisory range
    with pytest.raises(core.ApiError) as exc:
        core.validate_advisory_body({
            "advisory_id": "A2", "ecosystem": "plain", "package": "libz",
            "ranges": [{"introduced": "1.0.0", "fixed": "2.0"}],
            "severity": 50, "likelihood": 100, "day": 0,
        })
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    # a wren-only version is invalid for a heron advisory range
    with pytest.raises(core.ApiError) as exc:
        core.validate_advisory_body({
            "advisory_id": "A3", "ecosystem": "heron", "package": "libz",
            "ranges": [{"introduced": "1.0.0-rc.1", "fixed": "2.0"}],
            "severity": 50, "likelihood": 100, "day": 0,
        })
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")


def test_r5_r10_exposures_keep_ecosystem_and_advisory_scoping(store):
    reset(store)
    release(store, ecosystem="heron", version="1.0")
    release(store, ecosystem="heron", version="2.0")
    release(store, ecosystem="crane", version="1.0")
    release(store, ecosystem="crane", version="2.0")
    advisory(store, advisory_id="H1", ecosystem="heron",
             ranges=[{"introduced": "1.0", "fixed": "2.0"}], day=0)
    advisory(store, advisory_id="C1", ecosystem="crane",
             ranges=[{"introduced": "0.9", "fixed": "2.0"}], day=0)
    scan(store, packages=[
        {"ecosystem": "heron", "package": "libz", "version": "1.0"},
        {"ecosystem": "crane", "package": "libz", "version": "1.0"},
    ], day=1)
    rows = store.list_exposures(ops())["exposures"]
    got = {(e["advisory_id"], e["ecosystem"], e["package"], e["version"]) for e in rows}
    assert got == {("H1", "heron", "libz", "1.0"), ("C1", "crane", "libz", "1.0")}
    heron_only = store.list_exposures(ops(), ecosystem="heron")
    assert [e["advisory_id"] for e in heron_only["exposures"]] == ["H1"]
    assert store.list_exposures(ops(), ecosystem="plain")["exposures"] == []
    crane_scan = scan(store, packages=[
        {"ecosystem": "crane", "package": "libz", "version": "2.0"},
        {"ecosystem": "heron", "package": "libz", "version": "1.0"},
    ], day=2)
    assert len(crane_scan["deployment"]["packages"]) == 2
    rows = store.list_exposures(ops())["exposures"]
    assert [e["advisory_id"] for e in rows] == ["H1"]
    # R13: query ecosystem validation
    with pytest.raises(core.ApiError) as exc:
        store.list_exposures(ops(), ecosystem="npm")
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")


def test_r13_list_exposures_ecosystem_filter_and_team_scope(store):
    reset(store)
    release(store, ecosystem="plain", version="1.0.0")
    release(store, ecosystem="wren", version="1.0.0")
    advisory(store, advisory_id="P1", ecosystem="plain", day=0)
    advisory(store, advisory_id="W1", ecosystem="wren", day=0)
    scan(store, "d1", packages=[
        {"ecosystem": "plain", "package": "libz", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
    ], day=0)
    scan(store, "d2", packages=[
        {"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], day=0)
    all_rows = store.list_exposures(ops())["exposures"]
    assert len(all_rows) == 3
    assert len(store.list_exposures(ops(), ecosystem="plain")["exposures"]) == 2
    assert len(store.list_exposures(ops(), ecosystem="wren")["exposures"]) == 1
    team1 = store.list_exposures({"kind": "team", "team_id": "t1"}, ecosystem="wren")
    assert [e["advisory_id"] for e in team1["exposures"]] == ["W1"]
    with pytest.raises(core.ApiError) as exc:
        store.list_exposures(ops(), ecosystem="")
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")


# -- R14-R25: version validation and order -------------------------------------

def test_r15_version_length_and_type():
    for v in ("1.0.0", "0.0.0", "999999999.999999999.999999999"):
        assert core.validate_version("plain", v) == v
    long_plain = "1." + "0" * 63
    assert len(long_plain) > 64
    with pytest.raises(core.ApiError) as exc:
        core.validate_version("plain", long_plain)
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    for bad in (None, 1, b"1.0.0", "", "1.0.0 ", " 1.0.0", "1.0.0\n"):
        with pytest.raises(core.ApiError):
            core.validate_version("plain", bad)
    # a version valid for one ecosystem but not another
    for eco, bad in (("plain", "1.0.0-rc.1"), ("wren", "2.0"),
                     ("heron", "1.0.0-rc.1"), ("crane", "1!0.3")):
        with pytest.raises(core.ApiError):
            core.validate_version(eco, bad)
    # non-ASCII rejected
    with pytest.raises(core.ApiError):
        core.validate_version("crane", "1.0\u00e9")


def test_r16_r17_r18_same_version_keeps_first_release_text(store):
    reset(store)
    release(store, ecosystem="heron", version="2.0", day=0)
    with pytest.raises(core.ApiError) as exc:
        release(store, ecosystem="heron", version="2.0.0", day=0)
    assert (exc.value.status, exc.value.code) == (409, "already_released")
    with pytest.raises(core.ApiError) as exc:
        release(store, ecosystem="heron", version="0!2.0", day=0)
    assert (exc.value.status, exc.value.code) == (409, "already_released")
    # 2.0 and 2.0.0 are the same version
    assert store.same_version("heron", "2.0", "2.0.0")
    # wren build metadata ignored
    release(store, ecosystem="wren", version="1.0.0+exp.7", day=1)
    with pytest.raises(core.ApiError):
        release(store, ecosystem="wren", version="1.0.0+other", day=1)
    # crane 1.2 and 1.2-0 same version
    release(store, ecosystem="crane", version="1.2", day=2)
    with pytest.raises(core.ApiError):
        release(store, ecosystem="crane", version="1.2-0", day=2)
    # R18 records keep written text
    assert store.all_released_versions("heron", "libz") == ["2.0"]
    assert store.all_released_versions("wren", "libz") == ["1.0.0+exp.7"]
    assert store.all_released_versions("crane", "libz") == ["1.2"]
    assert store.released_versions("heron", "libz") == ["2.0"]


def test_r19_r20_plain_version_rules_and_order():
    for good in ("0.0.0", "1.2.3", "1.10.0", "999999999.0.1"):
        assert core.validate_version("plain", good) == good
    invalid = ["", "1", "1.2", "1.2.3.4", "01.2.3", "1.02.3", "1.2.03",
               "1.2.-3", "1.2.3a", "v1.2.3", "1000000000.0.0",
               "0.0.1000000000", "1..2", "1.2.", ".1.2"]
    for version in invalid:
        with pytest.raises(core.ApiError) as exc:
            core.validate_version("plain", version)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    assert versions.compare_versions("plain", "1.9.0", "1.10.0") == -1
    assert versions.compare_versions("plain", "1.10.0", "1.9.0") == 1
    assert versions.compare_versions("plain", "1.0.0", "1.0.0") == 0
    assert versions.version_older("plain", "1.9.0", "1.10.0")
    assert versions.same_version("plain", "1.0.0", "1.0.0")


# -- R21-R30: wren --------------------------------------------------------------

def test_r21_r22_r23_r24_r25_wren_syntax():
    good = ["1.4.0", "1.4.0-rc.2", "1.4.0+exp.7", "1.4.0-rc.2+exp.7",
            "0.0.0-0", "1.0.0-0A", "1.0.0-a-b.c", "1.0.0+0.a-b",
            "1.0.0-0.1.2+exp", "1.4.0-rc.2-"]
    for v in good:
        assert core.validate_version("wren", v) == v
    bad = ["1.4", "1.4.0.0", "01.4.0", "1.4.0-", "1.4.0+", "1.4.0-rc..1",
           "1.4.0-rc.01", "1.4.0-rc.2+", "1.4.0-rc_2", "1.4.0-a+b+c",
           "1000000000.0.0", "1.4.0-1.2.1000000000", "1.4.0-.rc", "v1.0.0-rc1"]
    for v in bad:
        with pytest.raises(core.ApiError):
            core.validate_version("wren", v)


def test_r26_r27_r28_r29_r30_wren_order():
    assert versions.compare_versions("wren", "1.4.0", "1.5.0") == -1
    # no pre-release newer than pre-release
    assert versions.version_older("wren", "1.0.0-rc.2", "1.0.0")
    assert versions.version_older("wren", "1.0.0", "1.0.1")
    # numeric compare
    assert versions.version_older("wren", "1.0.0-rc.2", "1.0.0-rc.10")
    assert versions.version_older("wren", "1.0.0-2", "1.0.0-10")
    # numeric newer than alphanumeric
    assert versions.version_older("wren", "1.0.0-alpha", "1.0.0-1")
    assert versions.version_older("wren", "1.0.0-0a", "1.0.0-0")
    # string compare for alphanumeric
    assert versions.version_older("wren", "1.0.0-alpha", "1.0.0-beta")
    assert versions.version_older("wren", "1.0.0-alpha", "1.0.0-alpha.1")
    # numeric identifier is newer than alphanumeric
    assert versions.version_older("wren", "1.0.0-alpha.beta", "1.0.0-alpha.1")
    # build metadata ignored
    assert versions.same_version("wren", "1.4.0+exp.7", "1.4.0")
    assert versions.same_version("wren", "1.4.0-rc.2+a", "1.4.0-rc.2+b")
    # stable sort
    vals = ["1.0.0+2", "1.0.0-rc.1", "1.0.0+1", "1.0.0"]
    assert versions.sort_versions("wren", vals) == ["1.0.0-rc.1", "1.0.0+2", "1.0.0+1", "1.0.0"]


# -- R31-R39: heron -------------------------------------------------------------

def test_r31_r32_r33_r34_heron_syntax():
    good = ["2.0", "1.4.2", "1!0.3", "2.0rc1", "2.0.post3", "3.1.dev0",
            "0!0", "1.2.3.4.5", "1.0a0", "1.0b12", "2.0.0rc1", "1!2.0.0.post1",
            "1.0.dev0"]
    for v in good:
        assert core.validate_version("heron", v) == v
    bad = ["", "1.2.3.4.5.6", "!1.0", "1!0.2.3.4.5.6", "2.0.r", "2.0-rc1",
           "2.0.rc1", "2.0a", "2.0.post", "2.0.post3a", "2.0a1b2",
           "01.0", "1.00", "2.0rc01", "2.0.post01", "1.0.0.0.0.0.0",
           "2.0rc1.dev2", "2.0_1", "1.0.0-rc.1"]
    for v in bad:
        with pytest.raises(core.ApiError):
            core.validate_version("heron", v)


def test_r35_r36_r37_r38_r39_heron_order():
    # epoch first
    assert versions.version_older("heron", "0!9.9.9", "1!0.0")
    assert versions.version_older("heron", "2.0", "1!0.1")
    # release component-by-component, shorter padded with zeros
    assert not versions.version_older("heron", "2.0", "2.0.0")
    assert versions.same_version("heron", "2.0", "2.0.0")
    assert versions.version_older("heron", "1.4.2", "1.5")
    # suffix order: dev < a < b < rc < none < post
    chain = ["1.0.dev9", "1.0a1", "1.0b1", "1.0rc1", "1.0", "1.0.post1"]
    for i in range(len(chain) - 1):
        assert versions.version_older("heron", chain[i], chain[i + 1])
    # same suffix kind by number
    assert versions.version_older("heron", "1.0rc2", "1.0rc10")
    assert versions.version_older("heron", "1.0.dev9", "1.0.dev10")
    # sorting
    assert versions.sort_versions("heron", ["1.0.post1", "1.0", "1.0rc1", "1.0a1",
                                            "1.0b1", "1.0.dev1"]) == chain[:0] + [
        "1.0.dev1", "1.0a1", "1.0b1", "1.0rc1", "1.0", "1.0.post1"]


# -- R40-R46: crane -------------------------------------------------------------

def test_r40_r41_r42_crane_syntax():
    good = ["1.2", "1.2-3", "2:0.9~rc1-1", "1.10+dfsg.1", "0",
            "1.0~", "1.0+", "1.0-0", "1.0-1a2b3", "1:1.0", "1.0.0.0.0",
            "1.0-00001", "1.0.000000001"]
    for v in good:
        assert core.validate_version("crane", v) == v
    bad = ["", "a1.0", ":1.0", "1.0:", "1.0-", "1.0_1", "1.0/1",
           "1.0-1-2", "1.0--1", "1.0 1", "1.0:1", "1.0-1000000000",
           "1000000000.0", "1.0-1234567890", "01:1.0", "1!1.0"]
    for v in bad:
        with pytest.raises(core.ApiError):
            core.validate_version("crane", v)
    # leading zeros allowed in crane digit runs
    assert versions.same_version("crane", "1.02", "1.2")
    assert versions.same_version("crane", "1.2-0", "1.2")


def test_r43_r44_r45_r46_crane_order():
    # epoch then upstream then revision
    assert versions.version_older("crane", "1.0", "2:1.0")
    assert versions.version_older("crane", "1.2-1", "1.2-2")
    assert versions.version_older("crane", "1.2", "1.2-1")  # default revision 0
    assert versions.version_older("crane", "1.2-1", "1.3")
    # digit runs numeric, empty is 0
    assert versions.version_older("crane", "1.2", "1.10")
    assert versions.same_version("crane", "1.02", "1.2")
    assert versions.version_older("crane", "1.0~", "1.0")
    # non-digit run: ~ < end < letters < . < +
    assert versions.version_older("crane", "1.0~rc1", "1.0rc1")
    assert versions.version_older("crane", "1.0", "1.0a")
    assert versions.version_older("crane", "1.0a", "1.0.1")
    assert versions.version_older("crane", "1.0.1", "1.0+1")
    assert versions.version_older("crane", "1.0A", "1.0a")
    assert versions.version_older("crane", "2:0.9~rc1-1", "2:1.0")
    assert versions.sort_versions("crane", ["1.0+1", "1.0", "1.0~1", "1.0a", "1.0.1"]) == [
        "1.0~1", "1.0", "1.0a", "1.0.1", "1.0+1"]


# -- ranges and containment -----------------------------------------------------

def test_ranges_validation_and_ecosystem_containment():
    # both null: every version is inside
    for eco, v in (("plain", "9.9.9"), ("wren", "9.9.9-rc.1"), ("heron", "9!9.9"),
                   ("crane", "9:9.9~x")):
        assert versions.covered(eco, v, [{"introduced": None, "fixed": None}])
    # introduced inclusive, fixed exclusive
    assert versions.covered("plain", "1.0.0", [{"introduced": "1.0.0", "fixed": "1.2.0"}])
    assert versions.covered("plain", "1.1.9", [{"introduced": "1.0.0", "fixed": "1.2.0"}])
    assert not versions.covered("plain", "1.2.0", [{"introduced": "1.0.0", "fixed": "1.2.0"}])
    assert not versions.covered("plain", "0.9.9", [{"introduced": "1.0.0", "fixed": "1.2.0"}])
    # wren ranges use wren order
    assert versions.covered("wren", "1.0.0-rc.2", [
        {"introduced": "1.0.0-alpha", "fixed": "1.0.0"}])
    assert not versions.covered("wren", "1.0.0", [
        {"introduced": "1.0.0-alpha", "fixed": "1.0.0"}])
    # heron epoch in bounds
    assert not versions.covered("heron", "2.0", [{"introduced": "1!0.0", "fixed": None}])
    assert versions.covered("heron", "1!0.0", [{"introduced": "1!0.0", "fixed": None}])
    assert versions.covered("heron", "2!0.0", [{"introduced": "1!0.0", "fixed": None}])
    # crane tilde
    assert versions.covered("crane", "1.0~rc1", [
        {"introduced": "1.0~alpha", "fixed": "1.0"}])
    # range validation
    good = [{"introduced": None, "fixed": None},
            {"introduced": "1.0.0", "fixed": None},
            {"introduced": None, "fixed": "1.0.0"},
            {"introduced": "1.0.0", "fixed": "1.2.0"}]
    for one in good:
        assert core.validate_ranges("plain", [one]) == [one]
    bad = [
        [],
        [{"introduced": "2.0.0", "fixed": "1.0.0"}],
        [{"introduced": "1.0.0", "fixed": "1.0.0"}],
        [{"introduced": "1.0.0"}],
        [{"fixed": "2.0.0"}],
        [{"introduced": None}],
        [{"introduced": "1.0.0", "fixed": "2.0.0", "extra": 1}],
        [{"introduced": "bad", "fixed": "2.0.0"}],
    ]
    for ranges in bad:
        with pytest.raises(core.ApiError) as exc:
            core.validate_ranges("plain", ranges)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    with pytest.raises(core.ApiError):
        core.validate_ranges("plain", [{"introduced": None, "fixed": None}] * 11)
    # 10 ranges max
    assert len(core.validate_ranges("plain", [{"introduced": None, "fixed": None}] * 10)) == 10


# -- R53-R56, R89: yanks --------------------------------------------------------

def test_r53_r54_r55_r56_r89_yank_example_conflicts_and_scan(store):
    reset(store)
    release(store, ecosystem="heron", version="2.0", day=0)
    result = yank(store, ecosystem="heron", version="2.0.0", day=9)
    assert result == {"yank": {"ecosystem": "heron", "package": "libz",
                               "version": "2.0", "day": 9}}
    assert store.is_yanked("heron", "libz", "2.0.0")
    # R56: already yanked
    with pytest.raises(core.ApiError) as exc:
        yank(store, ecosystem="heron", version="2.0", day=9)
    assert (exc.value.status, exc.value.code) == (409, "already_yanked")
    # unknown release
    with pytest.raises(core.ApiError) as exc:
        yank(store, ecosystem="heron", version="9.0", day=9)
    assert (exc.value.status, exc.value.code) == (409, "unknown_release")
    with pytest.raises(core.ApiError) as exc:
        yank(store, ecosystem="plain", version="2.0.0", day=9)
    assert (exc.value.status, exc.value.code) == (409, "unknown_release")
    # R58: excluded from released_versions but in all_released_versions
    assert store.released_versions("heron", "libz") == []
    assert store.all_released_versions("heron", "libz") == ["2.0"]
    # R89: scan may report a yanked release
    dep = scan(store, packages=[{"ecosystem": "heron", "package": "libz",
                                 "version": "2.0.0"}], day=9)
    assert dep["deployment"]["packages"] == [
        {"ecosystem": "heron", "package": "libz", "version": "2.0.0"}]
    # default ecosystem plain for yank body
    reset(store)
    release(store, version="1.0.0", day=0)
    body = core.validate_yank_body({"package": "libz", "version": "1.0.0", "day": 0})
    assert body["ecosystem"] == "plain"
    with pytest.raises(core.ApiError):
        core.validate_yank_body({"package": "libz", "version": "1.0.0", "day": 0,
                                 "extra": 1})
    # yank raises highest_day
    reset(store)
    release(store, version="1.0.0", day=0)
    release(store, version="1.0.1", day=0)
    yank(store, version="1.0.1", day=5)
    assert store.summary()["day"] == 5
    with pytest.raises(core.ApiError) as exc:
        yank(store, version="1.0.0", day=4)
    assert (exc.value.status, exc.value.code) == (409, "stale_time")


# -- R59-R61, R63: freezes ------------------------------------------------------

def test_r59_r60_r61_r63_freeze_example_validation_and_ownership(store):
    reset(store)
    result = store.create_freeze({"deployment_id": "d1", "from": 12, "until": 15, "day": 10}, ops())
    assert result == {"freeze": {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}}
    assert store.summary()["day"] == 10
    assert not store.is_frozen("d1", 11)
    assert store.is_frozen("d1", 12) and store.is_frozen("d1", 13)
    assert store.is_frozen("d1", 15)
    assert not store.is_frozen("d1", 16)
    assert not store.is_frozen("d2", 12)
    # windows[0,3] -> day 14 is in window (14%7==0) and frozen by [12, 15]
    assert store.eligible("d1", 12) is False  # 12%7=5 not in windows and frozen
    assert store.is_frozen("d1", 14) is True
    assert store.windowed("d1", 14) and not store.eligible("d1", 14)
    # day 17 is in window (17%7==3) and not frozen
    assert store.eligible("d1", 17) is True
    store.create_freeze({"deployment_id": "d1", "from": 17, "until": 17, "day": 13}, ops())
    assert store.windowed("d1", 17) and not store.eligible("d1", 17)
    # R60 validation
    for bad in (
        {"deployment_id": "d1", "from": 11, "until": 12, "day": 12},  # from < day
        {"deployment_id": "d1", "from": 13, "until": 12, "day": 12},  # until < from
        {"deployment_id": "d1", "from": -1, "until": 0, "day": 0},
        {"deployment_id": "d1", "from": 0, "until": 1, "day": -1},
        {"deployment_id": "d1", "from": "12", "until": 15, "day": 10},
        {"deployment_id": "d1", "from": 12, "until": 15, "day": 10, "extra": 1},
        {"deployment_id": "bad id", "from": 12, "until": 15, "day": 10},
        {"from": 12, "until": 15, "day": 10},
    ):
        with pytest.raises(core.ApiError) as exc:
            core.validate_freeze_body(bad)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    # boundary: from == day and until == from are valid
    assert core.validate_freeze_body({"deployment_id": "d1", "from": 5, "until": 5, "day": 5}) == {
        "deployment_id": "d1", "from": 5, "until": 5, "day": 5}
    # R61: unknown deployment, another team's deployment to a team
    with pytest.raises(core.ApiError) as exc:
        store.create_freeze({"deployment_id": "ghost", "from": 20, "until": 21, "day": 20}, ops())
    assert (exc.value.status, exc.value.code) == (404, "not_found")
    with pytest.raises(core.ApiError) as exc:
        store.create_freeze({"deployment_id": "d2", "from": 20, "until": 21, "day": 20},
                            {"kind": "team", "team_id": "t1"})
    assert (exc.value.status, exc.value.code) == (404, "not_found")
    # team may freeze its own; ops may freeze any
    own = store.create_freeze({"deployment_id": "d1", "from": 20, "until": 21, "day": 20},
                              {"kind": "team", "team_id": "t1"})
    assert own["freeze"]["deployment_id"] == "d1"
    any_dep = store.create_freeze({"deployment_id": "d2", "from": 20, "until": 21, "day": 20}, ops())
    assert any_dep["freeze"]["deployment_id"] == "d2"
    # stale_time check comes before state
    with pytest.raises(core.ApiError) as exc:
        store.create_freeze({"deployment_id": "ghost", "from": 1, "until": 2, "day": 1}, ops())
    assert (exc.value.status, exc.value.code) == (409, "stale_time")


# -- R65-R67, R137-R138: export/import and stage-1 compatibility ----------------

def test_r65_r66_r67_stage1_export_import_compatibility(store, tmp_path, monkeypatch):
    stub_planner(monkeypatch)
    reset(store)
    release(store, version="1.0.0", day=0)
    release(store, version="1.2.0", day=0)
    advisory(store, day=0)
    scan(store, day=1)
    store.flag_exploited("A1", {"day": 2})
    store.put_idem("feed", "k1", {
        "path": "/releases", "body_hash": "h1", "status": 201,
        "body": {"release": {"package": "libz", "version": "1.0.0", "day": 0}}})
    stage2_doc = to_stage2(stage3(store))
    assert stage2_doc["format"] == "exposure-stage2-export-v1"
    payload = stage2_doc["payload"]
    assert set(payload) == {"fixture", "holdings", "tokens", "used_tokens", "releases",
                            "advisories", "exposures", "plans", "yanks", "freezes",
                            "idem", "highest_day"}
    # build an authentic stage-1 document by translating stage-2 shapes back
    s1_payload = {
        "fixture": payload["fixture"],
        "holdings": [{**h, "packages": [[p["package"], p["version"]] for p in h["packages"]]}
                     for h in payload["holdings"]],
        "tokens": payload["tokens"],
        "used_tokens": payload["used_tokens"],
        "releases": {},
        "advisories": [{k: v for k, v in a.items() if k != "ecosystem"}
                       for a in payload["advisories"]],
        "exposures": [{k: v for k, v in e.items() if k != "ecosystem"}
                      for e in payload["exposures"]],
        "plans": [],
        "idem": payload["idem"],
        "highest_day": payload["highest_day"],
    }
    for r in payload["releases"]:
        s1_payload["releases"].setdefault(r["package"], []).append(r["version"])
    checksum = core._canonical_hash(s1_payload)
    stage1_doc = {"format": "exposure-stage1-export-v1",
                  "checksum": checksum, "payload": s1_payload}
    other = core.Store(str(tmp_path / "imported"))
    other.import_state(stage1_doc)
    # R66: every package becomes plain, state continues
    dep = other.get_deployment("d1", ops())
    assert dep["packages"] == [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}]
    assert dep["last_scan_day"] == 1
    rows = other.list_exposures(ops())["exposures"]
    assert rows[0]["ecosystem"] == "plain"
    assert rows[0]["opened_day"] == 1 and rows[0]["fix_by"] == 31
    assert other.list_exposures(ops(), ecosystem="plain")["exposures"] == rows
    assert other.get_advisory("A1")["ecosystem"] == "plain"
    assert other.summary() == store.summary()
    # R67: idempotency records preserved verbatim (stage-1 body shapes)
    assert other.get_idem("feed", "k1") == store.get_idem("feed", "k1")
    assert other.get_idem("feed", "k1")["body"] == {
        "release": {"package": "libz", "version": "1.0.0", "day": 0}}
    # continues: plans after an S1 import use plain, releases keep the same version
    assert other.create_plan(3, 2)["plan"]["day"] == 3
    with pytest.raises(core.ApiError) as exc:
        other.add_release({"package": "libz", "version": "1.0.0", "day": 3})
    assert (exc.value.status, exc.value.code) == (409, "already_released")
    # stage-1 import with no packages / plans
    empty = core.Store(str(tmp_path / "empty"))
    empty.reset(fixture_body())
    base = stage3(empty)
    s1_empty = {"fixture": base["payload"]["fixture"], "holdings": [],
                "tokens": base["payload"]["tokens"],
                "used_tokens": base["payload"]["used_tokens"],
                "releases": {}, "advisories": [], "exposures": [], "plans": [],
                "idem": [], "highest_day": 0}
    s1_empty["holdings"] = [{**h, "packages": []} for h in base["payload"]["holdings"]]
    doc = {"format": "exposure-stage1-export-v1",
           "checksum": core._canonical_hash(s1_empty), "payload": s1_empty}
    target = core.Store(str(tmp_path / "empty2"))
    target.import_state(doc)
    assert target.summary() == {"day": 0, "open_exposures": 0, "overdue": 0,
                                "exploited_open": 0, "risk": 0}
    # invalid stage-1 doc is rejected and changes nothing
    before = target.export_state()
    bad = json.loads(json.dumps(doc))
    bad["payload"]["highest_day"] = 3
    with pytest.raises(core.ApiError) as exc:
        target.import_state(bad)
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    assert target.export_state() == before
    # foreign format rejected
    with pytest.raises(core.ApiError) as exc:
        target.import_state({"format": "exposure-stage9-export-v1",
                             "checksum": "00", "payload": {}})
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")


def test_r138_export_format_and_stage2_roundtrip(store, tmp_path, monkeypatch):
    stub_planner(monkeypatch)
    reset(store)
    release(store, ecosystem="heron", version="1.0", day=0)
    release(store, ecosystem="heron", version="2.0", day=0)
    release(store, ecosystem="heron", version="2.0.1", day=0)
    release(store, ecosystem="wren", version="1.0.0-rc.1", day=0)
    advisory(store, advisory_id="H1", ecosystem="heron",
             ranges=[{"introduced": "1.0", "fixed": "2.0.0"}], day=0)
    scan(store, packages=[{"ecosystem": "heron", "package": "libz", "version": "1.0"}], day=1)
    yank(store, ecosystem="heron", version="2.0.1", day=2)
    store.create_freeze({"deployment_id": "d1", "from": 5, "until": 6, "day": 3}, ops())
    store.flag_exploited("H1", {"day": 4})
    plan = store.create_plan(7, 1)
    assert plan["plan"]["upgrades"] == [
        {"deployment_id": "d1", "ecosystem": "heron", "package": "libz", "version": "2.0"}]
    doc = store.export_state()
    assert doc["format"] == core.FORMAT
    assert doc["checksum"] == core._canonical_hash(doc["payload"])
    assert set(doc["payload"]) == {"baseline", "journal", "idem", "known_floor"}
    ops_seen = [entry["op"] for entry in doc["payload"]["journal"]]
    assert ops_seen == ["release"] * 4 + ["advisory", "scan", "yank", "freeze",
                                           "exploited", "plan"]
    s3 = stage3(store)
    assert s3["format"] == "exposure-stage3-export-v1"
    expected = s3["payload"]
    assert expected["yanks"] == [{"ecosystem": "heron", "package": "libz",
                                  "version": "2.0.1", "day": 2}]
    assert expected["freezes"] == [{"deployment_id": "d1", "from": 5, "until": 6, "day": 3}]
    assert expected["releases"][0] == {"ecosystem": "heron", "package": "libz",
                                       "version": "1.0", "requires": []}
    # import into a fresh store, reopen from disk, everything matches
    other = core.Store(str(tmp_path / "other"))
    other.import_state(doc)
    assert other.export_state() == doc
    third = core.Store(str(tmp_path / "third"))
    third.import_state(s3)
    assert third.summary() == store.summary()
    assert third.list_exposures(ops()) == store.list_exposures(ops())
    assert other.summary() == store.summary()
    assert other.list_exposures(ops()) == store.list_exposures(ops())
    assert other.released_versions("heron", "libz") == ["1.0", "2.0"]
    assert other.is_frozen("d1", 5) and not other.is_frozen("d1", 7)
    reopened = core.Store(str(tmp_path / "other"))
    assert reopened.export_state() == doc
    # tampered checksum / payload rejected and changes nothing
    before = store.export_state()
    tampered = json.loads(json.dumps(doc))
    tampered["payload"]["journal"] = []
    with pytest.raises(core.ApiError) as exc:
        store.import_state(tampered)
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    tampered = json.loads(json.dumps(doc))
    tampered["payload"]["known_floor"] = 99
    tampered["checksum"] = core._canonical_hash(tampered["payload"])
    with pytest.raises(core.ApiError) as exc:
        store.import_state(tampered)
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    assert store.export_state() == before


def test_persistence_ecosystems_yanks_freezes_survive_reopen(store, tmp_path):
    reset(store)
    release(store, ecosystem="heron", version="2.0", day=0)
    release(store, ecosystem="heron", version="2.1", day=0)
    advisory(store, advisory_id="H1", ecosystem="heron",
             ranges=[{"introduced": "1.0", "fixed": "2.0.0"}], day=0)
    scan(store, packages=[{"ecosystem": "heron", "package": "libz", "version": "2.0"}], day=1)
    yank(store, ecosystem="heron", version="2.1", day=2)
    store.create_freeze({"deployment_id": "d1", "from": 5, "until": 8, "day": 3}, ops())
    before = (store.summary(), store.get_deployment("d1", ops()),
              store.list_exposures(ops()), store.released_versions("heron", "libz"))
    reopened = core.Store(str(tmp_path / "data"))
    after = (reopened.summary(), reopened.get_deployment("d1", ops()),
             reopened.list_exposures(ops()), reopened.released_versions("heron", "libz"))
    assert after == before
    assert reopened.is_yanked("heron", "libz", "2.1")
    assert reopened.is_frozen("d1", 5)


# -- R88: ecosystem order in lists and plans ------------------------------------

def test_r88_version_order_used_by_exposures_and_plans(store, monkeypatch):
    stub_planner(monkeypatch)
    reset(store)
    # wren release order: 1.0.0-rc.2 < 1.0.0 < 1.0.1
    release(store, ecosystem="wren", version="1.0.0", day=0)
    release(store, ecosystem="wren", version="1.0.1", day=0)
    release(store, ecosystem="wren", version="1.0.0-rc.2", day=0)
    advisory(store, advisory_id="W1", ecosystem="wren",
             ranges=[{"introduced": "1.0.0-rc.1", "fixed": "1.0.0"}], day=0)
    scan(store, packages=[{"ecosystem": "wren", "package": "libz",
                           "version": "1.0.0-rc.2"}], day=0)
    assert [e["advisory_id"] for e in store.list_exposures(ops())["exposures"]] == ["W1"]
    # upgrade target is 1.0.0, the oldest version newer than rc.2 that is outside range
    plan = store.create_plan(0, 1)
    assert plan["plan"]["upgrades"] == [
        {"deployment_id": "d1", "ecosystem": "wren", "package": "libz", "version": "1.0.0"}]
    # crane ordering: 1.2 < 1.10
    reset(store)
    release(store, ecosystem="crane", version="1.2", day=0)
    release(store, ecosystem="crane", version="1.10", day=0)
    advisory(store, advisory_id="C1", ecosystem="crane",
             ranges=[{"introduced": "1.0", "fixed": "1.3"}], day=0)
    scan(store, packages=[{"ecosystem": "crane", "package": "libz", "version": "1.2"}], day=0)
    plan = store.create_plan(0, 1)
    assert plan["plan"]["upgrades"] == [
        {"deployment_id": "d1", "ecosystem": "crane", "package": "libz", "version": "1.10"}]


# -- R91: stage-1 behavior still applies ----------------------------------------

def test_r91_stage1_behavior_still_applies(store, monkeypatch):
    stub_planner(monkeypatch)
    reset(store)
    release(store, version="1.0.0", day=0)
    release(store, version="1.2.0", day=0)
    advisory(store, severity=50, day=0)
    scan(store, day=4)
    exp = store.list_exposures(ops())["exposures"][0]
    assert (exp["opened_day"], exp["fix_by"], exp["version"]) == (4, 94, "1.0.0")
    # stale_time
    with pytest.raises(core.ApiError) as exc:
        release(store, version="1.3.0", day=3)
    assert (exc.value.status, exc.value.code) == (409, "stale_time")
    # plan does not change what runs
    store.create_plan(4, 1)
    assert store.get_deployment("d1", ops())["packages"] == [
        {"ecosystem": "plain", "package": "libz", "version": "1.0.0"}]
    # token rotation
    result = store.create_token({"kind": "team", "team_id": "t1",
                                 "token": "team1-v2", "day": 5})
    assert result == {"token": {"team_id": "t1", "day": 5}}
    assert store.caller_for_token(TEAM1) is None
    with pytest.raises(core.ApiError) as exc:
        store.create_token({"kind": "team", "team_id": "t2",
                            "token": "team1-v2", "day": 5})
    assert (exc.value.status, exc.value.code) == (409, "token_taken")
    # duplicate scan package in same ecosystem rejected; same name in two ecosystems ok
    with pytest.raises(core.ApiError):
        core.validate_scan_body({"day": 0, "packages": [
            {"package": "libz", "version": "1.0.0"},
            {"package": "libz", "version": "1.0.0"}]})
    body = core.validate_scan_body({"day": 0, "packages": [
        {"ecosystem": "plain", "package": "libz", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0"}]})
    assert [p["ecosystem"] for p in body["packages"]] == ["plain", "wren"]
    # idempotency records
    store.put_idem("feed", "k1", {"path": "/releases", "body_hash": "h1",
                                  "status": 201, "body": {"ok": True}})
    assert store.get_idem("feed", "k1")["status"] == 201
    assert store.get_idem("ops", "k1") is None
    # concurrent scans not lost
    reset(store)
    for i in range(20):
        release(store, version=f"1.0.{i}", day=0)
    errors = []

    def worker(i):
        try:
            scan(store, packages=[{"ecosystem": "plain", "package": "libz",
                                   "version": f"1.0.{i}"}], day=0)
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert store.get_deployment("d1", ops())["last_scan_day"] == 0


# -- stage 3: requires, via, as_of, stage-2 import ------------------------------

def rel3(store, package, version, requires=None, day=0, ecosystem="plain"):
    body = {"ecosystem": ecosystem, "package": package, "version": version, "day": day}
    if requires is not None:
        body["requires"] = requires
    return store.add_release(core.validate_release_body(body))


def req(package, introduced=None, fixed=None):
    return {"package": package, "range": {"introduced": introduced, "fixed": fixed}}


def invalid(call, *args):
    with pytest.raises(core.ApiError) as exc:
        call(*args)
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")


def test_r3_r5_r6_r7_r8_requires_validation_and_record():
    base = {"package": "app", "version": "2.1.0", "day": 3}
    assert core.validate_release_body(base)["requires"] == []
    assert core.validate_release_body({**base, "requires": []})["requires"] == []
    one = [req("libz", "1.2.0", "2.0.0")]
    assert core.validate_release_body({**base, "requires": one})["requires"] == one
    ten = [req(f"p{i}") for i in range(10)]
    assert len(core.validate_release_body({**base, "requires": ten})["requires"]) == 10
    invalid(core.validate_release_body, {**base, "requires": ten + [req("p10")]})
    invalid(core.validate_release_body, {**base, "requires": [req("app")]})
    invalid(core.validate_release_body, {**base, "requires": [req("libz"), req("libz", "1.0.0")]})
    invalid(core.validate_release_body, {**base, "requires": None})
    invalid(core.validate_release_body, {**base, "requires": {"package": "libz"}})
    invalid(core.validate_release_body, {**base, "requires": [{"package": "libz"}]})
    invalid(core.validate_release_body, {**base, "requires": [{**req("libz"), "x": 1}]})
    invalid(core.validate_release_body, {**base, "requires": [req("Bad Name")]})
    invalid(core.validate_release_body, {**base, "requires": [req("libz", "2.0.0", "1.0.0")]})
    invalid(core.validate_release_body, {**base, "requires": [req("libz", "2.0.0", "2.0.0")]})
    invalid(core.validate_release_body, {**base, "requires": [{"package": "libz", "range": {"introduced": "1.0.0"}}]})
    invalid(core.validate_release_body, {**base, "requires": [{"package": "libz", "range": "x"}]})
    # ranges are read in the release's ecosystem order
    heron = {"ecosystem": "heron", "package": "app", "version": "1.0", "day": 0}
    assert core.validate_release_body({**heron, "requires": [req("libz", "1.0", "2.0")]})
    invalid(core.validate_release_body, {**heron, "requires": [req("libz", "1.0.0-x", "2.0")]})


def test_r8_r36_release_record_shows_requires_and_unreleased_target(store):
    reset(store)
    out = rel3(store, "app", "2.1.0", [req("libz", "1.2.0", "2.0.0")], day=3)
    assert out == {"release": {"ecosystem": "plain", "package": "app", "version": "2.1.0",
                               "day": 3, "requires": [req("libz", "1.2.0", "2.0.0")]}}
    assert rel3(store, "tool", "1.0.0", day=3)["release"]["requires"] == []
    assert store.requires_of("plain", "app", "2.1.0") == [req("libz", "1.2.0", "2.0.0")]
    assert store.requires_of("plain", "tool", "1.0.0") == []
    assert store.requires_of("plain", "ghost", "1.0.0") == []
    assert store.requires_of("plain", "app", "9.9.9") == []
    # the returned list is a copy
    store.requires_of("plain", "app", "2.1.0")[0]["package"] = "x"
    assert store.requires_of("plain", "app", "2.1.0")[0]["package"] == "libz"


def test_r37_requires_by_version_the_deployment_runs(store):
    reset(store)
    rel3(store, "app", "1.0.0")
    rel3(store, "app", "2.0.0", [req("libz", "1.0.0", "2.0.0")])
    rel3(store, "libz", "1.0.0")
    assert store.requires_of("plain", "app", "1.0.0") == []
    assert store.requires_of("plain", "app", "2.0.0") == [req("libz", "1.0.0", "2.0.0")]
    heron = core.Store(store.data_dir + "-h")
    heron.reset(fixture_body())
    rel3(heron, "app", "1.0.0+b1", [req("libz")], ecosystem="wren")
    assert heron.requires_of("wren", "app", "1.0.0+b2") == [req("libz")]
    assert heron.requires_of("plain", "app", "1.0.0") == []


def graph_world(store):
    reset(store)
    rel3(store, "libz", "1.0.0")
    rel3(store, "libz", "1.1.0")
    rel3(store, "api", "1.0.0", [req("libz", None, "1.1.0")])
    rel3(store, "worker", "1.0.0", [req("libz", None, "1.1.0")])
    rel3(store, "tool", "1.0.0")
    advisory(store, package="libz", ranges=[{"introduced": None, "fixed": "1.1.0"}], day=1)
    advisory(store, advisory_id="A2", package="tool",
             ranges=[{"introduced": None, "fixed": "1.1.0"}], day=1)


def running(*items):
    return [{"ecosystem": "plain", "package": p, "version": v} for p, v in items]


def test_r10_r11_via_lists_top_level_packages_in_package_order(store):
    graph_world(store)
    scan(store, packages=running(("libz", "1.0.0"), ("worker", "1.0.0"), ("api", "1.0.0"),
                                 ("tool", "1.0.0")), day=2)
    rows = {r["advisory_id"]: r for r in store.list_exposures(ops())["exposures"]}
    assert rows["A1"]["via"] == ["api", "worker"]
    assert rows["A2"]["via"] == ["tool"]
    assert [r["via"] for r in store.open_exposure_rows()] == [["api", "worker"], ["tool"]]
    # a requirement on a package that is not running adds no edge; libz alone is top-level
    scan(store, packages=running(("libz", "1.0.0")), day=3)
    assert store.list_exposures(ops())["exposures"][0]["via"] == ["libz"]
    # the requirement need not hold for the edge to count
    rel3(store, "api", "2.0.0", [req("libz", "1.1.0", None)], day=3)
    scan(store, packages=running(("libz", "1.0.0"), ("api", "2.0.0")), day=4)
    assert store.list_exposures(ops())["exposures"][0]["via"] == ["api"]


def test_r11_cycle_has_no_top_level_package(store):
    reset(store)
    rel3(store, "a", "1.0.0", [req("b")])
    rel3(store, "b", "1.0.0", [req("a")])
    advisory(store, package="a", ranges=[{"introduced": None, "fixed": "2.0.0"}])
    scan(store, packages=running(("a", "1.0.0"), ("b", "1.0.0")), day=1)
    assert store.list_exposures(ops())["exposures"][0]["via"] == []


def fleet(store):
    """libz exposure opens day 2, version changes day 4 (still covered), closes day 6."""
    reset(store)
    for v in ("1.0.0", "1.0.5", "1.1.0"):
        rel3(store, "libz", v)
    rel3(store, "api", "1.0.0", [req("libz")])
    advisory(store, ranges=[{"introduced": None, "fixed": "1.1.0"}], severity=75, day=1)
    store.change_deployment("d1", {"day": 2, "criticality": 4})
    scan(store, packages=running(("libz", "1.0.0")), day=2)
    store.flag_exploited("A1", {"day": 3})
    scan(store, packages=running(("libz", "1.0.5"), ("api", "1.0.0")), day=4)
    store.change_deployment("d1", {"day": 5, "criticality": 1, "windows": [2]})
    scan(store, packages=running(("libz", "1.1.0"), ("api", "1.0.0")), day=6)
    store.add_advisory({"advisory_id": "A3", "package": "api", "ecosystem": "plain",
                        "ranges": [{"introduced": None, "fixed": "2.0.0"}], "severity": 10,
                        "likelihood": 5, "day": 8})


def exp_at(store, day, **kw):
    return store.list_exposures(ops(), as_of=day, **kw)["exposures"]


def test_r25_r26_exposures_as_of_show_open_version_via_exploited_overdue(store):
    fleet(store)
    assert exp_at(store, 0) == [] and exp_at(store, 1) == []
    row = exp_at(store, 2)[0]
    assert (row["version"], row["via"], row["exploited"], row["overdue"]) == (
        "1.0.0", ["libz"], False, False)
    assert row["opened_day"] == 2 and row["fix_by"] == 32
    assert exp_at(store, 3)[0]["exploited"] is True
    row4 = exp_at(store, 4)[0]
    assert (row4["version"], row4["via"]) == ("1.0.5", ["api"])
    assert exp_at(store, 5)[0]["version"] == "1.0.5"
    assert exp_at(store, 6) == []
    assert [r["advisory_id"] for r in exp_at(store, 8)] == ["A3"]
    # open and overdue as of a day after fix_by
    store2 = core.Store(store.data_dir + "-2")
    store2.reset(fixture_body())
    rel3(store2, "libz", "1.0.0")
    rel3(store2, "libz", "1.2.0")
    advisory(store2, severity=95, day=0)
    scan(store2, day=1)
    for day in (7, 8, 9):
        store2.add_release({"package": "x", "version": f"1.0.{day}", "day": day})
    assert exp_at(store2, 8)[0]["overdue"] is False
    assert exp_at(store2, 9)[0]["overdue"] is True
    # as_of at the highest day equals the live view
    assert store2.list_exposures(ops(), as_of=9) == store2.list_exposures(ops())
    assert store2.summary(as_of=9) == store2.summary()
    assert store.list_exposures(ops(), as_of=8) == store.list_exposures(ops())


def test_r26_as_of_keeps_other_query_parameters(store):
    fleet(store)
    scan(store, "d2", packages=running(("libz", "1.0.0")), day=8)
    both = exp_at(store, 8)
    assert [(r["deployment_id"], r["advisory_id"]) for r in both] == [
        ("d1", "A3"), ("d2", "A1")]
    page = store.list_exposures(ops(), deployment_id="d2", as_of=8, limit=1)
    assert len(page["exposures"]) == 1 and page["has_more"] is False
    page = store.list_exposures(ops(), as_of=8, limit=1)
    assert page["exposures"] == both[:1] and page["has_more"] is True
    assert store.list_exposures(ops(), after="d1/A3", as_of=8)["exposures"] == both[1:]
    assert store.list_exposures(ops(), after="d2/A1", as_of=8) == {"exposures": [], "has_more": False}
    assert store.list_exposures(ops(), ecosystem="heron", as_of=8)["exposures"] == []
    team1 = {"kind": "team", "team_id": "t1"}
    assert [r["advisory_id"] for r in store.list_exposures(team1, as_of=8)["exposures"]] == ["A3"]
    assert store.list_exposures({"kind": "team", "team_id": "t2"}, as_of=8)["exposures"][0]["deployment_id"] == "d2"


def test_r27_summary_as_of_uses_weights_on_that_day(store):
    fleet(store)
    assert store.summary(as_of=1) == {"day": 1, "open_exposures": 0, "overdue": 0,
                                      "exploited_open": 0, "risk": 0}
    assert store.summary(as_of=2) == {"day": 2, "open_exposures": 1, "overdue": 0,
                                      "exploited_open": 0, "risk": 4 * 75}
    assert store.summary(as_of=3)["risk"] == 4 * 75 * 10
    assert store.summary(as_of=3)["exploited_open"] == 1
    assert store.summary(as_of=5)["risk"] == 1 * 75 * 10
    assert store.summary(as_of=6) == {"day": 6, "open_exposures": 0, "overdue": 0,
                                      "exploited_open": 0, "risk": 0}
    assert store.summary(as_of=8)["day"] == 8
    assert store.summary()["day"] == 8


def test_r27_summary_as_of_counts_overdue_and_exploited(store):
    reset(store)
    rel3(store, "libz", "1.0.0")
    rel3(store, "libz", "1.2.0")
    advisory(store, severity=95, day=0)
    scan(store, day=1)
    store.flag_exploited("A1", {"day": 4})
    store.add_release({"package": "x", "version": "1.0.0", "day": 10})
    assert store.summary(as_of=9) == {"day": 9, "open_exposures": 1, "overdue": 1,
                                      "exploited_open": 1, "risk": 3 * 95 * 10 * 5}
    assert store.summary(as_of=3)["risk"] == 3 * 95
    assert store.summary(as_of=8)["overdue"] == 0


def test_r29_deployment_as_of(store):
    fleet(store)
    d = store.get_deployment("d1", ops(), as_of=1)
    assert d == {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3],
                 "packages": [], "last_scan_day": None}
    d = store.get_deployment("d1", ops(), as_of=2)
    assert d["criticality"] == 4 and d["last_scan_day"] == 2
    assert d["packages"] == running(("libz", "1.0.0"))
    d = store.get_deployment("d1", ops(), as_of=5)
    assert (d["criticality"], d["windows"], d["last_scan_day"]) == (1, [2], 4)
    assert d["packages"] == running(("api", "1.0.0"), ("libz", "1.0.5"))
    assert store.get_deployment("d1", ops(), as_of=8) == store.get_deployment("d1", ops())
    assert store.get_deployment("d2", ops(), as_of=8)["last_scan_day"] is None
    with pytest.raises(core.ApiError) as exc:
        store.get_deployment("d2", {"kind": "team", "team_id": "t1"}, as_of=2)
    assert exc.value.status == 404
    with pytest.raises(core.ApiError) as exc:
        store.get_deployment("ghost", ops(), as_of=2)
    assert exc.value.status == 404


def test_r23_r24_as_of_range_is_validated(store):
    fleet(store)
    for bad in (9, 100, -1):
        invalid(store.summary, bad)
        invalid(lambda b=bad: store.list_exposures(ops(), as_of=b))
        invalid(lambda b=bad: store.get_deployment("d1", ops(), as_of=b))
    invalid(lambda: store.list_exposures(ops(), as_of=True))
    invalid(lambda: store.summary(as_of=1.5))
    # as_of range is checked before the unknown deployment filter
    invalid(lambda: store.list_exposures(ops(), deployment_id="ghost", as_of=99))
    assert store.summary(as_of=0)["day"] == 0
    reset(store)
    assert store.summary(as_of=0)["day"] == 0
    invalid(store.summary, 1)


def test_r25_history_survives_restart_and_export_roundtrip(store, tmp_path):
    fleet(store)
    want = {d: (exp_at(store, d), store.summary(as_of=d), store.get_deployment("d1", ops(), as_of=d))
            for d in range(0, 9)}
    reopened = core.Store(store.data_dir)
    for d in range(0, 9):
        assert (exp_at(reopened, d), reopened.summary(as_of=d),
                reopened.get_deployment("d1", ops(), as_of=d)) == want[d]
    doc = store.export_state()
    other = core.Store(str(tmp_path / "other"))
    other.import_state(json.loads(json.dumps(doc)))
    assert other.export_state() == doc
    for d in range(0, 9):
        assert (exp_at(other, d), other.summary(as_of=d),
                other.get_deployment("d1", ops(), as_of=d)) == want[d]
    # more requests after import keep extending the same history
    other.add_release({"package": "x", "version": "1.0.0", "day": 9})
    assert exp_at(other, 8) == want[8][0]
    assert other.summary(as_of=9)["day"] == 9
    again = core.Store(str(tmp_path / "other"))
    assert again.summary(as_of=9)["day"] == 9 and exp_at(again, 4) == want[4][0]


def test_r25_snapshot_only_reopen_after_reset_and_wal_replay(store):
    fleet(store)
    store.reset(fixture_body())
    assert exp_at(store, 0) == []
    rel3(store, "libz", "1.0.0")
    rel3(store, "libz", "1.2.0")
    advisory(store, day=0)
    scan(store, day=1)
    reopened = core.Store(store.data_dir)
    assert exp_at(reopened, 1)[0]["version"] == "1.0.0"
    assert exp_at(reopened, 0) == []


def stage2_world(tmp_path):
    old = core.Store(str(tmp_path / "old"))
    old.reset(fixture_body())
    rel3(old, "libz", "1.0.0")
    rel3(old, "libz", "1.2.0")
    advisory(old, day=0)
    scan(old, day=2)
    old.change_deployment("d1", {"day": 3, "criticality": 5})
    old.flag_exploited("A1", {"day": 4})
    old.put_idem("feed", "k1", {"path": "/releases", "body_hash": "h", "status": 201,
                                "body": {"release": {"package": "libz", "version": "1.0.0", "day": 0}}})
    return old, to_stage2(stage3(old))


def test_r30_r31_r32_r33_import_stage2_document(tmp_path):
    old, doc = stage2_world(tmp_path)
    assert doc["format"] == "exposure-stage2-export-v1"
    new = core.Store(str(tmp_path / "new"))
    new.import_state(doc)
    # R31: releases require nothing; packages keep their ecosystem; quarter continues
    assert new.requires_of("plain", "libz", "1.0.0") == []
    assert new.deployment_packages("d1") == {("plain", "libz"): "1.0.0"}
    assert new.summary() == old.summary()
    assert new.list_exposures(ops())["exposures"][0]["via"] == ["libz"]
    new.add_release({"package": "libz", "version": "1.3.0", "day": 5})
    with pytest.raises(core.ApiError) as exc:
        new.add_release({"package": "libz", "version": "1.2.0", "day": 6})
    assert exc.value.code == "already_released"
    with pytest.raises(core.ApiError) as exc:
        new.add_release({"package": "libz", "version": "1.4.0", "day": 1})
    assert exc.value.code == "stale_time"
    # R32: earlier response repeated exactly
    assert new.get_idem("feed", "k1") == old.get_idem("feed", "k1")
    # R33: as_of must be at least the highest day the document records (4)
    for day in (0, 3):
        invalid(new.summary, day)
        invalid(lambda d=day: new.list_exposures(ops(), as_of=d))
        invalid(lambda d=day: new.get_deployment("d1", ops(), as_of=d))
    assert new.summary(as_of=4) == old.summary()
    assert new.summary(as_of=5)["day"] == 5
    assert new.list_exposures(ops(), as_of=4) == old.list_exposures(ops())
    d = new.get_deployment("d1", ops(), as_of=4)
    assert (d["criticality"], d["last_scan_day"]) == (5, 2)
    # the floor survives a restart and a stage-3 export/import
    again = core.Store(str(tmp_path / "new"))
    invalid(again.summary, 3)
    other = core.Store(str(tmp_path / "third"))
    other.import_state(stage3(new))
    invalid(other.summary, 3)
    assert new.highest_day > 4
    invalid(other.summary, new.highest_day - 1)
    assert other.summary(as_of=new.highest_day) == new.summary()
    # history after the import: close the exposure by upgrading on day 6
    new.scan("d1", {"day": 6, "packages": running(("libz", "1.2.0"))})
    assert new.summary(as_of=5)["open_exposures"] == 1
    assert new.summary(as_of=6)["open_exposures"] == 0


def test_r33_import_of_stage2_document_with_no_history_floor_zero(tmp_path):
    old = core.Store(str(tmp_path / "old"))
    old.reset(fixture_body())
    new = core.Store(str(tmp_path / "new"))
    new.import_state(to_stage2(stage3(old)))
    assert new.summary(as_of=0)["day"] == 0
    invalid(new.summary, 1)


def test_import_rejects_malformed_stage3_history(tmp_path):
    old, _doc = stage2_world(tmp_path)
    good = stage3(old)
    new = core.Store(str(tmp_path / "new"))
    before = new.export_state()
    for mutate in (
        lambda p: p["history"]["episodes"].clear(),
        lambda p: p["history"].update(changes={}),
        lambda p: p.update(import_floor=99),
        lambda p: p["history"]["scans"]["d1"].append([1, "x"]),
        lambda p: p["releases"][0].update(requires=[{"package": "libz", "range": {}}]),
        lambda p: p["releases"][0].pop("requires"),
    ):
        bad = json.loads(json.dumps(good))
        mutate(bad["payload"])
        bad["checksum"] = core._canonical_hash(bad["payload"])
        invalid(new.import_state, bad)
    assert new.export_state() == before
    # a stage-3 document may not carry the stage-2 key set
    stage2_shaped = to_stage2(good)
    stage2_shaped["format"] = core.STAGE3_FORMAT
    invalid(new.import_state, stage2_shaped)
    assert new.export_state() == before


def test_r4_requires_survive_export_and_reopen(store, tmp_path):
    reset(store)
    rel3(store, "app", "2.1.0", [req("libz", "1.2.0", "2.0.0")], day=3)
    reopened = core.Store(store.data_dir)
    assert reopened.requires_of("plain", "app", "2.1.0") == [req("libz", "1.2.0", "2.0.0")]
    other = core.Store(str(tmp_path / "o"))
    other.import_state(store.export_state())
    assert other.requires_of("plain", "app", "2.1.0") == [req("libz", "1.2.0", "2.0.0")]
    assert other.export_state() == store.export_state()


# ===== stage 4: amendments, withdrawals, since, moments, known, acceptances, import =====

def err(call, status, code, *args, **kw):
    with pytest.raises(core.ApiError) as exc:
        call(*args, **kw)
    assert (exc.value.status, exc.value.code) == (status, code)


def world(store, severity=80, scan_day=2):
    reset(store)
    for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
        release(store, version=v)
    advisory(store, severity=severity, likelihood=100, day=0)
    scan(store, day=scan_day)
    return store


def amend(store, advisory_id="A1", day=5, **body):
    return store.amend_advisory(advisory_id, dict(body, day=day))


def withdraw(store, advisory_id="A1", day=5):
    return store.withdraw_advisory(advisory_id, {"day": day})


def flag(store, advisory_id="A1", day=5, **body):
    return store.flag_exploited(advisory_id, dict(body, day=day))


def accept(store, deployment_id="d1", advisory_id="A1", until=20, day=3, caller=None):
    return store.create_acceptance({"deployment_id": deployment_id, "advisory_id": advisory_id,
                                    "until": until, "day": day}, caller or ops())


def rows(store, **kw):
    return {(r["deployment_id"], r["advisory_id"]): r
            for r in store.list_exposures(ops(), limit=500, **kw)["exposures"]}


def test_r6_r7_r10_amend_changes_ranges_and_severity_and_shows_amended_day(store):
    world(store, severity=80)
    got = amend(store, day=5, severity=30, ranges=[{"introduced": "1.0.0", "fixed": "1.1.0"}])
    adv = got["advisory"]
    assert (adv["severity"], adv["amended_day"], adv["withdrawn_day"]) == (30, 5, None)
    assert adv["ranges"] == [{"introduced": "1.0.0", "fixed": "1.1.0"}]
    assert store.get_advisory("A1")["amended_day"] == 5
    amend(store, day=6, severity=95)
    assert store.get_advisory("A1")["amended_day"] == 6
    assert store.get_advisory("A1")["ranges"] == [{"introduced": "1.0.0", "fixed": "1.1.0"}]


def test_r6_amend_check_order_and_errors(store):
    world(store)
    err(store.amend_advisory, 404, "not_found", "NOPE", {"day": 5, "severity": 1})
    withdraw(store, day=6)
    err(store.amend_advisory, 409, "withdrawn", "A1", {"day": 7, "severity": 1})


def test_r6_amend_ranges_are_checked_against_the_advisorys_ecosystem(store):
    world(store)
    err(store.amend_advisory, 422, "validation_failed", "A1",
        {"day": 5, "ranges": [{"introduced": "1:1.0", "fixed": None}]})
    assert store.get_advisory("A1")["amended_day"] is None


def test_r6_amend_with_a_stale_day_is_refused_and_leaves_no_trace(store):
    world(store)
    release(store, package="other", version="1.0.0", day=30)
    err(store.amend_advisory, 409, "stale_time", "A1", {"day": 3, "severity": 1})
    assert store.get_advisory("A1")["amended_day"] is None
    assert store.get_advisory("A1")["severity"] == 80


def test_r11_r12_r15_since_sets_the_exploited_day_and_defaults_to_day(store):
    world(store)
    advisory(store, "A2", day=2)
    got = flag(store, day=9, since=4)
    assert got["advisory"]["exploited_day"] == 4
    assert flag(store, "A2", day=9)["advisory"]["exploited_day"] == 9


def test_r13_r14_flag_errors_withdrawn_already_exploited_before_publication(store):
    world(store)
    advisory(store, "A2", day=3)
    err(store.flag_exploited, 409, "before_publication", "A2", {"day": 5, "since": 2})
    flag(store, "A2", day=5, since=3)
    err(store.flag_exploited, 409, "already_exploited", "A2", {"day": 6, "since": 1})
    withdraw(store, "A2", day=6)
    err(store.flag_exploited, 409, "withdrawn", "A2", {"day": 7})
    err(store.flag_exploited, 404, "not_found", "ZZ", {"day": 7})


def test_r12_since_equal_to_day_and_to_publication_day_are_accepted(store):
    world(store)
    advisory(store, "A2", day=3)
    advisory(store, "A3", day=4)
    assert flag(store, "A3", day=4, since=4)["advisory"]["exploited_day"] == 4
    assert flag(store, "A2", day=7, since=3)["advisory"]["exploited_day"] == 3


def test_r9_r16_r17_withdrawal_removes_the_exposure_from_its_day_on(store):
    world(store)
    assert ("d1", "A1") in rows(store)
    withdraw(store, day=5)
    assert ("d1", "A1") not in rows(store)
    assert ("d1", "A1") in rows(store, as_of=4)
    assert ("d1", "A1") not in rows(store, as_of=5)
    assert store.get_advisory("A1")["withdrawn_day"] == 5
    assert "A1" not in store.advisories
    assert store.summary()["open_exposures"] == 0
    err(store.withdraw_advisory, 409, "withdrawn", "A1", {"day": 6})


def test_r18_r19_amendment_that_widens_ranges_opens_an_exposure_that_day(store):
    world(store)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.2.0"}], day=3)
    assert rows(store) == {}
    amend(store, day=6, ranges=[{"introduced": "1.0.0", "fixed": "1.3.0"}])
    got = rows(store)
    assert got[("d1", "A1")]["opened_day"] == 6
    assert ("d1", "A1") not in rows(store, as_of=5)
    assert ("d1", "A1") in rows(store, as_of=6)


def test_r18_r20_fix_by_uses_the_severity_of_the_day_read(store):
    world(store, severity=80)
    base = rows(store)[("d1", "A1")]
    assert (base["opened_day"], base["fix_by"]) == (2, 32)
    amend(store, day=5, severity=95)
    now = rows(store)[("d1", "A1")]
    assert now["fix_by"] == 2 + 7
    assert rows(store, as_of=4)[("d1", "A1")]["fix_by"] == 32
    assert rows(store, as_of=5)[("d1", "A1")]["fix_by"] == 9


def test_r21_r22_a_late_scan_is_accepted_14_days_below_the_highest_day_not_15(store):
    world(store)
    release(store, package="other", version="1.0.0", day=30)
    err(store.scan, 409, "stale_time", "d2", {"day": 15, "packages": []})
    got = store.scan("d2", {"day": 16, "packages": [
        {"ecosystem": "plain", "package": "libz", "version": "1.0.0"}]})
    assert got is not None
    assert store.deployments_data["d2"]["last_scan_day"] == 16


def test_r23_r24_other_requests_below_the_highest_day_are_stale(store):
    world(store)
    release(store, package="other", version="1.0.0", day=9)
    err(store.add_release, 409, "stale_time",
        {"ecosystem": "plain", "package": "x", "version": "1.0.0", "day": 8})
    err(store.create_yank, 409, "stale_time",
        {"ecosystem": "plain", "package": "libz", "version": "1.2.0", "day": 8})
    err(store.withdraw_advisory, 409, "stale_time", "A1", {"day": 8})
    err(store.create_plan, 409, "stale_time", 8, 1)


def test_r25_r26_a_late_scan_changes_only_what_its_day_and_the_next_scan_decide(store):
    world(store)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.2.0"}], day=10)
    assert rows(store) == {}
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.1.0"}], day=6)
    assert rows(store) == {}
    got = rows(store, as_of=7)
    assert got[("d1", "A1")]["version"] == "1.1.0"
    assert rows(store, as_of=5)[("d1", "A1")]["version"] == "1.0.0"
    assert rows(store, as_of=9)[("d1", "A1")]["version"] == "1.1.0"
    assert ("d1", "A1") not in rows(store, as_of=10)
    assert store.deployments_data["d1"]["last_scan_day"] == 10


def test_r25_late_scan_closing_an_exposure_before_the_latest_scan(store):
    world(store)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], day=10)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.3.0"}], day=6)
    assert rows(store, as_of=5)[("d1", "A1")]["opened_day"] == 2
    assert ("d1", "A1") not in rows(store, as_of=7)
    live = rows(store)[("d1", "A1")]
    assert live["opened_day"] == 10


def test_r27_r29_known_reads_the_state_as_known_at_the_end_of_that_day(store):
    world(store)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.2.0"}], day=10)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.1.0"}], day=6)
    assert rows(store, as_of=7, known=10)[("d1", "A1")]["version"] == "1.1.0"
    assert rows(store, as_of=7)[("d1", "A1")]["version"] == "1.1.0"
    assert rows(store, as_of=7, known=9)[("d1", "A1")]["version"] == "1.0.0"
    assert rows(store, as_of=9, known=9)[("d1", "A1")]["version"] == "1.0.0"
    assert store.summary(as_of=7, known=9)["open_exposures"] == 1
    assert store.summary(as_of=9, known=10)["open_exposures"] == 1
    assert store.summary(as_of=10, known=10)["open_exposures"] == 0


def test_r27_known_does_not_change_the_live_state(store):
    world(store)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.2.0"}], day=10)
    before = store.export_state()
    rows(store, as_of=4, known=5)
    store.summary(as_of=4, known=9)
    assert store.export_state() == before


def test_r28_known_validation(store):
    world(store)
    release(store, package="other", version="1.0.0", day=10)
    err(store.list_exposures, 422, "validation_failed", ops(), known=9)
    err(store.list_exposures, 422, "validation_failed", ops(), as_of=5, known=4)
    err(store.list_exposures, 422, "validation_failed", ops(), as_of=5, known=11)
    err(store.summary, 422, "validation_failed", None, 5)
    err(store.summary, 422, "validation_failed", 5, 4)
    err(store.summary, 422, "validation_failed", 5, 11)
    assert store.summary(as_of=5, known=10)["day"] == 5
    assert store.summary(as_of=5, known=5)["day"] == 5


def test_r31_r32_r33_acceptance_record_and_exposure_view(store):
    world(store)
    got = accept(store, until=40, day=12 - 9)
    assert got == {"acceptance": {"deployment_id": "d1", "advisory_id": "A1",
                                  "from": 3, "until": 40}}
    row = rows(store)[("d1", "A1")]
    assert row["accepted_until"] == 40
    assert rows(store, as_of=2)[("d1", "A1")]["accepted_until"] is None
    assert rows(store, as_of=3)[("d1", "A1")]["accepted_until"] == 40


def test_r33_r34_accepted_exposures_are_not_overdue_and_weigh_nothing(store):
    world(store, severity=80)
    release(store, package="other", version="1.0.0", day=100)
    live = rows(store)[("d1", "A1")]
    assert live["overdue"] is True
    base = store.summary()
    assert base["overdue"] == 1 and base["risk"] > 0
    accept(store, until=120, day=100)
    row = rows(store)[("d1", "A1")]
    assert (row["overdue"], row["accepted_until"]) == (False, 120)
    assert store.summary()["risk"] == 0
    assert store.exposure_weight(store.open_exposure_rows()[0], 100) == 0
    assert store.accepted_on("d1", "A1", 100) is True
    assert store.accepted_on("d1", "A1", 121) is False
    assert store.accepted_on("d1", "A1", 99) is False


def test_r35_r36_acceptance_errors_and_team_scope(store):
    world(store)
    err(store.create_acceptance, 409, "not_exposed",
        {"deployment_id": "d2", "advisory_id": "A1", "until": 9, "day": 3}, ops())
    err(store.create_acceptance, 404, "not_found",
        {"deployment_id": "nope", "advisory_id": "A1", "until": 9, "day": 3}, ops())
    t2 = {"kind": "team", "team_id": "t2"}
    err(store.create_acceptance, 404, "not_found",
        {"deployment_id": "d1", "advisory_id": "A1", "until": 9, "day": 3}, t2)
    t1 = {"kind": "team", "team_id": "t1"}
    assert accept(store, caller=t1)["acceptance"]["until"] == 20
    withdraw(store, day=7)
    err(store.create_acceptance, 409, "not_exposed",
        {"deployment_id": "d1", "advisory_id": "A1", "until": 9, "day": 8}, ops())


def test_r37_a_later_acceptance_extends_and_the_larger_until_wins(store):
    world(store)
    accept(store, until=10, day=3)
    accept(store, until=30, day=4)
    accept(store, until=15, day=5)
    assert store.accepted_until("d1", "A1", 5) == 30
    assert store.accepted_until("d1", "A1", 3) == 10


def test_r39_r40_a_scan_that_closes_the_exposure_ends_it_even_when_accepted(store):
    world(store)
    accept(store, until=40, day=3)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.2.0"}], day=6)
    assert rows(store) == {}
    assert rows(store, as_of=5)[("d1", "A1")]["accepted_until"] == 40
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], day=8)
    assert rows(store)[("d1", "A1")]["opened_day"] == 8
    assert rows(store)[("d1", "A1")]["accepted_until"] == 40


def doc_world(store):
    world(store)
    advisory(store, "A2", package="libz", ranges=[{"introduced": "1.0.0", "fixed": "1.1.0"}], day=2)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], day=3)
    amend(store, day=5, severity=50)
    flag(store, "A2", day=6, since=2)
    accept(store, until=30, day=7)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.1.0"}], day=5)
    return store


def flat(mapping):
    return {f"{d}/{a}": row for (d, a), row in mapping.items()}


def snapshot(store):
    rows = lambda *a, **k: flat(globals()["rows"](*a, **k))  # noqa: E731
    out = {"live": rows(store), "summary": store.summary(),
           "advisories": {a: store.get_advisory(a) for a in ("A1", "A2")}}
    for day in range(0, 8):
        out[f"as_of{day}"] = rows(store, as_of=day)
        for known in range(day, 8):
            out[f"as_of{day}_k{known}"] = rows(store, as_of=day, known=known)
    return json.loads(json.dumps(out, sort_keys=True))


def test_r46_r47_export_import_round_trip_keeps_all_readings(store, tmp_path):
    doc_world(store)
    doc = json.loads(json.dumps(store.export_state()))
    other = core.Store(str(tmp_path / "o"))
    other.import_state(doc)
    assert other.export_state() == doc
    assert snapshot(other) == snapshot(store)
    assert other.highest_day == store.highest_day


def test_r46_reopen_replays_snapshot_and_wal(store):
    doc_world(store)
    reopened = core.Store(store.data_dir)
    assert snapshot(reopened) == snapshot(store)
    assert reopened.export_state() == store.export_state()
    scan(reopened, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], day=9)
    again = core.Store(store.data_dir)
    assert snapshot(again) == snapshot(reopened)


def test_r46_a_torn_wal_tail_is_dropped_on_reopen(store):
    doc_world(store)
    expected = snapshot(store)
    wal = pathlib.Path(store.data_dir) / "wal.log"
    candidates = [p for p in pathlib.Path(store.data_dir).iterdir() if "wal" in p.name]
    assert candidates, "no wal file"
    with open(candidates[0], "ab") as handle:
        handle.write(b'{"seq": 99, "op": "sca')
    assert snapshot(core.Store(store.data_dir)) == expected
    del wal


def test_r47_late_scan_state_equals_a_store_fed_in_day_order(store, tmp_path):
    reset(store)
    for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
        release(store, version=v)
    advisory(store, ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}], severity=60, day=0)
    seq = [("d1", "1.0.0", 4), ("d2", "1.1.0", 6), ("d1", "1.2.0", 12), ("d1", "1.1.0", 8),
           ("d2", "1.3.0", 14), ("d2", "1.0.0", 10), ("d1", "1.0.0", 11)]
    for dep, ver, day in seq:
        scan(store, dep, [{"ecosystem": "plain", "package": "libz", "version": ver}], day)
    ordered = core.Store(str(tmp_path / "ordered"))
    reset(ordered)
    for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
        release(ordered, version=v)
    advisory(ordered, ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}], severity=60, day=0)
    for dep, ver, day in sorted(seq, key=lambda x: x[2]):
        scan(ordered, dep, [{"ecosystem": "plain", "package": "libz", "version": ver}], day)
    for day in range(0, 15):
        assert rows(store, as_of=day) == rows(ordered, as_of=day), day
    assert rows(store) == rows(ordered)
    assert store.summary() == ordered.summary()


def test_r41_r42_stage3_import_keeps_state_and_has_new_fields_null(store, tmp_path):
    world(store)
    scan(store, packages=[{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], day=8)
    doc = stage3(store)
    new = core.Store(str(tmp_path / "n"))
    new.import_state(doc)
    assert rows(new) == rows(store)
    assert new.get_advisory("A1")["amended_day"] is None
    assert new.get_advisory("A1")["withdrawn_day"] is None
    assert rows(new)[("d1", "A1")]["accepted_until"] is None
    amend(new, day=9, severity=10)
    accept(new, day=9, until=12)


def test_r44_stage3_import_sets_the_scan_and_known_floor_at_the_highest_day(store, tmp_path):
    world(store)
    release(store, package="other", version="1.0.0", day=8)
    new = core.Store(str(tmp_path / "n"))
    new.import_state(stage3(store))
    for day in (7, 0):
        err(new.scan, 409, "stale_time", "d2", {"day": day, "packages": []})
    new.scan("d2", {"day": 8, "packages": []})
    release(new, package="more", version="1.0.0", day=20)
    err(new.scan, 409, "stale_time", "d2", {"day": 7, "packages": []})
    new.scan("d2", {"day": 8, "packages": []})
    err(new.list_exposures, 422, "validation_failed", ops(), as_of=8, known=7)
    err(new.summary, 422, "validation_failed", 8, 7)
    assert new.summary(as_of=8, known=8)["day"] == 8
    err(new.summary, 422, "validation_failed", 7, 9)
    assert new.summary(as_of=8, known=20)["day"] == 8


def test_r44_the_floor_survives_export_and_reopen(store, tmp_path):
    world(store)
    release(store, package="other", version="1.0.0", day=8)
    new = core.Store(str(tmp_path / "n"))
    new.import_state(stage3(store))
    reopened = core.Store(new.data_dir)
    err(reopened.scan, 409, "stale_time", "d2", {"day": 7, "packages": []})
    third = core.Store(str(tmp_path / "t"))
    third.import_state(new.export_state())
    err(third.scan, 409, "stale_time", "d2", {"day": 7, "packages": []})
    err(third.summary, 422, "validation_failed", 8, 7)


def test_r43_idempotency_records_survive_stage3_import_and_stage4_round_trip(store, tmp_path):
    world(store)
    record = {"path": "/advisories/A1/withdrawal", "body_hash": "h", "status": 200,
              "body": {"advisory": {"advisory_id": "A1"}}}
    store.put_idem("ops-token", "k1", record)
    doc = stage3(store)
    new = core.Store(str(tmp_path / "n"))
    new.import_state(doc)
    assert new.get_idem("ops-token", "k1") == record
    assert new.get_idem("ops-token", "k2") is None
    reopened = core.Store(new.data_dir)
    assert reopened.get_idem("ops-token", "k1") == record
    third = core.Store(str(tmp_path / "t"))
    third.import_state(json.loads(json.dumps(store.export_state())))
    assert third.get_idem("ops-token", "k1") == record
    invalid(store.put_idem, "ops-token", "k3", {"path": "/x"})


def test_r6_r9_r30_validators_for_new_bodies():
    assert core.validate_exploited_body({"day": 5, "since": 3})["since"] == 3
    for bad in ({"day": 5, "since": -1}, {"day": 5, "since": True}, {"day": 5, "since": "3"},
                {"day": 5, "extra": 1}):
        invalid(core.validate_exploited_body, bad)
    invalid(core.validate_amendment_body, {"day": 5})
    invalid(core.validate_amendment_body, {"day": 5, "severity": 101})
    invalid(core.validate_amendment_body, {"day": 5, "ranges": []})
    assert core.validate_amendment_body({"day": 5, "severity": 0})["severity"] == 0
    invalid(core.validate_withdrawal_body, {"day": 5, "x": 1})
    assert core.validate_withdrawal_body({"day": 5}) == {"day": 5}
    ok = {"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 12}
    assert core.validate_acceptance_body(ok)["until"] == 40
    invalid(core.validate_acceptance_body, dict(ok, until=11))
    assert core.validate_acceptance_body(dict(ok, until=12))["until"] == 12
    invalid(core.validate_acceptance_body, {k: v for k, v in ok.items() if k != "until"})


def test_r48_a_rejected_request_leaves_the_state_and_the_journal_unchanged(store):
    world(store)
    before = store.export_state()
    err(store.amend_advisory, 422, "validation_failed", "A1",
        {"day": 5, "ranges": [{"introduced": "1:1", "fixed": None}]})
    err(store.create_acceptance, 409, "not_exposed",
        {"deployment_id": "d2", "advisory_id": "A1", "until": 9, "day": 3}, ops())
    err(store.flag_exploited, 404, "not_found", "ZZ", {"day": 5})
    assert store.export_state() == before
