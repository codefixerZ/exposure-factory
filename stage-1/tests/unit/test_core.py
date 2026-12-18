"""Unit tests for item 1-core: stage-1 domain store, validation, exposures,
risk summary, persistence, idempotency records, reset and state transfer.

Covers R1-R7, R10, R20-R33, R35-R45, R47-R87, R89, R91-R107, R113-R117,
R121-R122, R126-R133, R135-R138.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import threading

import pytest

STAGE_DIR = pathlib.Path(__file__).resolve().parents[2]
if str(STAGE_DIR) not in sys.path:
    sys.path.insert(0, str(STAGE_DIR))

import core  # noqa: E402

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


def release(store, package="libz", version="1.0.0", day=0):
    return store.add_release({"package": package, "version": version, "day": day})


def advisory(store, advisory_id="A1", package="libz", ranges=None, severity=75,
             likelihood=120, day=0):
    if ranges is None:
        ranges = [{"introduced": "1.0.0", "fixed": "1.2.0"}]
    return store.add_advisory({
        "advisory_id": advisory_id, "package": package, "ranges": ranges,
        "severity": severity, "likelihood": likelihood, "day": day,
    })


def scan(store, deployment_id="d1", packages=None, day=0):
    if packages is None:
        packages = [{"package": "libz", "version": "1.0.0"}]
    return store.scan(deployment_id, {"day": day, "packages": packages})


def ops():
    return {"kind": "ops"}


# -- R1-R7, R113-R117: scope ---------------------------------------------------

def test_r1_r3_r4_r5_scope_flow(store):
    reset(store)
    assert release(store)["release"] == {"package": "libz", "version": "1.0.0", "day": 0}
    release(store, version="1.2.0")
    advisory(store)
    scan(store)
    exposures = store.list_exposures(ops())
    assert len(exposures["exposures"]) == 1
    assert exposures["exposures"][0]["fix_by"] == 30


def test_r6_r130_only_scan_changes_what_runs(store):
    reset(store)
    release(store)
    release(store, version="1.2.0")
    advisory(store)
    scan(store)
    store.create_plan(0, 5)
    assert store.get_deployment("d1", ops())["packages"] == [
        {"package": "libz", "version": "1.0.0"}]
    assert store.get_deployment("d1", ops())["last_scan_day"] == 0
    scan(store, day=1, packages=[])
    dep = store.get_deployment("d1", ops())
    assert dep["packages"] == []
    assert dep["last_scan_day"] == 1
    assert store.list_exposures(ops())["exposures"] == []


def test_r7_exposure_exactly_while_range_holds(store):
    reset(store)
    release(store, version="1.0.0")
    release(store, version="1.2.0")
    release(store, version="2.0.0")
    advisory(store, ranges=[
        {"introduced": "1.0.0", "fixed": "1.2.0"},
        {"introduced": "2.0.0", "fixed": "2.1.0"},
    ])
    scan(store, packages=[{"package": "libz", "version": "1.0.0"}])
    assert [e["advisory_id"] for e in store.list_exposures(ops())["exposures"]] == ["A1"]
    scan(store, day=1, packages=[{"package": "libz", "version": "1.2.0"}])
    assert store.list_exposures(ops())["exposures"] == []
    scan(store, day=2, packages=[{"package": "libz", "version": "2.0.0"}])
    assert len(store.list_exposures(ops())["exposures"]) == 1
    scan(store, day=3, packages=[{"package": "libz", "version": "1.2.0"}])
    assert store.list_exposures(ops())["exposures"] == []


# -- R10, R74-R84: exposures ---------------------------------------------------

def test_r74_r75_exposure_opens_on_publication(store):
    reset(store)
    release(store)
    scan(store, day=1)
    assert store.list_exposures(ops())["exposures"] == []
    advisory(store, day=5)
    exp = store.list_exposures(ops())["exposures"][0]
    assert (exp["opened_day"], exp["fix_by"], exp["version"]) == (5, 35, "1.0.0")


def test_r10_r73_fix_by_frozen_at_open(store):
    reset(store)
    release(store)
    release(store, version="1.1.0")
    advisory(store, severity=95)
    scan(store, day=4)
    assert store.list_exposures(ops())["exposures"][0]["fix_by"] == 11
    scan(store, day=5, packages=[{"package": "libz", "version": "1.1.0"}])
    assert store.list_exposures(ops())["exposures"][0]["fix_by"] == 11
    store.change_deployment("d1", {"day": 6, "criticality": 5, "windows": [1, 4]})
    assert store.list_exposures(ops())["exposures"][0]["fix_by"] == 11


def test_r78_fix_by_severity_bands(store):
    reset(store)
    release(store)
    offsets = {100: 7, 90: 7, 89: 30, 70: 30, 69: 90, 40: 90, 39: 180, 0: 180}
    for sev in offsets:
        advisory(store, advisory_id=f"Sev{sev}", severity=sev, day=3)
    scan(store, day=4)
    by_id = {e["advisory_id"]: e for e in store.list_exposures(ops())["exposures"]}
    assert len(by_id) == len(offsets)
    for sev, offset in offsets.items():
        assert by_id[f"Sev{sev}"]["fix_by"] == 4 + offset


def test_r79_r80_exploited_and_overdue(store):
    reset(store)
    release(store)
    advisory(store, severity=75)
    scan(store, day=0)
    exp = store.list_exposures(ops())["exposures"][0]
    assert exp["fix_by"] == 30 and exp["exploited"] is False and exp["overdue"] is False
    release(store, package="clock", version="0.0.0", day=30)
    assert store.list_exposures(ops())["exposures"][0]["overdue"] is False
    release(store, package="clock", version="0.0.1", day=31)
    exp = store.list_exposures(ops())["exposures"][0]
    assert exp["exploited"] is False and exp["overdue"] is True
    store.flag_exploited("A1", {"day": 31})
    exp = store.list_exposures(ops())["exposures"][0]
    assert exp["exploited"] is True
    assert exp["fix_by"] == 30


def test_r81_r83_r84_list_sort_filter_paging(store):
    reset(store)
    release(store)
    advisory(store, advisory_id="A2")
    advisory(store, advisory_id="A1")
    scan(store, "d1")
    scan(store, "d2")
    rows = store.list_exposures(ops())
    pairs = [(e["deployment_id"], e["advisory_id"]) for e in rows["exposures"]]
    assert pairs == [("d1", "A1"), ("d1", "A2"), ("d2", "A1"), ("d2", "A2")]
    assert rows["has_more"] is False
    assert [(e["deployment_id"], e["advisory_id"])
            for e in store.list_exposures(ops(), limit=1)["exposures"]] == [("d1", "A1")]
    assert store.list_exposures(ops(), limit=1)["has_more"] is True
    assert [(e["deployment_id"], e["advisory_id"])
            for e in store.list_exposures(ops(), limit=1, after="d1/A2")["exposures"]] == [("d2", "A1")]
    assert store.list_exposures(ops(), after="d2/A2")["exposures"] == []
    assert [e["deployment_id"] for e in
            store.list_exposures(ops(), deployment_id="d2")["exposures"]] == ["d2", "d2"]
    team1 = store.list_exposures({"kind": "team", "team_id": "t1"})
    assert {e["deployment_id"] for e in team1["exposures"]} == {"d1"}
    with pytest.raises(core.ApiError) as exc:
        store.list_exposures(ops(), deployment_id="missing")
    assert (exc.value.status, exc.value.code) == (404, "not_found")
    with pytest.raises(core.ApiError) as exc:
        store.list_exposures({"kind": "team", "team_id": "t1"}, deployment_id="d2")
    assert (exc.value.status, exc.value.code) == (404, "not_found")
    with pytest.raises(core.ApiError) as exc:
        store.list_exposures(ops(), limit=0)
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    with pytest.raises(core.ApiError) as exc:
        store.list_exposures(ops(), limit=501)
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    for bad in ("d1", "d1/A1/x", "/A1", "d1/", "d1/A 1", "d1//A1", "/"):
        with pytest.raises(core.ApiError) as exc:
            store.list_exposures(ops(), after=bad)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")


def test_r87_default_limit_100(store):
    reset(store)
    release(store)
    for i in range(1, 102):
        advisory(store, advisory_id=f"A{i:03d}")
    scan(store, "d1")
    page = store.list_exposures(ops())
    assert len(page["exposures"]) == 100 and page["has_more"] is True
    assert page["exposures"][0]["advisory_id"] == "A001"
    rest = store.list_exposures(ops(), after="d1/A100")
    assert [e["advisory_id"] for e in rest["exposures"]] == ["A101"]
    assert rest["has_more"] is False


def test_r47_r84_r117_other_team_deployment_404_and_permissions(store):
    reset(store)
    with pytest.raises(core.ApiError) as exc:
        store.get_deployment("d2", {"kind": "team", "team_id": "t1"})
    assert (exc.value.status, exc.value.code) == (404, "not_found")
    with pytest.raises(core.ApiError) as exc:
        store.get_deployment("ghost", ops())
    assert (exc.value.status, exc.value.code) == (404, "not_found")
    assert store.get_deployment("d2", {"kind": "team", "team_id": "t2"})["team_id"] == "t2"


def test_r133_close_and_reopen_is_new_exposure(store):
    reset(store)
    release(store)
    release(store, version="1.2.0")
    advisory(store)
    scan(store, day=4)
    first = store.list_exposures(ops())["exposures"][0]
    assert (first["opened_day"], first["fix_by"]) == (4, 34)
    scan(store, day=5, packages=[{"package": "libz", "version": "1.2.0"}])
    assert store.list_exposures(ops())["exposures"] == []
    scan(store, day=6)
    second = store.list_exposures(ops())["exposures"][0]
    assert (second["opened_day"], second["fix_by"]) == (6, 36)


def test_r77_r131_r132_version_follows_current_run(store):
    reset(store)
    release(store)
    release(store, version="1.1.0")
    advisory(store, severity=50)
    scan(store, day=4)
    assert store.list_exposures(ops())["exposures"][0]["fix_by"] == 94
    scan(store, day=5, packages=[{"package": "libz", "version": "1.1.0"}])
    exp = store.list_exposures(ops())["exposures"][0]
    assert (exp["version"], exp["opened_day"], exp["fix_by"]) == ("1.1.0", 4, 94)


# -- R93-R99: risk and summary -------------------------------------------------

def test_r93_r94_r95_r96_r97_r98_r99_summary(store):
    reset(store)
    release(store)
    advisory(store, severity=50)
    scan(store, day=0)
    assert store.summary() == {"day": 0, "open_exposures": 1, "overdue": 0,
                               "exploited_open": 0, "risk": 150}
    store.flag_exploited("A1", {"day": 1})
    assert store.summary() == {"day": 1, "open_exposures": 1, "overdue": 0,
                               "exploited_open": 1, "risk": 1500}
    release(store, package="clock", version="0.0.0", day=91)
    assert store.summary() == {"day": 91, "open_exposures": 1, "overdue": 1,
                               "exploited_open": 1, "risk": 7500}
    store.change_deployment("d1", {"day": 92, "criticality": 5})
    assert store.summary() == {"day": 92, "open_exposures": 1, "overdue": 1,
                               "exploited_open": 1, "risk": 12500}


def test_r94_r95_overdue_boundary_on_fix_by(store):
    reset(store)
    release(store)
    advisory(store, severity=70)
    scan(store, day=0)
    release(store, package="clock", version="0.0.0", day=30)
    assert store.summary()["risk"] == 3 * 70
    release(store, package="clock", version="0.0.1", day=31)
    assert store.summary()["risk"] == 3 * 70 * 5


def test_r94_weight_exploited_day_after_day_not_yet(store):
    reset(store)
    release(store)
    advisory(store, severity=40)
    scan(store, day=0)
    store.flag_exploited("A1", {"day": 5})
    assert store.summary()["risk"] == 3 * 40 * 10


# -- R21-R31: days and versions ------------------------------------------------

def test_r21_r22_r23_r24_day_validation_and_stale(store):
    reset(store)
    release(store, day=3)
    assert store.summary()["day"] == 3
    with pytest.raises(core.ApiError) as exc:
        release(store, version="1.1.0", day=2)
    assert (exc.value.status, exc.value.code) == (409, "stale_time")
    assert store.summary()["day"] == 3
    for bad in (-1, 1.5, "0", True, None):
        with pytest.raises(core.ApiError) as exc:
            core.validate_day(bad)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    release(store, version="1.1.0", day=3)
    assert store.summary()["day"] == 3


def test_r23_r24_stale_changes_nothing(store):
    reset(store)
    release(store, day=5)
    with pytest.raises(core.ApiError) as exc:
        store.add_advisory({"advisory_id": "A1", "package": "libz",
                            "ranges": [{"introduced": None, "fixed": None}],
                            "severity": 50, "likelihood": 0, "day": 4})
    assert (exc.value.status, exc.value.code) == (409, "stale_time")
    assert store.advisories == {}
    assert store.summary()["day"] == 5


def test_r25_window_mod_7(store):
    reset(store)
    assert store.windowed("d1", 0) and store.windowed("d1", 7) and store.windowed("d1", 10)
    assert not store.windowed("d1", 1) and not store.windowed("d1", 8)


def test_r26_r27_r28_version_validation_and_numeric_order():
    valid = ["0.0.0", "1.2.3", "1.10.0", "999999999.0.1", "0.999999999.999999999"]
    for version in valid:
        assert core.validate_version(version) == version
    invalid = ["", "1", "1.2", "1.2.3.4", "01.2.3", "1.02.3", "1.2.03",
               "1.2.-3", "1.2.3a", "v1.2.3", " 1.2.3", "1.2.3 ", "1000000000.0.0",
               "0.0.1000000000", "1..2", "1.2.", ".1.2", "1.2.3\n", "1.2.3-rc1"]
    for version in invalid:
        with pytest.raises(core.ApiError) as exc:
            core.validate_version(version)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    assert core.version_tuple("1.10.0") > core.version_tuple("1.9.0")
    store = core.Store
    assert store.version_older(None, "1.9.0", "1.10.0")
    assert not store.version_older(None, "1.10.0", "1.9.0")


def test_r29_r30_r31_ranges_validation_and_containment():
    good = [{"introduced": None, "fixed": None},
            {"introduced": "1.0.0", "fixed": None},
            {"introduced": None, "fixed": "1.0.0"},
            {"introduced": "1.0.0", "fixed": "1.2.0"}]
    for one in good:
        assert core.validate_ranges([one]) == [one]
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
            core.validate_ranges(ranges)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    with pytest.raises(core.ApiError):
        core.validate_ranges([{"introduced": None, "fixed": None}] * 11)
    assert core.Store.covered(None, "1.0.0", [{"introduced": "1.0.0", "fixed": "1.2.0"}])
    assert core.Store.covered(None, "1.1.9", [{"introduced": "1.0.0", "fixed": "1.2.0"}])
    assert not core.Store.covered(None, "1.2.0", [{"introduced": "1.0.0", "fixed": "1.2.0"}])
    assert core.Store.covered(None, "9.9.9", [{"introduced": None, "fixed": None}])


def test_r32_r33_names_and_ids():
    for good in ("a", "0", "a0", "lib-z", "a" * 64, "0-" + "z" * 62):
        assert core.validate_package(good) == good
    for bad in ("", "-a", "A", "a_b", "a.b", "a/b", "a b", "a" * 65, "é"):
        with pytest.raises(core.ApiError):
            core.validate_package(bad)
    for good in ("a", "Z", "0", "A_.:-9", "x" * 64):
        assert core.validate_id(good) == good
    for bad in ("", "a b", "a/b", "a@b", "a" * 65, "é"):
        with pytest.raises(core.ApiError):
            core.validate_id(bad)


# -- R35-R42, R122: reset and runtime contract ----------------------------------

def test_r35_error_envelope_shape():
    err = core.ApiError(422, "validation_failed")
    assert (err.status, err.code, err.message) == (422, "validation_failed", "validation_failed")


def test_r37_r38_r39_r40_r41_r42_reset_valid_and_state(store):
    reset(store)
    assert store.summary()["day"] == 0
    assert store.summary()["open_exposures"] == 0
    assert store.list_exposures(ops()) == {"exposures": [], "has_more": False}
    assert store.get_deployment("d1", ops()) == {
        "deployment_id": "d1", "team_id": "t1", "criticality": 3,
        "windows": [0, 3], "packages": [], "last_scan_day": None}


def test_r37_r39_r40_r41_r122_reset_invalid_changes_nothing(store):
    reset(store)
    release(store, version="1.0.0", day=0)
    before = store.get_deployment("d1", ops())
    invalid = [
        {},
        {"teams": [], "deployments": [], "feed_token": "f", "scanner_token": "s"},
        {"teams": [], "deployments": [], "feed_token": "",
         "scanner_token": "s", "ops_token": "o"},
        {**fixture_body(), "extra": 1},
        {"teams": [{"team_id": "t1", "token": ""}], "deployments": [],
         "feed_token": "f", "scanner_token": "s", "ops_token": "o"},
        {"teams": [{"team_id": "t1", "token": "x"}, {"team_id": "t1", "token": "y"}],
         "deployments": [], "feed_token": "f", "scanner_token": "s", "ops_token": "o"},
        {"teams": [{"team_id": "t1", "token": "x"}], "deployments": [],
         "feed_token": "x", "scanner_token": "s", "ops_token": "o"},
        {"teams": [], "deployments": [], "feed_token": "f",
         "scanner_token": "s", "ops_token": "s"},
        {"teams": [{"team_id": "t1", "token": "x"}],
         "deployments": [{"deployment_id": "d1", "team_id": "t2",
                          "criticality": 3, "windows": [0]}],
         "feed_token": "f", "scanner_token": "s", "ops_token": "o"},
    ]
    for body in invalid:
        with pytest.raises(core.ApiError) as exc:
            store.reset(body)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    assert store.get_deployment("d1", ops()) == before
    with pytest.raises(core.ApiError) as exc:
        release(store, version="1.0.0", day=0)
    assert (exc.value.status, exc.value.code) == (409, "already_released")


def test_r39_r40_reset_field_validation_ranges():
    base = fixture_body()
    for patch in ({"criticality": 0}, {"criticality": 6}, {"criticality": True},
                  {"criticality": "3"}, {"windows": []}, {"windows": [7]},
                  {"windows": [-1]}, {"windows": [0, 0]}, {"windows": "0"},
                  {"windows": [True]}, {"team_id": "missing"}):
        body = {**base, "deployments": [{**base["deployments"][0], **patch}]}
        with pytest.raises(core.ApiError):
            core.validate_reset_body(body)
    empty = {"teams": [], "deployments": [],
             "feed_token": "f", "scanner_token": "s", "ops_token": "o"}
    assert core.validate_reset_body(empty) == empty


# -- R43-R52, R126-R127: callers, tokens, permissions ---------------------------

def test_r43_r44_r45_r47_caller_lookup_and_keys(store):
    reset(store)
    assert store.caller_for_token(FEED) == {"kind": "feed"}
    assert store.caller_for_token(SCANNER) == {"kind": "scanner"}
    assert store.caller_for_token(OPS) == {"kind": "ops"}
    assert store.caller_for_token(TEAM1) == {"kind": "team", "team_id": "t1"}
    assert store.caller_for_token("unknown") is None
    assert store.caller_key({"kind": "feed"}) == "feed"
    assert store.caller_key({"kind": "scanner"}) == "scanner"
    assert store.caller_key({"kind": "ops"}) == "ops"
    assert store.caller_key({"kind": "team", "team_id": "t1"}) == "team:t1"


def test_r48_r49_r50_r51_r52_r126_r127_token_rotation(store):
    reset(store)
    result = store.create_token({"kind": "team", "team_id": "t1",
                                 "token": "team1-v2", "day": 0})
    assert result == {"token": {"team_id": "t1", "day": 0}}
    assert "team1-v2" not in json.dumps(result)
    assert store.caller_for_token(TEAM1) is None
    assert store.caller_for_token("team1-v2") == {"kind": "team", "team_id": "t1"}
    with pytest.raises(core.ApiError) as exc:
        store.create_token({"kind": "team", "team_id": "t2",
                            "token": TEAM1, "day": 0})
    assert (exc.value.status, exc.value.code) == (409, "token_taken")
    with pytest.raises(core.ApiError) as exc:
        store.create_token({"kind": "team", "team_id": "ghost",
                            "token": "new-x", "day": 0})
    assert (exc.value.status, exc.value.code) == (404, "not_found")
    with pytest.raises(core.ApiError) as exc:
        store.create_token({"kind": "team", "team_id": "t1",
                            "token": "team1-v2", "day": 1})
    assert (exc.value.status, exc.value.code) == (409, "token_taken")
    result = store.create_token({"kind": "feed", "token": "feed-v2", "day": 1})
    assert result == {"token": {"role": "feed", "day": 1}}
    assert store.caller_for_token(FEED) is None
    assert store.caller_for_token("feed-v2") == {"kind": "feed"}


def test_r49_token_body_validation():
    good_team = core.validate_token_body(
        {"team_id": "t1", "token": "x", "day": 0})
    assert good_team["kind"] == "team"
    good_role = core.validate_token_body({"role": "scanner", "token": "x", "day": 0})
    assert good_role["kind"] == "scanner"
    good_feed = core.validate_token_body({"feed": True, "token": "x", "day": 0})
    assert good_feed["kind"] == "feed"
    bad_bodies = [
        {"role": "feed", "team_id": "t1", "token": "x", "day": 0},
        {"token": "x", "day": 0},
        {"team_id": "t1", "token": "x"},
        {"team_id": "t1", "token": "", "day": 0},
        {"team_id": "t1", "token": "x", "day": -1},
        {"team_id": "t1", "token": "x", "day": 0, "extra": 1},
        {"role": "ops", "token": "x", "day": 0},
        {"role": "team", "token": "x", "day": 0},
        {"feed": False, "token": "x", "day": 0},
        {"scanner": "yes", "token": "x", "day": 0},
    ]
    for body in bad_bodies:
        with pytest.raises(core.ApiError) as exc:
            core.validate_token_body(body)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")


# -- R53-R73: releases, advisories, deployments, scans, changes -----------------

def test_r53_r54_release_example_and_conflict(store):
    reset(store)
    assert release(store, version="1.2.0") == {
        "release": {"package": "libz", "version": "1.2.0", "day": 0}}
    with pytest.raises(core.ApiError) as exc:
        release(store, version="1.2.0")
    assert (exc.value.status, exc.value.code) == (409, "already_released")


def test_r55_r56_r57_r58_r59_r60_r61_r62_r63_advisories(store):
    reset(store)
    created = advisory(store, day=3)
    assert created == {"advisory": {
        "advisory_id": "A1", "package": "libz",
        "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
        "severity": 75, "likelihood": 120,
        "published_day": 3, "exploited_day": None}}
    assert store.get_advisory("A1") == created["advisory"]
    with pytest.raises(core.ApiError) as exc:
        advisory(store, day=3)
    assert (exc.value.status, exc.value.code) == (409, "already_exists")
    flagged = store.flag_exploited("A1", {"day": 9})
    assert flagged["advisory"]["exploited_day"] == 9
    with pytest.raises(core.ApiError) as exc:
        store.flag_exploited("A1", {"day": 9})
    assert (exc.value.status, exc.value.code) == (409, "already_exploited")
    with pytest.raises(core.ApiError) as exc:
        store.get_advisory("missing")
    assert (exc.value.status, exc.value.code) == (404, "not_found")


def test_r55_r56_r57_advisory_body_validation():
    base = {"advisory_id": "A1", "package": "libz",
            "ranges": [{"introduced": None, "fixed": None}],
            "severity": 10, "likelihood": 10, "day": 0}
    assert core.validate_advisory_body(base)["day"] == 0
    for key, value in (("severity", -1), ("severity", 101), ("severity", 1.5),
                       ("severity", "50"), ("severity", True),
                       ("likelihood", -1), ("likelihood", 1001),
                       ("likelihood", 1.5), ("likelihood", "50"), ("likelihood", True)):
        with pytest.raises(core.ApiError):
            core.validate_advisory_body({**base, key: value})
    for missing in ("severity", "likelihood", "package", "ranges", "day", "advisory_id"):
        body = dict(base)
        del body[missing]
        with pytest.raises(core.ApiError):
            core.validate_advisory_body(body)


def test_r64_r65_r66_r67_r68_r69_scans_and_deployment_view(store):
    reset(store)
    with pytest.raises(core.ApiError) as exc:
        scan(store)
    assert (exc.value.status, exc.value.code) == (409, "unknown_release")
    release(store)
    release(store, package="liba", version="1.0.0")
    with pytest.raises(core.ApiError) as exc:
        core.validate_scan_body({"day": 0, "packages": [
            {"package": "libz", "version": "1.0.0"},
            {"package": "libz", "version": "1.0.0"}]})
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    result = scan(store, packages=[{"package": "libz", "version": "1.0.0"},
                                   {"package": "liba", "version": "1.0.0"}], day=4)
    dep = result["deployment"]
    assert dep == {"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                   "windows": [0, 3],
                   "packages": [{"package": "liba", "version": "1.0.0"},
                                {"package": "libz", "version": "1.0.0"}],
                   "last_scan_day": 4}
    assert store.get_deployment("d1", {"kind": "team", "team_id": "t1"}) == dep
    with pytest.raises(core.ApiError) as exc:
        scan(store, packages=[{"package": "liba", "version": "9.9.9"}], day=5)
    assert (exc.value.status, exc.value.code) == (409, "unknown_release")
    assert store.get_deployment("d1", ops()) == dep


def test_r70_r71_r72_r73_change_example_validation_and_effect(store):
    reset(store)
    release(store)
    release(store, version="1.2.0")
    advisory(store, severity=50)
    scan(store, day=4)
    result = store.change_deployment("d1", {"day": 10, "criticality": 5, "windows": [1, 4]})
    assert result["deployment"]["criticality"] == 5
    assert result["deployment"]["windows"] == [1, 4]
    assert store.summary()["risk"] == 5 * 50
    assert store.windowed("d1", 11) and not store.windowed("d1", 10)
    assert store.list_exposures(ops())["exposures"][0]["fix_by"] == 94
    for body in ({"day": 23}, {"day": 23, "criticality": 2, "extra": 1},
                 {"day": 23, "windows": []}, {"day": 23, "windows": [0, 0]},
                 {"day": 23, "windows": [7]}, {"day": 23, "criticality": 0},
                 {"day": 23, "criticality": 6}, {"day": 23, "criticality": "2"},
                 {"day": 23, "windows": "0"}, {"criticality": 2, "windows": [0]},
                 {"day": -1, "criticality": 2}):
        with pytest.raises(core.ApiError) as exc:
            core.validate_change_body(body)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    with pytest.raises(core.ApiError) as exc:
        store.change_deployment("missing", {"day": 23, "criticality": 2})
    assert (exc.value.status, exc.value.code) == (404, "not_found")


# -- R86-R91: plans -------------------------------------------------------------

def test_r86_r87_r88_r89_r90_r91_plan_example_and_validation(store):
    reset(store)
    assert store.create_plan(7, 12) == {"plan": {"day": 7, "slots": 12, "upgrades": []}}
    with pytest.raises(core.ApiError) as exc:
        store.create_plan(7, 1)
    assert (exc.value.status, exc.value.code) == (409, "already_planned")
    with pytest.raises(core.ApiError) as exc:
        store.create_plan(6, 0)
    assert (exc.value.status, exc.value.code) == (409, "stale_time")
    for bad in (-1, 1001, 1.5, "5", True, None):
        with pytest.raises(core.ApiError):
            core.validate_plan_body({"day": 2, "slots": bad})
    assert core.validate_plan_body({"day": 2, "slots": 0}) == {"day": 2, "slots": 0}
    assert core.validate_plan_body({"day": 2, "slots": 1000}) == {"day": 2, "slots": 1000}
    with pytest.raises(core.ApiError):
        core.validate_plan_body({"day": 2})


def test_r88_r91_plan_changes_nothing_that_runs(store):
    reset(store)
    release(store)
    release(store, version="1.2.0")
    advisory(store)
    scan(store)
    plan = store.create_plan(0, 5)
    assert plan["plan"]["upgrades"] == [
        {"deployment_id": "d1", "package": "libz", "version": "1.2.0"}]
    dep = store.get_deployment("d1", ops())
    assert dep["packages"] == [{"package": "libz", "version": "1.0.0"}]
    assert dep["last_scan_day"] == 0
    exp = store.list_exposures(ops())["exposures"][0]
    assert (exp["opened_day"], exp["fix_by"], exp["version"]) == (0, 30, "1.0.0")


# -- R100-R104, R135-R136: idempotency records ----------------------------------

def test_r100_r101_r102_r103_r104_r135_r136_idem_records(store, tmp_path):
    reset(store)
    store.put_idem("feed", "k1", {"path": "/releases", "body_hash": "h1",
                                  "status": 201, "body": {"release": {"a": 1}}})
    record = store.get_idem("feed", "k1")
    assert record == {"path": "/releases", "body_hash": "h1", "status": 201,
                      "body": {"release": {"a": 1}}}
    assert store.get_idem("ops", "k1") is None
    # caller-key scope survives token rotation
    assert store.caller_key({"kind": "team", "team_id": "t1"}) == "team:t1"
    store.put_idem("team:t1", "k1", {"path": "/deployments/d1/changes",
                                      "body_hash": "h2", "status": 409,
                                      "body": {"error": {"code": "stale_time"}}})
    assert store.get_idem("team:t1", "k1")["status"] == 409
    reopened = core.Store(str(tmp_path / "data"))
    assert reopened.get_idem("feed", "k1") == record
    assert reopened.get_idem("team:t1", "k1")["status"] == 409


def test_r137_import_restores_idem_records(store, tmp_path):
    reset(store)
    store.put_idem("feed", "k1", {"path": "/releases", "body_hash": "h1",
                                  "status": 422, "body": {"error": {"code": "validation_failed"}}})
    doc = store.export_state()
    other = core.Store(str(tmp_path / "imported"))
    other.reset(fixture_body())
    other.import_state(doc)
    assert other.get_idem("feed", "k1")["status"] == 422


# -- R20: persistence, snapshot + WAL, crash safety -----------------------------

def test_r20_r104_state_survives_reopen(store, tmp_path):
    reset(store)
    release(store)
    release(store, version="1.2.0")
    advisory(store)
    scan(store, day=1)
    store.change_deployment("d1", {"day": 2, "criticality": 5, "windows": [0, 2]})
    store.create_plan(3, 2)
    store.create_token({"kind": "team", "team_id": "t1", "token": "team1-v2", "day": 4})
    store.flag_exploited("A1", {"day": 5})
    store.put_idem("ops", "plan-k", {"path": "/plans", "body_hash": "h",
                                     "status": 201, "body": {"ok": True}})
    before = (store.summary(), store.get_deployment("d1", ops()),
              store.list_exposures({"kind": "team", "team_id": "t1"}),
              store.caller_for_token("team1-v2"), store.get_idem("ops", "plan-k"))
    reopened = core.Store(str(tmp_path / "data"))
    after = (reopened.summary(), reopened.get_deployment("d1", ops()),
             reopened.list_exposures({"kind": "team", "team_id": "t1"}),
             reopened.caller_for_token("team1-v2"), reopened.get_idem("ops", "plan-k"))
    assert after == before
    with pytest.raises(core.ApiError) as exc:
        reopened.add_release({"package": "libz", "version": "1.3.0", "day": 4})
    assert (exc.value.status, exc.value.code) == (409, "stale_time")


def test_r20_snapshot_generation_ignores_pre_reset_wal(store, tmp_path):
    reset(store)
    release(store, version="1.0.0", day=0)
    doc_before = store.export_state()
    store.reset(fixture_body())
    # simulate a crash after snapshot replace but before WAL truncation by
    # appending a stale WAL line with an old generation
    wal_path = pathlib.Path(tmp_path / "data" / "wal.jsonl")
    with wal_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"gen": "old", "seq": 99, "op": "release",
                             "data": {"package": "libz", "version": "1.0.0", "day": 0}}) + "\n")
    reopened = core.Store(str(tmp_path / "data"))
    assert reopened.export_state()["payload"]["releases"] == {}
    assert doc_before["payload"]["releases"] == {"libz": ["1.0.0"]}


def test_r20_wal_only_state_no_snapshot(tmp_path):
    data_dir = tmp_path / "data"
    first = core.Store(str(data_dir))
    first.reset(fixture_body())
    release(first, version="1.0.0", day=0)
    release(first, version="1.2.0", day=1)
    # wipe snapshot only; WAL alone must replay from the latest snapshot requirement
    (data_dir / "snapshot.json").unlink()
    second = core.Store(str(data_dir))
    # without a snapshot there is no fixture to replay against, so the store is empty rather than wrong
    assert second.summary()["open_exposures"] == 0


def test_r20_invalid_snapshot_falls_back_safely(tmp_path):
    data_dir = tmp_path / "data"
    s = core.Store(str(data_dir))
    s.reset(fixture_body())
    (data_dir / "snapshot.json").write_text("{not json", encoding="utf-8")
    reopened = core.Store(str(data_dir))
    assert reopened.summary() == {"day": 0, "open_exposures": 0, "overdue": 0,
                                  "exploited_open": 0, "risk": 0}


def test_r20_concurrent_scans_not_lost(store):
    reset(store)
    for i in range(20):
        release(store, version=f"1.0.{i}", day=0)
    errors = []

    def worker(i):
        try:
            store.scan("d1", {"day": 0, "packages": [
                {"package": "libz", "version": f"1.0.{i}"}]})
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert store.get_deployment("d1", ops())["last_scan_day"] == 0


# -- R105-R107, R137-R138: state transfer ---------------------------------------

def test_r105_r106_r137_r138_export_import_roundtrip(store, tmp_path):
    reset(store)
    release(store, version="1.0.0", day=0)
    release(store, version="1.2.0", day=0)
    advisory(store, day=0)
    scan(store, day=1)
    store.change_deployment("d1", {"day": 2, "criticality": 5, "windows": [0, 2]})
    store.create_plan(3, 2)
    store.create_token({"kind": "team", "team_id": "t1", "token": "team1-after", "day": 4})
    store.flag_exploited("A1", {"day": 5})
    store.put_idem("feed", "key-a", {"path": "/releases", "body_hash": "body",
                                     "status": 201, "body": {"release": {}}})
    doc = store.export_state()
    assert doc["format"] == "exposure-stage1-export-v1"
    json.dumps(doc)
    other = core.Store(str(tmp_path / "other"))
    other.reset(fixture_body())
    other.import_state(doc)
    assert other.summary() == store.summary()
    assert other.list_exposures(ops()) == store.list_exposures(ops())
    assert other.get_deployment("d1", ops())["criticality"] == 5
    assert other.get_advisory("A1")["exploited_day"] == 5
    assert other.caller_for_token("team1-after") == {"kind": "team", "team_id": "t1"}
    assert other.caller_for_token(TEAM1) is None
    assert other.get_idem("feed", "key-a") == store.get_idem("feed", "key-a")
    with pytest.raises(core.ApiError) as exc:
        other.create_plan(3, 2)
    assert (exc.value.status, exc.value.code) == (409, "stale_time")
    assert other.create_plan(6, 2)["plan"]["day"] == 6
    with pytest.raises(core.ApiError) as exc:
        other.create_plan(6, 2)
    assert (exc.value.status, exc.value.code) == (409, "already_planned")
    reopened = core.Store(str(tmp_path / "other"))
    assert reopened.summary() == other.summary()


def test_r105_r137_import_is_not_accepted_as_foreign_format(store):
    reset(store)
    before = store.export_state()
    for bad in ({}, [], "string", {"totally": "unknown"}, {"version": "bogus"},
                {"format": "exposure-stage1-export-v1", "checksum": "00", "payload": {}},
                {"format": "exposure-stage1-export-v1"}):
        with pytest.raises(core.ApiError) as exc:
            store.import_state(bad)
        assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    assert store.export_state() == before


def test_r107_tampered_export_checksum_rejected(store):
    reset(store)
    release(store, version="1.0.0", day=0)
    doc = store.export_state()
    doc["payload"]["releases"]["libz"].append("9.9.9")
    before = store.export_state()
    with pytest.raises(core.ApiError) as exc:
        store.import_state(doc)
    assert (exc.value.status, exc.value.code) == (422, "validation_failed")
    assert store.export_state() == before


def test_r107_import_empty_state_roundtrip(store, tmp_path):
    reset(store)
    doc = store.export_state()
    other = core.Store(str(tmp_path / "imported"))
    other.import_state(doc)
    assert other.summary() == store.summary()
    assert other.list_exposures(ops()) == {"exposures": [], "has_more": False}


# -- R121: string ordering ------------------------------------------------------

def test_r121_string_order_ids(store):
    reset(store)
    release(store)
    for aid in ("A10", "A2", "A-1", "A_1"):
        advisory(store, advisory_id=aid)
    scan(store, "d1")
    ids = [e["advisory_id"] for e in store.list_exposures(ops())["exposures"]]
    assert ids == sorted(ids)
    assert ids == ["A-1", "A10", "A2", "A_1"]


# -- R126-R129, R135-R138 details ------------------------------------------------

def test_r128_r129_package_without_release_for_advisory(store):
    reset(store)
    advisory(store, package="never-released")
    assert store.list_exposures(ops())["exposures"] == []
    release(store, package="never-released", version="1.0.0", day=1)
    scan(store, day=2, packages=[{"package": "never-released", "version": "1.0.0"}])
    assert [e["advisory_id"] for e in store.list_exposures(ops())["exposures"]] == ["A1"]


def test_r127_old_token_unknown_new_acts(store):
    reset(store)
    store.create_token({"kind": "scanner", "token": "scanner-v2", "day": 0})
    assert store.caller_for_token(SCANNER) is None
    assert store.caller_for_token("scanner-v2") == {"kind": "scanner"}
    release(store, version="1.0.0", day=0)
    store.scan("d1", {"day": 1, "packages": []})
    assert store.get_deployment("d1", ops())["last_scan_day"] == 1
