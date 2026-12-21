"""Domain store for the stage-4 Exposure service.

Extends the stage-3 store with advisory amendments and withdrawals, exploit
``since``, late scans, accepted risk and reading what was known (``known``).

Live state is the replay of a baseline (empty fixture or an imported stage-3
state) and the journal of accepted requests; ``known`` replays a prefix of the
journal in a scratch store. Only the Python 3.12 standard library is used.
"""
from __future__ import annotations

import bisect
import copy
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
from typing import Any

try:  # imported as a package or as top-level modules
    from . import graph, versions
except ImportError:  # pragma: no cover - container runs modules as top level
    import graph
    import versions

ApiError = versions.ApiError
FORMAT = "exposure-stage4-export-v1"
STAGE3_FORMAT = "exposure-stage3-export-v1"
LATE_SCAN_DAYS = 14
STAGE2_FORMAT = "exposure-stage2-export-v1"
STAGE1_FORMAT = "exposure-stage1-export-v1"
ECOSYSTEMS = versions.ECOSYSTEMS

_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_TOKEN_ROLES = ("feed", "scanner")


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def _fail(message: str = "validation_failed") -> ApiError:
    return ApiError(422, "validation_failed", message)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_id(value: Any) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise _fail("invalid id")
    return value


def validate_package(value: Any) -> str:
    if not isinstance(value, str) or not _PACKAGE_RE.fullmatch(value):
        raise _fail("invalid package name")
    return value


def validate_ecosystem(value: Any) -> str:
    return versions.validate_ecosystem(value)


def _optional_ecosystem(body: dict) -> str:
    if "ecosystem" in body:
        return validate_ecosystem(body["ecosystem"])
    return "plain"


def validate_version(ecosystem: str, value: Any) -> str:
    versions.parse_version(ecosystem, value)
    return value


def version_tuple(value: str) -> tuple[int, int, int]:
    return versions.parse_version("plain", value)


def validate_day(value: Any) -> int:
    if not _is_int(value) or value < 0:
        raise _fail("invalid day")
    return value


def validate_criticality(value: Any) -> int:
    if not _is_int(value) or value < 1 or value > 5:
        raise _fail("invalid criticality")
    return value


def validate_windows(value: Any) -> list[int]:
    if not isinstance(value, list) or not value or len(value) > 7:
        raise _fail("invalid windows")
    seen: set[int] = set()
    out: list[int] = []
    for item in value:
        if not _is_int(item) or item < 0 or item > 6 or item in seen:
            raise _fail("invalid windows")
        seen.add(item)
        out.append(item)
    return out


def validate_ranges(ecosystem: str, value: Any) -> list[dict]:
    validate_ecosystem(ecosystem)
    if not isinstance(value, list) or len(value) < 1 or len(value) > 10:
        raise _fail("invalid ranges")
    return [versions.validate_range(ecosystem, item) for item in value]


def _need_object(body: Any) -> dict:
    if not isinstance(body, dict):
        raise _fail("body must be a JSON object")
    return body


def _need_fields(body: Any, required: set[str], optional: set[str] = frozenset()) -> dict:
    body = _need_object(body)
    keys = set(body)
    if not required <= keys or not keys <= (required | optional):
        raise _fail("unexpected or missing field")
    return body


def validate_reset_body(body: Any) -> dict:
    body = _need_fields(body, {"teams", "deployments", "feed_token", "scanner_token", "ops_token"})
    teams_in, deployments_in = body["teams"], body["deployments"]
    if not isinstance(teams_in, list) or not isinstance(deployments_in, list):
        raise _fail("teams and deployments must be lists")
    tokens: set[str] = set()
    for name in ("feed_token", "scanner_token", "ops_token"):
        tok = body[name]
        if not isinstance(tok, str) or not tok or tok in tokens:
            raise _fail("invalid or duplicate token")
        tokens.add(tok)
    teams: list[dict] = []
    team_ids: set[str] = set()
    for one in teams_in:
        one = _need_fields(one, {"team_id", "token"})
        team_id = validate_id(one["team_id"])
        if team_id in team_ids:
            raise _fail("duplicate team_id")
        token = one["token"]
        if not isinstance(token, str) or not token or token in tokens:
            raise _fail("invalid or duplicate token")
        tokens.add(token)
        team_ids.add(team_id)
        teams.append({"team_id": team_id, "token": token})
    deployments: list[dict] = []
    deployment_ids: set[str] = set()
    for one in deployments_in:
        one = _need_fields(one, {"deployment_id", "team_id", "criticality", "windows"})
        deployment_id = validate_id(one["deployment_id"])
        if deployment_id in deployment_ids:
            raise _fail("duplicate deployment_id")
        team_id = validate_id(one["team_id"])
        if team_id not in team_ids:
            raise _fail("unknown team_id")
        criticality = validate_criticality(one["criticality"])
        windows = validate_windows(one["windows"])
        deployment_ids.add(deployment_id)
        deployments.append({"deployment_id": deployment_id, "team_id": team_id,
                            "criticality": criticality, "windows": windows})
    return {"teams": teams, "deployments": deployments,
            "feed_token": body["feed_token"], "scanner_token": body["scanner_token"],
            "ops_token": body["ops_token"]}


def validate_requires(ecosystem: str, package: str, value: Any) -> list[dict]:
    if not isinstance(value, list) or len(value) > 10:
        raise _fail("invalid requires")
    seen: set[str] = set()
    out: list[dict] = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"package", "range"}:
            raise _fail("invalid requirement")
        name = validate_package(item["package"])
        if name == package or name in seen:
            raise _fail("invalid requirement package")
        seen.add(name)
        out.append({"package": name,
                    "range": versions.validate_range(ecosystem, item["range"])})
    return out


def validate_release_body(body: Any) -> dict:
    body = _need_fields(body, {"package", "version", "day"}, {"ecosystem", "requires"})
    ecosystem = _optional_ecosystem(body)
    package = validate_package(body["package"])
    return {"ecosystem": ecosystem,
            "package": package,
            "version": validate_version(ecosystem, body["version"]),
            "day": validate_day(body["day"]),
            "requires": validate_requires(ecosystem, package, body.get("requires", []))}


def validate_advisory_body(body: Any) -> dict:
    body = _need_fields(body, {"advisory_id", "package", "ranges", "severity", "likelihood", "day"},
                        {"ecosystem"})
    ecosystem = _optional_ecosystem(body)
    severity = body["severity"]
    likelihood = body["likelihood"]
    if not _is_int(severity) or severity < 0 or severity > 100:
        raise _fail("invalid severity")
    if not _is_int(likelihood) or likelihood < 0 or likelihood > 1000:
        raise _fail("invalid likelihood")
    return {"advisory_id": validate_id(body["advisory_id"]),
            "ecosystem": ecosystem,
            "package": validate_package(body["package"]),
            "ranges": validate_ranges(ecosystem, body["ranges"]),
            "severity": severity, "likelihood": likelihood,
            "day": validate_day(body["day"])}


def validate_exploited_body(body: Any) -> dict:
    body = _need_fields(body, {"day"}, {"since"})
    day = validate_day(body["day"])
    out: dict[str, Any] = {"day": day}
    if "since" in body:
        since = body["since"]
        if not _is_int(since) or since < 0 or since > day:
            raise _fail("invalid since")
        out["since"] = since
    return out


def validate_amendment_body(body: Any) -> dict:
    body = _need_fields(body, {"day"}, {"ranges", "severity"})
    if "ranges" not in body and "severity" not in body:
        raise _fail("at least one of ranges and severity is required")
    out: dict[str, Any] = {"day": validate_day(body["day"])}
    if "ranges" in body:
        raw = body["ranges"]
        if not isinstance(raw, list) or len(raw) < 1 or len(raw) > 10:
            raise _fail("invalid ranges")
        rows = []
        for item in raw:
            for ecosystem in ECOSYSTEMS:
                try:
                    rows.append(versions.validate_range(ecosystem, item))
                    break
                except ApiError:
                    continue
            else:
                raise _fail("invalid range")
        out["ranges"] = rows
    if "severity" in body:
        severity = body["severity"]
        if not _is_int(severity) or severity < 0 or severity > 100:
            raise _fail("invalid severity")
        out["severity"] = severity
    return out


def validate_withdrawal_body(body: Any) -> dict:
    body = _need_fields(body, {"day"})
    return {"day": validate_day(body["day"])}


def validate_acceptance_body(body: Any) -> dict:
    body = _need_fields(body, {"deployment_id", "advisory_id", "until", "day"})
    day = validate_day(body["day"])
    until = validate_day(body["until"])
    if until < day:
        raise _fail("until must be at least day")
    return {"deployment_id": validate_id(body["deployment_id"]),
            "advisory_id": validate_id(body["advisory_id"]),
            "until": until, "day": day}


def validate_scan_body(body: Any) -> dict:
    body = _need_fields(body, {"day", "packages"})
    day = validate_day(body["day"])
    raw = body["packages"]
    if not isinstance(raw, list):
        raise _fail("packages must be a list")
    packages: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for item in raw:
        item = _need_fields(item, {"package", "version"}, {"ecosystem"})
        ecosystem = _optional_ecosystem(item)
        package = validate_package(item["package"])
        version = validate_version(ecosystem, item["version"])
        key = (ecosystem, package)
        if key in seen:
            raise _fail("duplicate package")
        seen.add(key)
        packages.append({"ecosystem": ecosystem, "package": package, "version": version})
    packages.sort(key=lambda row: (row["ecosystem"], row["package"]))
    return {"day": day, "packages": packages}


def validate_change_body(body: Any) -> dict:
    body = _need_fields(body, {"day"}, {"criticality", "windows"})
    if "criticality" not in body and "windows" not in body:
        raise _fail("at least one of criticality and windows is required")
    out: dict[str, Any] = {"day": validate_day(body["day"])}
    if "criticality" in body:
        out["criticality"] = validate_criticality(body["criticality"])
    if "windows" in body:
        out["windows"] = validate_windows(body["windows"])
    return out


def validate_token_body(body: Any) -> dict:
    body = _need_fields(body, {"token", "day"}, {"role", "feed", "scanner", "team_id"})
    token = body["token"]
    if not isinstance(token, str) or not token:
        raise _fail("invalid token")
    day = validate_day(body["day"])
    targets: list[tuple[str, Any]] = []
    if "role" in body:
        targets.append(("role", body["role"]))
    if "feed" in body:
        targets.append(("feed", body["feed"]))
    if "scanner" in body:
        targets.append(("scanner", body["scanner"]))
    if "team_id" in body:
        targets.append(("team_id", body["team_id"]))
    if len(targets) != 1:
        raise _fail("exactly one token target is required")
    key, value = targets[0]
    if key == "role":
        if value not in _TOKEN_ROLES:
            raise _fail("invalid role")
        return {"kind": value, "token": token, "day": day}
    if key in ("feed", "scanner"):
        if value is not True:
            raise _fail("invalid target flag")
        return {"kind": key, "token": token, "day": day}
    return {"kind": "team", "team_id": validate_id(value), "token": token, "day": day}


def validate_plan_body(body: Any) -> dict:
    body = _need_fields(body, {"day", "slots"})
    slots = body["slots"]
    if not _is_int(slots) or slots < 0 or slots > 1000:
        raise _fail("invalid slots")
    return {"day": validate_day(body["day"]), "slots": slots}


def validate_yank_body(body: Any) -> dict:
    body = _need_fields(body, {"package", "version", "day"}, {"ecosystem"})
    ecosystem = _optional_ecosystem(body)
    return {"ecosystem": ecosystem,
            "package": validate_package(body["package"]),
            "version": validate_version(ecosystem, body["version"]),
            "day": validate_day(body["day"])}


def validate_freeze_body(body: Any) -> dict:
    body = _need_fields(body, {"deployment_id", "from", "until", "day"})
    deployment_id = validate_id(body["deployment_id"])
    day = validate_day(body["day"])
    start = validate_day(body["from"])
    until = validate_day(body["until"])
    if start < day:
        raise _fail("from must be at least day")
    if until < start:
        raise _fail("until must be at least from")
    return {"deployment_id": deployment_id, "from": start, "until": until, "day": day}


# ---------------------------------------------------------------------------
# Version / range helpers and fix-by bands
# ---------------------------------------------------------------------------

def _fix_by_offset(severity: int) -> int:
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    if severity >= 40:
        return 90
    return 180


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _canonical_hash(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _version_key(ecosystem: str, value: str) -> tuple:
    return versions.parse_version(ecosystem, value)


def _same_version(ecosystem: str, left: str, right: str) -> bool:
    return _version_key(ecosystem, left) == _version_key(ecosystem, right)


def _covered(ecosystem: str, version: str, ranges: list[dict]) -> bool:
    return versions.covered(ecosystem, version, ranges)


def _plan_slot_cost(upgrades: list[dict]) -> int:
    slots = 0
    shared: set[tuple[str, str, tuple]] = set()
    for upgrade in upgrades:
        ecosystem = upgrade["ecosystem"]
        if ecosystem == "plain":
            slots += 1
            continue
        key = (ecosystem, upgrade["package"],
               _version_key(ecosystem, upgrade["version"]))
        if key not in shared:
            shared.add(key)
            slots += 1
    return slots



def _parse_idem(raw_idem: Any) -> dict:
    if not isinstance(raw_idem, list):
        raise _fail("invalid idempotency records")
    idem: dict[tuple[str, str], dict] = {}
    for item in raw_idem:
        if not isinstance(item, dict) or set(item) != {"caller_key", "key", "record"}:
            raise _fail("invalid idempotency record")
        caller_key = item["caller_key"]
        key = item["key"]
        record = item["record"]
        if not isinstance(caller_key, str) or not caller_key:
            raise _fail("invalid idempotency caller")
        if not isinstance(key, str) or not key:
            raise _fail("invalid idempotency key")
        if not isinstance(record, dict):
            raise _fail("invalid idempotency record")
        if set(record) != {"path", "body_hash", "status", "body"}:
            raise _fail("invalid idempotency record")
        if not isinstance(record["path"], str) or not isinstance(record["body_hash"], str):
            raise _fail("invalid idempotency record")
        status = record["status"]
        if not _is_int(status) or status < 100 or status > 599:
            raise _fail("invalid idempotency status")
        if record["body"] is not None and not isinstance(record["body"], (dict, list)):
            raise _fail("invalid idempotency body")
        if (caller_key, key) in idem:
            raise _fail("duplicate idempotency record")
        idem[(caller_key, key)] = {
            "path": record["path"], "body_hash": record["body_hash"],
            "status": status,
            "body": json.loads(json.dumps(record["body"])),
        }
    return idem


def _entry_day(entry: dict) -> int:
    data = entry["data"]
    return data["published_day"] if entry["op"] == "advisory" else data["day"]


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

class Store:
    """Thread-safe in-memory state with snapshot + write-ahead-log persistence."""

    _STATE = ("fixture", "teams", "deployments_data", "tokens", "used_tokens", "releases",
              "yanks", "freezes", "advisories_by_package", "plans", "idem", "highest_day",
              "release_requires", "dep_changes", "dep_scans", "dep_episodes", "dep_open",
              "adv_events", "acceptances", "import_floor", "known_floor")
    _JOURNAL_OPS = frozenset({"release", "advisory", "exploited", "scan", "change", "token",
                              "plan", "yank", "freeze", "amend", "withdraw", "accept"})

    def __init__(self, data_dir: str | None = None):
        if data_dir is None:
            data_dir = os.environ.get("DATA_DIR") or "/app/data"
        self.data_dir = os.fspath(data_dir)
        self._lock = threading.RLock()
        self._wal_seq = 0
        self._wal_fh = None
        try:
            os.makedirs(self.data_dir, exist_ok=True)
        except OSError:
            pass
        self._snapshot_path = os.path.join(self.data_dir, "snapshot.json")
        self._wal_path = os.path.join(self.data_dir, "wal.jsonl")
        self._reset_state()
        loaded = self._load()
        if not loaded:
            try:
                self._write_snapshot()
            except OSError:
                pass

    # -- state initialisation / load --------------------------------------
    def _reset_state(self) -> None:
        self.fixture: dict | None = None
        self.teams: dict[str, dict] = {}
        self.deployments_data: dict[str, dict] = {}
        self.tokens: dict[str, dict] = {}
        self.used_tokens: set[str] = set()
        self.releases: dict[tuple[str, str], dict[tuple, str]] = {}
        self.yanks: dict[tuple[str, str], dict[tuple, dict]] = {}
        self.freezes: list[dict] = []
        self._advisories: dict[str, dict] = {}
        self.advisories_by_package: dict[tuple[str, str], set[str]] = {}
        self.plans: dict[int, dict] = {}
        self.idem: dict[tuple[str, str], dict] = {}
        self.highest_day = 0
        self.release_requires: dict[tuple[str, str], dict[tuple, list]] = {}
        self.dep_changes: dict[str, list] = {}
        self.dep_scans: dict[str, list] = {}
        self.dep_episodes: dict[str, list] = {}
        self.dep_open: dict[str, dict[str, dict]] = {}
        self.adv_events: dict[str, list] = {}
        self.acceptances: dict[tuple[str, str], list[tuple[int, int]]] = {}
        self.import_floor = 0
        self.known_floor = 0
        self._journal: list[dict] = []
        self._base: dict | None = None
        self._base_payload: dict | None = None
        self._scratch_cache: list = []
        self._generation = secrets.token_hex(16)

    def _swap_state(self, state: dict) -> None:
        for name in self._STATE:
            setattr(self, name, state[name])
        self._advisories = state["advisories"]

    def _shell(self) -> "Store":
        shell = Store.__new__(Store)
        shell._lock = threading.RLock()
        shell.data_dir = None
        shell._wal_seq = 0
        shell._wal_fh = None
        shell._reset_state()
        return shell

    def _build(self, base: dict, journal: list) -> "Store":
        shell = self._shell()
        shell._swap_state(copy.deepcopy(base))
        shell._base = base
        for entry in journal:
            shell._apply_entry(entry)
        return shell

    def _adopt(self, shell: "Store") -> None:
        for name in self._STATE + ("_advisories", "_base", "_base_payload", "_journal"):
            setattr(self, name, getattr(shell, name))
        self._scratch_cache = []

    def _load(self) -> bool:
        with self._lock:
            snapshot = None
            try:
                with open(self._snapshot_path, "r", encoding="utf-8") as fh:
                    snapshot = json.load(fh)
            except FileNotFoundError:
                snapshot = None
            except (OSError, ValueError, UnicodeDecodeError):
                snapshot = None
            loaded = False
            generation = None
            if isinstance(snapshot, dict) and snapshot.get("format") in (FORMAT, STAGE3_FORMAT):
                try:
                    self._adopt(self._load_doc(snapshot))
                    loaded = True
                    if isinstance(snapshot.get("generation"), str):
                        generation = snapshot["generation"]
                        self._generation = generation
                except Exception:
                    self._reset_state()
            try:
                with open(self._wal_path, "r", encoding="utf-8") as fh:
                    lines = fh.readlines()
            except FileNotFoundError:
                lines = []
            except (OSError, UnicodeDecodeError):
                lines = []
            max_seq = 0
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                entry_gen = entry.get("gen")
                if loaded and generation is not None and entry_gen != generation:
                    continue
                seq = entry.get("seq", 0)
                if _is_int(seq) and seq > max_seq:
                    max_seq = seq
                try:
                    self._apply_entry(entry)
                except Exception:
                    continue
            self._wal_seq = max_seq
            return loaded

    # -- persistence --------------------------------------------------------
    def _dir_fsync(self) -> None:
        try:
            fd = os.open(self.data_dir, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(fd)
        except OSError:
            pass
        finally:
            os.close(fd)

    def _write_snapshot(self) -> None:
        os.makedirs(self.data_dir, exist_ok=True)
        doc = self._export_document()
        doc["generation"] = self._generation
        tmp = self._snapshot_path + ".tmp"
        data = json.dumps(doc, separators=(",", ":"), sort_keys=True, ensure_ascii=True).encode("utf-8")
        with open(tmp, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self._snapshot_path)
        self._dir_fsync()

    def _truncate_wal(self) -> None:
        if self._wal_fh is not None:
            try:
                self._wal_fh.close()
            except OSError:
                pass
            self._wal_fh = None
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self._wal_path, "w", encoding="utf-8") as fh:
            fh.flush()
            os.fsync(fh.fileno())
        self._dir_fsync()
        self._wal_seq = 0

    def _append_wal(self, op: str, payload: dict) -> None:
        self._wal_seq += 1
        entry = {"gen": self._generation, "seq": self._wal_seq, "op": op, **payload}
        line = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
        if self._wal_fh is None:
            self._wal_fh = open(self._wal_path, "a", encoding="utf-8")
        self._wal_fh.write(line)
        self._wal_fh.flush()
        os.fsync(self._wal_fh.fileno())

    def _apply_entry(self, entry: dict) -> None:
        op = entry.get("op")
        payload = entry.get("data")
        if not isinstance(op, str) or not isinstance(payload, dict):
            return
        mutate = self._MUTATIONS.get(op)
        if mutate is None:
            return
        if op == "idem":
            mutate(self, payload)
            return
        self._journal.append({"op": op, "data": payload})
        try:
            mutate(self, payload)
        except Exception:
            self._journal.pop()
            raise

    # -- serialization / state transfer ------------------------------------
    def _idem_payload(self) -> list:
        return [{"caller_key": ck, "key": key, "record": record}
                for (ck, key), record in sorted(self.idem.items())]

    def _baseline_payload(self) -> dict:
        """Stage-3 shaped payload of this store; only used on a store that has no journal."""
        holdings = []
        for deployment_id in sorted(self.deployments_data):
            row = self.deployments_data[deployment_id]
            packages = [{"ecosystem": e, "package": p, "version": v}
                        for (e, p), v in sorted(row["packages"].items())]
            holdings.append({
                "deployment_id": row["deployment_id"],
                "team_id": row["team_id"],
                "criticality": row["criticality"],
                "windows": list(row["windows"]),
                "packages": packages,
                "last_scan_day": row["last_scan_day"],
            })
        tokens = [{"token": tok, "caller": dict(caller)}
                  for tok, caller in sorted(self.tokens.items())]
        releases = []
        for ecosystem, package in sorted(self.releases):
            for version in versions.sort_versions(ecosystem, list(self.releases[(ecosystem, package)].values())):
                releases.append({"ecosystem": ecosystem, "package": package, "version": version,
                                 "requires": self.requires_of(ecosystem, package, version)})
        advisories = []
        for advisory_id in sorted(self._advisories):
            row = self._advisories[advisory_id]
            advisories.append({
                "advisory_id": row["advisory_id"],
                "ecosystem": row["ecosystem"],
                "package": row["package"],
                "ranges": [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in row["ranges"]],
                "severity": row["severity"],
                "likelihood": row["likelihood"],
                "published_day": row["published_day"],
                "exploited_day": row["exploited_day"],
            })
        exposures = []
        for deployment_id in sorted(self.dep_open):
            for advisory_id in sorted(self.dep_open[deployment_id]):
                ep = self.dep_open[deployment_id][advisory_id]
                exposures.append({
                    "deployment_id": deployment_id, "advisory_id": advisory_id,
                    "ecosystem": ep["ecosystem"], "package": ep["package"],
                    "version": ep["versions"][-1][1], "opened_day": ep["opened_day"],
                    "fix_by": ep["opened_day"] + _fix_by_offset(self._advisories[advisory_id]["severity"])})
        plans = []
        for day in sorted(self.plans):
            row = self.plans[day]
            plans.append({"day": row["day"], "slots": row["slots"],
                          "upgrades": [dict(u) for u in row["upgrades"]]})
        yanks = []
        for ecosystem, package in sorted(self.yanks):
            rows = list(self.yanks[(ecosystem, package)].values())
            rows.sort(key=lambda r: _version_key(ecosystem, r["version"]))
            yanks.extend({"ecosystem": r["ecosystem"], "package": r["package"],
                          "version": r["version"], "day": r["day"]} for r in rows)
        freezes = [dict(row) for row in sorted(
            self.freezes, key=lambda r: (r["deployment_id"], r["from"], r["until"], r["day"]))]
        return {
            "fixture": self.fixture,
            "holdings": holdings,
            "tokens": tokens,
            "used_tokens": sorted(self.used_tokens),
            "releases": releases,
            "advisories": advisories,
            "exposures": exposures,
            "plans": plans,
            "yanks": yanks,
            "freezes": freezes,
            "idem": self._idem_payload(),
            "highest_day": self.highest_day,
            "history": self._history_payload(),
            "import_floor": self.import_floor,
        }

    def _history_payload(self) -> dict:
        changes = {dep: [[day, crit, list(windows)] for day, crit, windows in rows]
                   for dep, rows in sorted(self.dep_changes.items())}
        scans: dict[str, list] = {}
        for dep, rows in sorted(self.dep_scans.items()):
            out = []
            previous = None
            for day, packages, _seq in rows:
                if previous is not None and packages == previous:
                    out.append([day, None])
                else:
                    out.append([day, [list(item) for item in packages]])
                previous = packages
            scans[dep] = out
        episodes = []
        for dep in sorted(self.dep_episodes):
            for ep in self.dep_episodes[dep]:
                offset = _fix_by_offset(self._advisories[ep["advisory_id"]]["severity"])
                episodes.append({
                    "deployment_id": ep["deployment_id"], "advisory_id": ep["advisory_id"],
                    "ecosystem": ep["ecosystem"], "package": ep["package"],
                    "opened_day": ep["opened_day"], "fix_by": ep["opened_day"] + offset,
                    "closed_day": ep["closed_day"],
                    "versions": [list(v) for v in ep["versions"]]})
        return {"changes": changes, "scans": scans, "episodes": episodes}

    def _export_document(self) -> dict:
        if self._base_payload is None:
            payload = {"baseline": None, "journal": [], "idem": [], "known_floor": 0}
        else:
            payload = {"baseline": self._base_payload,
                       "journal": [{"op": e["op"], "data": e["data"]} for e in self._journal],
                       "idem": self._idem_payload(),
                       "known_floor": self.known_floor}
        return {"format": FORMAT, "checksum": _canonical_hash(payload), "payload": payload}

    def export_state(self) -> dict:
        with self._lock:
            return self._export_document()

    def _load_doc(self, doc: dict, imported: bool = False) -> "Store":
        payload = doc.get("payload")
        if not isinstance(payload, dict):
            raise _fail("invalid export document")
        expected = _canonical_hash(payload)
        if not isinstance(doc.get("checksum"), str) or not hmac.compare_digest(doc["checksum"], expected):
            raise _fail("invalid export checksum")
        fmt = doc.get("format")
        journal: list[dict] = []
        idem = None
        if fmt == FORMAT:
            if set(payload) != {"baseline", "journal", "idem", "known_floor"}:
                raise _fail("invalid export payload")
            state0 = self._rebuild_from_payload(payload["baseline"], True)
            known_floor = payload["known_floor"]
            if not _is_int(known_floor) or known_floor < 0:
                raise _fail("invalid known floor")
            raw = payload["journal"]
            if not isinstance(raw, list):
                raise _fail("invalid journal")
            for item in raw:
                if (not isinstance(item, dict) or set(item) != {"op", "data"}
                        or item["op"] not in self._JOURNAL_OPS or not isinstance(item["data"], dict)):
                    raise _fail("invalid journal")
                journal.append({"op": item["op"], "data": item["data"]})
            idem = _parse_idem(payload["idem"])
        else:
            if fmt == STAGE1_FORMAT:
                payload = self._upgrade_stage1_payload(payload)
            state0 = self._rebuild_from_payload(payload, fmt == STAGE3_FORMAT)
            known_floor = state0["highest_day"]
            if imported and fmt == STAGE3_FORMAT:
                state0["import_floor"] = max(state0["import_floor"], state0["highest_day"])
        state0["known_floor"] = known_floor
        shell = self._build(state0, [])
        shell._base_payload = shell._baseline_payload()
        for entry in journal:
            shell._apply_entry(entry)
        if idem is not None:
            shell.idem = idem
        if known_floor > shell.highest_day:
            raise _fail("invalid known floor")
        return shell

    def _upgrade_stage1_payload(self, payload: dict) -> dict:
        required = {"fixture", "holdings", "tokens", "used_tokens", "releases",
                    "advisories", "exposures", "plans", "idem", "highest_day"}
        if set(payload) != required:
            raise _fail("invalid stage-1 export payload")
        holdings = payload["holdings"]
        if not isinstance(holdings, list):
            raise _fail("invalid deployments")
        new_holdings = []
        for item in holdings:
            if not isinstance(item, dict):
                raise _fail("invalid deployment record")
            row = dict(item)
            raw_packages = item.get("packages")
            if not isinstance(raw_packages, list):
                raise _fail("invalid packages")
            converted = []
            for pair in raw_packages:
                if (not isinstance(pair, list) or len(pair) != 2
                        or not isinstance(pair[0], str) or not isinstance(pair[1], str)):
                    raise _fail("invalid package")
                converted.append({"ecosystem": "plain", "package": pair[0], "version": pair[1]})
            row["packages"] = converted
            new_holdings.append(row)
        raw_releases = payload["releases"]
        if not isinstance(raw_releases, dict):
            raise _fail("invalid releases")
        new_releases = []
        for package, version_list in raw_releases.items():
            if not isinstance(package, str) or not isinstance(version_list, list):
                raise _fail("invalid releases")
            for version in version_list:
                if not isinstance(version, str):
                    raise _fail("invalid version")
                new_releases.append({"ecosystem": "plain", "package": package, "version": version})
        raw_advisories = payload["advisories"]
        if not isinstance(raw_advisories, list):
            raise _fail("invalid advisories")
        new_advisories = []
        for item in raw_advisories:
            if not isinstance(item, dict) or "ecosystem" in item:
                raise _fail("invalid advisory record")
            new_advisories.append({**item, "ecosystem": "plain"})
        raw_exposures = payload["exposures"]
        if not isinstance(raw_exposures, list):
            raise _fail("invalid exposures")
        new_exposures = []
        for item in raw_exposures:
            if not isinstance(item, dict) or "ecosystem" in item:
                raise _fail("invalid exposure record")
            new_exposures.append({**item, "ecosystem": "plain"})
        raw_plans = payload["plans"]
        if not isinstance(raw_plans, list):
            raise _fail("invalid plans")
        new_plans = []
        for item in raw_plans:
            if not isinstance(item, dict) or not isinstance(item.get("upgrades"), list):
                raise _fail("invalid plan record")
            upgrades = []
            for upgrade in item["upgrades"]:
                if not isinstance(upgrade, dict) or "ecosystem" in upgrade:
                    raise _fail("invalid upgrade")
                upgrades.append({**upgrade, "ecosystem": "plain"})
            new_plans.append({**item, "upgrades": upgrades})
        return {
            "fixture": payload["fixture"],
            "holdings": new_holdings,
            "tokens": payload["tokens"],
            "used_tokens": payload["used_tokens"],
            "releases": new_releases,
            "advisories": new_advisories,
            "exposures": new_exposures,
            "plans": new_plans,
            "yanks": [],
            "freezes": [],
            "idem": payload["idem"],
            "highest_day": payload["highest_day"],
        }


    def _rebuild_from_payload(self, payload: dict, has_history: bool = False) -> dict:
        required = {"fixture", "holdings", "tokens", "used_tokens", "releases",
                    "advisories", "exposures", "plans", "yanks", "freezes",
                    "idem", "highest_day"}
        if has_history:
            required = required | {"history", "import_floor"}
        if set(payload) != required:
            raise _fail("invalid export payload")
        fixture = payload["fixture"]
        if not isinstance(fixture, dict):
            raise _fail("invalid fixture")
        normalized_fixture = validate_reset_body(fixture)
        teams = {t["team_id"]: dict(t) for t in normalized_fixture["teams"]}
        tokens: dict[str, dict] = {}
        fixture_tokens = {
            normalized_fixture["feed_token"]: {"kind": "feed"},
            normalized_fixture["scanner_token"]: {"kind": "scanner"},
            normalized_fixture["ops_token"]: {"kind": "ops"},
        }
        for team in normalized_fixture["teams"]:
            fixture_tokens[team["token"]] = {"kind": "team", "team_id": team["team_id"]}
        raw_used = payload["used_tokens"]
        if not isinstance(raw_used, list) or not all(isinstance(t, str) and t for t in raw_used):
            raise _fail("invalid used_tokens")
        if not set(fixture_tokens) <= set(raw_used):
            raise _fail("invalid used_tokens")

        def token_caller(value: Any) -> dict:
            if not isinstance(value, dict):
                raise _fail("invalid token caller")
            kind = value.get("kind")
            if kind in ("feed", "scanner", "ops"):
                if set(value) != {"kind"}:
                    raise _fail("invalid token caller")
                return {"kind": kind}
            if kind == "team":
                if set(value) != {"kind", "team_id"}:
                    raise _fail("invalid token caller")
                team_id = validate_id(value["team_id"])
                if team_id not in teams:
                    raise _fail("unknown team")
                return {"kind": "team", "team_id": team_id}
            raise _fail("invalid token caller")

        raw_tokens = payload["tokens"]
        if not isinstance(raw_tokens, list):
            raise _fail("invalid tokens")
        for item in raw_tokens:
            if not isinstance(item, dict) or set(item) != {"token", "caller"}:
                raise _fail("invalid token record")
            tok = item["token"]
            if not isinstance(tok, str) or not tok or tok in tokens:
                raise _fail("invalid token record")
            caller = token_caller(item["caller"])
            tokens[tok] = caller
        if not tokens:
            raise _fail("missing tokens")
        used_tokens = set(raw_used)
        for tok, caller in tokens.items():
            if tok not in used_tokens:
                raise _fail("invalid used_tokens")
            if caller.get("kind") == "team" and caller["team_id"] in teams:
                teams[caller["team_id"]]["token"] = tok

        deployments_data: dict[str, dict] = {}
        holdings = payload["holdings"]
        if not isinstance(holdings, list):
            raise _fail("invalid deployments")
        for item in holdings:
            if not isinstance(item, dict) or set(item) != {
                    "deployment_id", "team_id", "criticality", "windows",
                    "packages", "last_scan_day"}:
                raise _fail("invalid deployment record")
            deployment_id = validate_id(item["deployment_id"])
            if deployment_id in deployments_data or deployment_id not in {
                    d["deployment_id"] for d in normalized_fixture["deployments"]}:
                raise _fail("invalid deployment record")
            team_id = validate_id(item["team_id"])
            if team_id not in teams:
                raise _fail("unknown team")
            criticality = validate_criticality(item["criticality"])
            windows = validate_windows(item["windows"])
            raw_packages = item["packages"]
            if not isinstance(raw_packages, list):
                raise _fail("invalid packages")
            packages: dict[tuple[str, str], str] = {}
            for entry in raw_packages:
                if not isinstance(entry, dict) or set(entry) != {"ecosystem", "package", "version"}:
                    raise _fail("invalid package")
                ecosystem = validate_ecosystem(entry["ecosystem"])
                package = validate_package(entry["package"])
                version = validate_version(ecosystem, entry["version"])
                key = (ecosystem, package)
                if key in packages:
                    raise _fail("duplicate package")
                packages[key] = version
            last_scan_day = item["last_scan_day"]
            if last_scan_day is not None:
                last_scan_day = validate_day(last_scan_day)
            deployments_data[deployment_id] = {
                "deployment_id": deployment_id, "team_id": team_id,
                "criticality": criticality, "windows": windows,
                "packages": packages, "last_scan_day": last_scan_day,
            }
        if set(deployments_data) != {d["deployment_id"] for d in normalized_fixture["deployments"]}:
            raise _fail("missing deployment record")
        for item in normalized_fixture["deployments"]:
            row = deployments_data[item["deployment_id"]]
            if row["team_id"] != item["team_id"]:
                raise _fail("deployment team mismatch")
        highest_day = validate_day(payload["highest_day"])
        for row in deployments_data.values():
            if row["last_scan_day"] is not None and row["last_scan_day"] > highest_day:
                raise _fail("scan day above highest accepted day")

        raw_releases = payload["releases"]
        if not isinstance(raw_releases, list):
            raise _fail("invalid releases")
        releases: dict[tuple[str, str], dict[tuple, str]] = {}
        release_requires: dict[tuple[str, str], dict[tuple, list]] = {}
        release_fields = {"ecosystem", "package", "version"}
        if has_history:
            release_fields = release_fields | {"requires"}
        for item in raw_releases:
            if not isinstance(item, dict) or set(item) != release_fields:
                raise _fail("invalid release record")
            ecosystem = validate_ecosystem(item["ecosystem"])
            package = validate_package(item["package"])
            version = validate_version(ecosystem, item["version"])
            key = (ecosystem, package)
            table = releases.setdefault(key, {})
            canonical = _version_key(ecosystem, version)
            if canonical in table:
                raise _fail("duplicate release")
            table[canonical] = version
            requires = validate_requires(ecosystem, package, item["requires"]) if has_history else []
            if requires:
                release_requires.setdefault(key, {})[canonical] = requires
        for row in deployments_data.values():
            for (ecosystem, package), version in row["packages"].items():
                table = releases.get((ecosystem, package), {})
                if _version_key(ecosystem, version) not in table:
                    raise _fail("running package was not released")

        raw_advisories = payload["advisories"]
        if not isinstance(raw_advisories, list):
            raise _fail("invalid advisories")
        advisories: dict[str, dict] = {}
        advisories_by_package: dict[tuple[str, str], set[str]] = {}
        adv_events: dict[str, list] = {}
        for item in raw_advisories:
            if not isinstance(item, dict) or set(item) != {
                    "advisory_id", "ecosystem", "package", "ranges", "severity", "likelihood",
                    "published_day", "exploited_day"}:
                raise _fail("invalid advisory record")
            advisory_id = validate_id(item["advisory_id"])
            if advisory_id in advisories:
                raise _fail("duplicate advisory")
            ecosystem = validate_ecosystem(item["ecosystem"])
            package = validate_package(item["package"])
            ranges = validate_ranges(ecosystem, item["ranges"])
            severity = item["severity"]
            likelihood = item["likelihood"]
            if not _is_int(severity) or severity < 0 or severity > 100:
                raise _fail("invalid severity")
            if not _is_int(likelihood) or likelihood < 0 or likelihood > 1000:
                raise _fail("invalid likelihood")
            published_day = validate_day(item["published_day"])
            if published_day > highest_day:
                raise _fail("advisory published after highest accepted day")
            exploited_day = item["exploited_day"]
            if exploited_day is not None:
                exploited_day = validate_day(exploited_day)
                if exploited_day > highest_day:
                    raise _fail("exploited day above highest accepted day")
            advisories[advisory_id] = {
                "advisory_id": advisory_id, "ecosystem": ecosystem,
                "package": package, "ranges": ranges,
                "severity": severity, "likelihood": likelihood,
                "published_day": published_day, "exploited_day": exploited_day,
                "amended_day": None, "withdrawn_day": None,
            }
            adv_events[advisory_id] = [(published_day, severity)]
            advisories_by_package.setdefault((ecosystem, package), set()).add(advisory_id)

        raw_exposures = payload["exposures"]
        if not isinstance(raw_exposures, list):
            raise _fail("invalid exposures")
        exposures: dict[str, dict[str, dict]] = {}
        for item in raw_exposures:
            if not isinstance(item, dict) or set(item) != {
                    "deployment_id", "advisory_id", "ecosystem", "package",
                    "version", "opened_day", "fix_by"}:
                raise _fail("invalid exposure record")
            deployment_id = validate_id(item["deployment_id"])
            advisory_id = validate_id(item["advisory_id"])
            if advisory_id in exposures.get(deployment_id, {}):
                raise _fail("duplicate exposure")
            if deployment_id not in deployments_data or advisory_id not in advisories:
                raise _fail("invalid exposure reference")
            ecosystem = validate_ecosystem(item["ecosystem"])
            package = validate_package(item["package"])
            version = validate_version(ecosystem, item["version"])
            opened_day = validate_day(item["opened_day"])
            if opened_day > highest_day:
                raise _fail("exposure opened after highest accepted day")
            fix_by = validate_day(item["fix_by"])
            advisory = advisories[advisory_id]
            if advisory["ecosystem"] != ecosystem or advisory["package"] != package:
                raise _fail("exposure advisory package mismatch")
            if not _covered(ecosystem, version, advisory["ranges"]):
                raise _fail("exposure is not holding")
            running = deployments_data[deployment_id]["packages"].get((ecosystem, package))
            if running is None or not _same_version(ecosystem, running, version):
                raise _fail("exposure does not match what runs")
            if fix_by != opened_day + _fix_by_offset(advisory["severity"]):
                raise _fail("invalid fix_by")
            exposures.setdefault(deployment_id, {})[advisory_id] = {
                "deployment_id": deployment_id, "advisory_id": advisory_id,
                "ecosystem": ecosystem, "package": package, "version": version,
                "opened_day": opened_day, "fix_by": fix_by,
            }

        raw_yanks = payload["yanks"]
        if not isinstance(raw_yanks, list):
            raise _fail("invalid yanks")
        yanks: dict[tuple[str, str], dict[tuple, dict]] = {}
        for item in raw_yanks:
            if not isinstance(item, dict) or set(item) != {"ecosystem", "package", "version", "day"}:
                raise _fail("invalid yank record")
            ecosystem = validate_ecosystem(item["ecosystem"])
            package = validate_package(item["package"])
            version = validate_version(ecosystem, item["version"])
            day = validate_day(item["day"])
            if day > highest_day:
                raise _fail("yank day above highest accepted day")
            table = releases.get((ecosystem, package), {})
            canonical = _version_key(ecosystem, version)
            if canonical not in table:
                raise _fail("yank of unreleased version")
            bag = yanks.setdefault((ecosystem, package), {})
            if canonical in bag:
                raise _fail("duplicate yank")
            bag[canonical] = {"ecosystem": ecosystem, "package": package,
                              "version": table[canonical], "day": day}

        raw_freezes = payload["freezes"]
        if not isinstance(raw_freezes, list):
            raise _fail("invalid freezes")
        freezes: list[dict] = []
        for item in raw_freezes:
            if not isinstance(item, dict) or set(item) != {"deployment_id", "from", "until", "day"}:
                raise _fail("invalid freeze record")
            normalized = validate_freeze_body(item)
            if normalized["deployment_id"] not in deployments_data:
                raise _fail("freeze of unknown deployment")
            if normalized["day"] > highest_day:
                raise _fail("freeze day above highest accepted day")
            freezes.append(normalized)

        raw_plans = payload["plans"]
        if not isinstance(raw_plans, list):
            raise _fail("invalid plans")
        plans: dict[int, dict] = {}
        for item in raw_plans:
            if not isinstance(item, dict) or set(item) != {"day", "slots", "upgrades"}:
                raise _fail("invalid plan record")
            day = validate_day(item["day"])
            if day > highest_day:
                raise _fail("plan day above highest accepted day")
            slots = item["slots"]
            if not _is_int(slots) or slots < 0 or slots > 1000:
                raise _fail("invalid slots")
            if day in plans:
                raise _fail("duplicate plan")
            raw_upgrades = item["upgrades"]
            if not isinstance(raw_upgrades, list):
                raise _fail("invalid upgrades")
            upgrades: list[dict] = []
            seen_pairs: set[tuple[str, str, str]] = set()
            for upgrade in raw_upgrades:
                if not isinstance(upgrade, dict) or set(upgrade) != {
                        "deployment_id", "ecosystem", "package", "version"}:
                    raise _fail("invalid upgrade")
                deployment_id = validate_id(upgrade["deployment_id"])
                if deployment_id not in deployments_data:
                    raise _fail("upgrade of unknown deployment")
                ecosystem = validate_ecosystem(upgrade["ecosystem"])
                package = validate_package(upgrade["package"])
                version = validate_version(ecosystem, upgrade["version"])
                pair = (deployment_id, ecosystem, package)
                if pair in seen_pairs:
                    raise _fail("duplicate upgrade")
                seen_pairs.add(pair)
                upgrades.append({"deployment_id": deployment_id, "ecosystem": ecosystem,
                                 "package": package, "version": version})
            if _plan_slot_cost(upgrades) > slots:
                raise _fail("plan exceeds slots")
            plans[day] = {"day": day, "slots": slots, "upgrades": upgrades}

        idem = _parse_idem(payload["idem"])

        state = {"fixture": normalized_fixture, "teams": teams,
                 "deployments_data": deployments_data, "tokens": tokens,
                 "used_tokens": used_tokens, "releases": releases,
                 "release_requires": release_requires,
                 "yanks": yanks, "freezes": freezes,
                 "advisories": advisories, "advisories_by_package": advisories_by_package,
                 "exposures": exposures, "plans": plans, "idem": idem,
                 "highest_day": highest_day, "adv_events": adv_events,
                 "acceptances": {}, "known_floor": 0}
        if has_history:
            self._history_from_payload(state, payload["history"], payload["import_floor"])
        else:
            self._baseline_history(state)
        state.pop("exposures")
        return state

    @staticmethod
    def _baseline_history(state: dict) -> None:
        dep_changes = {}
        dep_scans = {}
        for dep_id, row in state["deployments_data"].items():
            dep_changes[dep_id] = [(-1, row["criticality"], tuple(row["windows"]))]
            scans = []
            if row["packages"] or row["last_scan_day"] is not None:
                day = row["last_scan_day"]
                scans.append((day if day is not None else 0, tuple(
                    (e, p, v) for (e, p), v in sorted(row["packages"].items())), -1))
            dep_scans[dep_id] = scans
        dep_episodes = {dep_id: [] for dep_id in state["deployments_data"]}
        dep_open = {dep_id: {} for dep_id in state["deployments_data"]}
        for dep_id in sorted(state["exposures"]):
            for adv_id in sorted(state["exposures"][dep_id]):
                row = state["exposures"][dep_id][adv_id]
                ep = {k: row[k] for k in ("deployment_id", "advisory_id", "ecosystem", "package",
                                          "opened_day")}
                ep["closed_day"] = None
                ep["versions"] = [(row["opened_day"], row["version"])]
                dep_episodes[dep_id].append(ep)
                dep_open[dep_id][adv_id] = ep
        state["dep_changes"] = dep_changes
        state["dep_scans"] = dep_scans
        state["dep_episodes"] = dep_episodes
        state["dep_open"] = dep_open
        state["import_floor"] = state["highest_day"]

    @staticmethod
    def _history_from_payload(state: dict, history: Any, floor: Any) -> None:
        if not isinstance(history, dict) or set(history) != {"changes", "scans", "episodes"}:
            raise _fail("invalid history")
        highest = state["highest_day"]
        deployments = state["deployments_data"]
        if not _is_int(floor) or floor < 0 or floor > highest:
            raise _fail("invalid import floor")
        changes = history["changes"]
        scans = history["scans"]
        if not isinstance(changes, dict) or set(changes) != set(deployments):
            raise _fail("invalid history changes")
        if not isinstance(scans, dict) or set(scans) != set(deployments):
            raise _fail("invalid history scans")
        dep_changes = {}
        for dep_id, rows in changes.items():
            if not isinstance(rows, list) or not rows:
                raise _fail("invalid history changes")
            out = []
            last_day = -2
            for row in rows:
                if not isinstance(row, list) or len(row) != 3:
                    raise _fail("invalid history changes")
                day, crit, windows = row
                if not _is_int(day) or day < -1 or day > highest or day < last_day:
                    raise _fail("invalid history changes")
                last_day = day
                out.append((day, validate_criticality(crit), tuple(validate_windows(windows))))
            if out[0][0] != -1:
                raise _fail("invalid history changes")
            dep_changes[dep_id] = out
        dep_scans = {}
        for dep_id, rows in scans.items():
            if not isinstance(rows, list):
                raise _fail("invalid history scans")
            out = []
            last_day = -1
            previous = None
            for row in rows:
                if not isinstance(row, list) or len(row) != 2:
                    raise _fail("invalid history scans")
                day, raw = row
                if not _is_int(day) or day < 0 or day > highest or day < last_day:
                    raise _fail("invalid history scans")
                last_day = day
                if raw is None:
                    if previous is None:
                        raise _fail("invalid history scans")
                    packages = previous
                else:
                    if not isinstance(raw, list):
                        raise _fail("invalid history scans")
                    items = []
                    for entry in raw:
                        if not isinstance(entry, list) or len(entry) != 3:
                            raise _fail("invalid history scans")
                        ecosystem = validate_ecosystem(entry[0])
                        items.append((ecosystem, validate_package(entry[1]),
                                      validate_version(ecosystem, entry[2])))
                    packages = tuple(items)
                out.append((day, packages, -1))
                previous = packages
            dep_scans[dep_id] = out
        dep_episodes = {dep_id: [] for dep_id in deployments}
        dep_open = {dep_id: {} for dep_id in deployments}
        raw_episodes = history["episodes"]
        if not isinstance(raw_episodes, list):
            raise _fail("invalid history episodes")
        for item in raw_episodes:
            if not isinstance(item, dict) or set(item) != {
                    "deployment_id", "advisory_id", "ecosystem", "package", "opened_day",
                    "fix_by", "closed_day", "versions"}:
                raise _fail("invalid history episodes")
            ecosystem = validate_ecosystem(item["ecosystem"])
            ep = {"deployment_id": validate_id(item["deployment_id"]),
                  "advisory_id": validate_id(item["advisory_id"]),
                  "ecosystem": ecosystem, "package": validate_package(item["package"]),
                  "opened_day": validate_day(item["opened_day"]),
                  "closed_day": None if item["closed_day"] is None else validate_day(item["closed_day"])}
            raw_versions = item["versions"]
            if not isinstance(raw_versions, list) or not raw_versions:
                raise _fail("invalid history episodes")
            versions_out = []
            for pair in raw_versions:
                if not isinstance(pair, list) or len(pair) != 2:
                    raise _fail("invalid history episodes")
                versions_out.append((validate_day(pair[0]), validate_version(ecosystem, pair[1])))
            ep["versions"] = versions_out
            if ep["deployment_id"] not in deployments or ep["advisory_id"] not in state["advisories"]:
                raise _fail("invalid history episodes")
            if ep["opened_day"] > highest or (ep["closed_day"] is not None and ep["closed_day"] > highest):
                raise _fail("invalid history episodes")
            validate_day(item["fix_by"])
            dep_episodes[ep["deployment_id"]].append(ep)
            if ep["closed_day"] is None:
                if ep["advisory_id"] in dep_open[ep["deployment_id"]]:
                    raise _fail("invalid history episodes")
                dep_open[ep["deployment_id"]][ep["advisory_id"]] = ep
        current = {(d, a) for d, rows in state["exposures"].items() for a in rows}
        if current != {(d, a) for d, rows in dep_open.items() for a in rows}:
            raise _fail("history does not match exposures")
        state["dep_changes"] = dep_changes
        state["dep_scans"] = dep_scans
        state["dep_episodes"] = dep_episodes
        state["dep_open"] = dep_open
        state["import_floor"] = floor

    # -- import / reset ------------------------------------------------------
    def import_state(self, doc: Any) -> None:
        with self._lock:
            if not isinstance(doc, dict) or set(doc) != {"format", "checksum", "payload"}:
                raise _fail("invalid export document")
            if doc.get("format") not in (FORMAT, STAGE3_FORMAT, STAGE2_FORMAT, STAGE1_FORMAT):
                raise _fail("invalid export document")
            try:
                shell = self._load_doc(doc, True)
            except ApiError:
                raise
            except Exception:
                raise _fail("invalid export document") from None
            self._adopt(shell)
            self._generation = secrets.token_hex(16)
            self._wal_seq = 0
            self._write_snapshot()
            self._truncate_wal()

    def reset(self, body: Any) -> None:
        with self._lock:
            normalized = validate_reset_body(body)
            state = self._empty_state_for_fixture(normalized)
            shell = self._build(state, [])
            shell._base_payload = shell._baseline_payload()
            self._adopt(shell)
            self._generation = secrets.token_hex(16)
            self._wal_seq = 0
            self._write_snapshot()
            self._truncate_wal()

    def _empty_state_for_fixture(self, fixture: dict) -> dict:
        teams = {t["team_id"]: dict(t) for t in fixture["teams"]}
        deployments_data = {
            d["deployment_id"]: {
                "deployment_id": d["deployment_id"], "team_id": d["team_id"],
                "criticality": d["criticality"], "windows": list(d["windows"]),
                "packages": {}, "last_scan_day": None,
            }
            for d in fixture["deployments"]
        }
        tokens: dict[str, dict] = {}
        used_tokens: set[str] = set()
        for name, kind in (("feed_token", "feed"), ("scanner_token", "scanner"), ("ops_token", "ops")):
            tokens[fixture[name]] = {"kind": kind}
            used_tokens.add(fixture[name])
        for team in fixture["teams"]:
            tokens[team["token"]] = {"kind": "team", "team_id": team["team_id"]}
            used_tokens.add(team["token"])
        return {"fixture": fixture, "teams": teams, "deployments_data": deployments_data,
                "tokens": tokens, "used_tokens": used_tokens, "releases": {},
                "release_requires": {}, "yanks": {}, "freezes": [],
                "advisories": {}, "advisories_by_package": {},
                "plans": {}, "idem": {}, "highest_day": 0,
                "dep_changes": {dep_id: [(-1, row["criticality"], tuple(row["windows"]))]
                                for dep_id, row in deployments_data.items()},
                "dep_scans": {dep_id: [] for dep_id in deployments_data},
                "dep_episodes": {dep_id: [] for dep_id in deployments_data},
                "dep_open": {dep_id: {} for dep_id in deployments_data},
                "adv_events": {}, "acceptances": {},
                "import_floor": 0, "known_floor": 0}

    # -- caller / read helpers ---------------------------------------------
    def caller_for_token(self, token: Any) -> dict | None:
        with self._lock:
            caller = self.tokens.get(token)
            if caller is None:
                return None
            return dict(caller)

    def caller_key(self, caller: dict) -> str:
        kind = caller.get("kind")
        if kind == "team":
            return f"team:{caller['team_id']}"
        return str(kind)

    def _deployment_view(self, row: dict) -> dict:
        packages = [{"ecosystem": e, "package": p, "version": v}
                    for (e, p), v in sorted(row["packages"].items())]
        return {
            "deployment_id": row["deployment_id"],
            "team_id": row["team_id"],
            "criticality": row["criticality"],
            "windows": list(row["windows"]),
            "packages": packages,
            "last_scan_day": row["last_scan_day"],
        }

    def get_deployment(self, deployment_id: str, caller: dict | None,
                       as_of: int | None = None) -> dict:
        with self._lock:
            row = self.deployments_data.get(deployment_id)
            if row is None:
                raise ApiError(404, "not_found", "unknown deployment")
            if caller is not None and caller.get("kind") == "team" \
                    and caller.get("team_id") != row["team_id"]:
                raise ApiError(404, "not_found", "unknown deployment")
            if as_of is None:
                return self._deployment_view(row)
            self._check_as_of(as_of)
            return self._deployment_view_as_of(row, as_of)

    def _deployment_view_as_of(self, row: dict, day: int) -> dict:
        deployment_id = row["deployment_id"]
        change = self._at(self.dep_changes[deployment_id], day)
        scan = self._at(self.dep_scans[deployment_id], day)
        packages = [] if scan is None else [
            {"ecosystem": e, "package": p, "version": v} for e, p, v in scan[1]]
        return {
            "deployment_id": deployment_id,
            "team_id": row["team_id"],
            "criticality": change[1],
            "windows": list(change[2]),
            "packages": packages,
            "last_scan_day": None if scan is None else scan[0],
        }

    @staticmethod
    def _at(entries: list, day: int):
        index = bisect.bisect_right(entries, day, key=lambda entry: entry[0])
        return entries[index - 1] if index else None

    def _check_as_of(self, as_of: Any) -> None:
        if not _is_int(as_of) or as_of < 0 or as_of > self.highest_day \
                or as_of < self.import_floor:
            raise ApiError(422, "validation_failed", "invalid as_of")

    def _check_known(self, as_of: Any, known: Any) -> None:
        if known is None:
            return
        if as_of is None or not _is_int(known) or known < as_of \
                or known > self.highest_day or known < self.known_floor:
            raise ApiError(422, "validation_failed", "invalid known")

    def _advisory_view(self, row: dict) -> dict:
        return {
            "advisory_id": row["advisory_id"],
            "ecosystem": row["ecosystem"],
            "package": row["package"],
            "ranges": [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in row["ranges"]],
            "severity": row["severity"],
            "likelihood": row["likelihood"],
            "published_day": row["published_day"],
            "exploited_day": row["exploited_day"],
            "amended_day": row["amended_day"],
            "withdrawn_day": row["withdrawn_day"],
        }

    def get_advisory(self, advisory_id: str) -> dict:
        with self._lock:
            row = self._advisories.get(advisory_id)
            if row is None:
                raise ApiError(404, "not_found", "unknown advisory")
            return self._advisory_view(row)

    # -- planner-facing read helpers ---------------------------------------
    @property
    def deployments(self) -> dict:
        return self.deployments_data

    @property
    def advisories(self) -> dict:
        return {key: row for key, row in self._advisories.items()
                if row["withdrawn_day"] is None}

    def deployment_packages(self, deployment_id: str) -> dict[tuple[str, str], str]:
        with self._lock:
            row = self.deployments_data.get(deployment_id)
            return dict(row["packages"]) if row is not None else {}

    def all_released_versions(self, ecosystem: str, package: str) -> list[str]:
        with self._lock:
            table = self.releases.get((ecosystem, package), {})
            return versions.sort_versions(ecosystem, list(table.values()))

    def released_versions(self, ecosystem: str, package: str) -> list[str]:
        with self._lock:
            table = self.releases.get((ecosystem, package), {})
            yanked = self.yanks.get((ecosystem, package), {})
            legal = [text for canonical, text in table.items() if canonical not in yanked]
            return versions.sort_versions(ecosystem, legal)

    def is_yanked(self, ecosystem: str, package: str, version: str) -> bool:
        with self._lock:
            canonical = _version_key(ecosystem, version)
            return canonical in self.yanks.get((ecosystem, package), {})

    def version_older(self, ecosystem: str, left: str, right: str) -> bool:
        return versions.version_older(ecosystem, left, right)

    def same_version(self, ecosystem: str, left: str, right: str) -> bool:
        return versions.same_version(ecosystem, left, right)

    def covered(self, ecosystem: str, version: str, ranges: list[dict]) -> bool:
        return versions.covered(ecosystem, version, ranges)

    def requires_of(self, ecosystem: str, package: str, version: str) -> list[dict]:
        with self._lock:
            table = self.release_requires.get((ecosystem, package))
            if not table:
                return []
            try:
                canonical = _version_key(ecosystem, version)
            except ApiError:
                return []
            return [{"package": r["package"],
                     "range": {"introduced": r["range"]["introduced"],
                               "fixed": r["range"]["fixed"]}}
                    for r in table.get(canonical, ())]

    def windowed(self, deployment_id: str, day: int) -> bool:
        with self._lock:
            row = self.deployments_data.get(deployment_id)
            if row is None:
                return False
            return (day % 7) in row["windows"]

    def is_frozen(self, deployment_id: str, day: int) -> bool:
        with self._lock:
            for freeze in self.freezes:
                if freeze["deployment_id"] == deployment_id \
                        and freeze["from"] <= day <= freeze["until"]:
                    return True
            return False

    def eligible(self, deployment_id: str, day: int) -> bool:
        with self._lock:
            return self.windowed(deployment_id, day) and not self.is_frozen(deployment_id, day)

    def accepted_until(self, deployment_id: str, advisory_id: str, day: int) -> int | None:
        with self._lock:
            best = None
            for start, until in self.acceptances.get((deployment_id, advisory_id), ()):
                if start <= day <= until and (best is None or until > best):
                    best = until
            return best

    def accepted_on(self, deployment_id: str, advisory_id: str, day: int) -> bool:
        return self.accepted_until(deployment_id, advisory_id, day) is not None

    # -- exposure reading --------------------------------------------------
    def _severity_at(self, advisory_id: str, day: int) -> int:
        events = self.adv_events[advisory_id]
        found = self._at(events, day)
        return (events[0] if found is None else found)[1]

    def _weight(self, deployment_id: str, advisory_id: str, fix_by: int, day: int) -> int:
        if self.accepted_on(deployment_id, advisory_id, day):
            return 0
        change = self._at(self.dep_changes[deployment_id], day)
        weight = change[1] * self._severity_at(advisory_id, day)
        exploited_day = self._advisories[advisory_id]["exploited_day"]
        if exploited_day is not None and exploited_day <= day:
            weight *= 10
        if day > fix_by:
            weight *= 5
        return weight

    def exposure_weight(self, exposure_row: dict, day: int) -> int:
        with self._lock:
            deployment_id, advisory_id = exposure_row["deployment_id"], exposure_row["advisory_id"]
            if deployment_id not in self.deployments_data or advisory_id not in self._advisories:
                return 0
            fix_by = exposure_row.get("fix_by")
            if fix_by is None:
                fix_by = day
            return self._weight(deployment_id, advisory_id, fix_by, day)

    def _fix_by(self, ep: dict, day: int) -> int:
        return ep["opened_day"] + _fix_by_offset(self._severity_at(ep["advisory_id"], day))

    def _items_live(self) -> list:
        found = []
        for deployment_id in sorted(self.dep_open):
            held = self.dep_open[deployment_id]
            for advisory_id in sorted(held):
                ep = held[advisory_id]
                found.append(((deployment_id, advisory_id), ep, ep["versions"][-1][1]))
        return found

    def _items_as_of(self, day: int) -> list:
        found = []
        for deployment_id, episodes in self.dep_episodes.items():
            for ep in episodes:
                if ep["opened_day"] > day or (ep["closed_day"] is not None and ep["closed_day"] <= day):
                    continue
                at = self._at(ep["versions"], day)
                version = (ep["versions"][0] if at is None else at)[1]
                found.append(((deployment_id, ep["advisory_id"]), ep, version))
        found.sort(key=lambda item: item[0])
        return found

    def _views(self, items: list, day: int, live: bool) -> list[dict]:
        cache: dict[str, dict] = {}
        views = []
        for key, ep, version in items:
            deployment_id, advisory_id = key
            if deployment_id not in cache:
                if live:
                    running = self.deployments_data[deployment_id]["packages"]
                else:
                    scan = self._at(self.dep_scans[deployment_id], day)
                    running = {} if scan is None else {(e, p): v for e, p, v in scan[1]}
                cache[deployment_id] = graph.via_map(running, self.requires_of)
            via = cache[deployment_id].get((ep["ecosystem"], ep["package"]), [])
            fix_by = self._fix_by(ep, day)
            until = self.accepted_until(deployment_id, advisory_id, day)
            exploited_day = self._advisories[advisory_id]["exploited_day"]
            views.append({
                "deployment_id": deployment_id,
                "advisory_id": advisory_id,
                "ecosystem": ep["ecosystem"],
                "package": ep["package"],
                "version": version,
                "via": list(via),
                "opened_day": ep["opened_day"],
                "fix_by": fix_by,
                "exploited": exploited_day is not None and exploited_day <= day,
                "overdue": day > fix_by and until is None,
                "accepted_until": until,
            })
        return views

    def _via_of(self, packages: dict, package_key: tuple[str, str]) -> list[str]:
        return graph.via_map(packages, self.requires_of).get(package_key, [])

    def open_exposure_rows(self) -> list[dict]:
        with self._lock:
            return self._views(self._items_live(), self.highest_day, True)

    def _scratch(self, known: int) -> "Store":
        size = 0
        for entry in self._journal:
            if _entry_day(entry) > known:
                break
            size += 1
        best = None
        for index, (length, _store) in enumerate(self._scratch_cache):
            if length <= size and (best is None or length > self._scratch_cache[best][0]):
                best = index
        if best is None:
            store, length = self._build(self._base, []), 0
        else:
            length, store = self._scratch_cache.pop(best)
        for entry in self._journal[length:size]:
            store._apply_entry(entry)
        self._scratch_cache.append((size, store))
        del self._scratch_cache[:-4]
        return store

    def _reader(self, known: int | None) -> "Store":
        if known is None or known >= self.highest_day:
            return self
        return self._scratch(known)

    def list_exposures(self, caller: dict | None, deployment_id: str | None = None,
                       ecosystem: str | None = None, limit: int = 100,
                       after: str | None = None, as_of: int | None = None,
                       known: int | None = None) -> dict:
        if ecosystem is not None:
            ecosystem = validate_ecosystem(ecosystem)
        if not _is_int(limit) or limit < 1 or limit > 500:
            raise ApiError(422, "validation_failed", "invalid limit")
        after_key = None
        if after is not None:
            if not isinstance(after, str):
                raise ApiError(422, "validation_failed", "invalid after")
            pieces = after.split("/")
            if len(pieces) != 2 or not _ID_RE.fullmatch(pieces[0]) or not _ID_RE.fullmatch(pieces[1]):
                raise ApiError(422, "validation_failed", "invalid after")
            after_key = (pieces[0], pieces[1])
        with self._lock:
            if as_of is not None:
                self._check_as_of(as_of)
            self._check_known(as_of, known)
            if deployment_id is not None:
                row = self.deployments_data.get(deployment_id)
                if row is None:
                    raise ApiError(404, "not_found", "unknown deployment")
                if caller is not None and caller.get("kind") == "team" \
                        and caller.get("team_id") != row["team_id"]:
                    raise ApiError(404, "not_found", "unknown deployment")
            team_id = None
            if caller is not None and caller.get("kind") == "team":
                team_id = caller.get("team_id")
            reader = self._reader(known)
            live = as_of is None
            day = reader.highest_day if live else as_of
            items = reader._items_live() if live else reader._items_as_of(as_of)
            rows = []
            for item in items:
                dep_id, adv_id = item[0]
                if deployment_id is not None and dep_id != deployment_id:
                    continue
                if team_id is not None and self.deployments_data[dep_id]["team_id"] != team_id:
                    continue
                if ecosystem is not None and item[1]["ecosystem"] != ecosystem:
                    continue
                if after_key is not None and (dep_id, adv_id) <= after_key:
                    continue
                rows.append(item)
            page = rows[:limit]
            return {"exposures": reader._views(page, day, live), "has_more": len(rows) > limit}

    def summary(self, as_of: int | None = None, known: int | None = None) -> dict:
        with self._lock:
            if as_of is not None:
                self._check_as_of(as_of)
            self._check_known(as_of, known)
            reader = self._reader(known)
            live = as_of is None
            day = reader.highest_day if live else as_of
            items = reader._items_live() if live else reader._items_as_of(day)
            overdue = exploited_open = risk = 0
            for key, ep, _version in items:
                advisory = reader._advisories[key[1]]
                fix_by = reader._fix_by(ep, day)
                exploited_day = advisory["exploited_day"]
                if exploited_day is not None and exploited_day <= day:
                    exploited_open += 1
                if day > fix_by and not reader.accepted_on(key[0], key[1], day):
                    overdue += 1
                risk += reader._weight(key[0], key[1], fix_by, day)
            return {"day": day, "open_exposures": len(items), "overdue": overdue,
                    "exploited_open": exploited_open, "risk": risk}

    # -- exposure bookkeeping (per deployment; shared by replay and resimulation)
    @staticmethod
    def _recheck(deployment_id: str, episodes: list, held: dict, packages: dict,
                 day: int, row: dict) -> None:
        advisory_id = row["advisory_id"]
        version = packages.get((row["ecosystem"], row["package"]))
        holds = (row["withdrawn_day"] is None and version is not None
                 and _covered(row["ecosystem"], version, row["ranges"]))
        current = held.get(advisory_id)
        if holds:
            if current is None:
                ep = {"deployment_id": deployment_id, "advisory_id": advisory_id,
                      "ecosystem": row["ecosystem"], "package": row["package"],
                      "opened_day": day, "closed_day": None, "versions": [(day, version)]}
                episodes.append(ep)
                held[advisory_id] = ep
            elif current["versions"][-1][1] != version:
                current["versions"].append((day, version))
        elif current is not None:
            current["closed_day"] = day
            del held[advisory_id]

    def _refresh(self, deployment_id: str, episodes: list, held: dict, packages: dict,
                 day: int, advs: dict, by_package: dict) -> None:
        touched = set(held)
        for key in packages:
            touched.update(by_package.get(key, ()))
        for advisory_id in sorted(touched):
            self._recheck(deployment_id, episodes, held, packages, day, advs[advisory_id])

    @staticmethod
    def _packages_of(data: dict) -> dict:
        return {(p.get("ecosystem", "plain"), p["package"]): p["version"] for p in data["packages"]}

    @staticmethod
    def _scan_key(packages: dict) -> tuple:
        return tuple((e, p, v) for (e, p), v in sorted(packages.items()))

    def _resim(self, deployment_id: str) -> None:
        base = self._base
        base_row = base["deployments_data"][deployment_id]
        scans = list(base["dep_scans"].get(deployment_id, ()))
        episodes = copy.deepcopy(base["dep_episodes"].get(deployment_id, []))
        held = {ep["advisory_id"]: ep for ep in episodes if ep["closed_day"] is None}
        packages = dict(base_row["packages"])
        last_scan_day = base_row["last_scan_day"]
        advs = {key: {"advisory_id": key, "ecosystem": row["ecosystem"], "package": row["package"],
                      "ranges": row["ranges"], "withdrawn_day": None}
                for key, row in base["advisories"].items()}
        by_package = {key: set(ids) for key, ids in base["advisories_by_package"].items()}
        events = []
        for seq, entry in enumerate(self._journal):
            op = entry["op"]
            if op == "scan":
                if entry["data"]["deployment_id"] == deployment_id:
                    events.append((entry["data"]["day"], seq, op, entry["data"]))
            elif op in ("advisory", "amend", "withdraw"):
                events.append((_entry_day(entry), seq, op, entry["data"]))
        events.sort(key=lambda event: (event[0], event[1]))
        for day, seq, op, data in events:
            if op == "scan":
                packages = self._packages_of(data)
                key = self._scan_key(packages)
                if scans and scans[-1][1] == key:
                    key = scans[-1][1]
                scans.append((day, key, seq))
                if last_scan_day is None or day > last_scan_day:
                    last_scan_day = day
                self._refresh(deployment_id, episodes, held, packages, day, advs, by_package)
            elif op == "advisory":
                advisory_id = data["advisory_id"]
                ecosystem = data.get("ecosystem", "plain")
                advs[advisory_id] = {"advisory_id": advisory_id, "ecosystem": ecosystem,
                                     "package": data["package"], "ranges": data["ranges"],
                                     "withdrawn_day": None}
                by_package.setdefault((ecosystem, data["package"]), set()).add(advisory_id)
                self._recheck(deployment_id, episodes, held, packages, day, advs[advisory_id])
            elif op == "amend":
                if "ranges" in data:
                    advs[data["advisory_id"]]["ranges"] = data["ranges"]
                    self._recheck(deployment_id, episodes, held, packages, day, advs[data["advisory_id"]])
            else:
                advs[data["advisory_id"]]["withdrawn_day"] = day
                self._recheck(deployment_id, episodes, held, packages, day, advs[data["advisory_id"]])
        self.dep_scans[deployment_id] = scans
        self.dep_episodes[deployment_id] = episodes
        self.dep_open[deployment_id] = held
        row = self.deployments_data[deployment_id]
        row["packages"] = packages
        row["last_scan_day"] = last_scan_day

    # -- internal state mutations (no persistence, no stale check) --------
    def _m_release(self, data: dict) -> None:
        ecosystem, package = data.get("ecosystem", "plain"), data["package"]
        table = self.releases.setdefault((ecosystem, package), {})
        canonical = _version_key(ecosystem, data["version"])
        if canonical not in table:
            table[canonical] = data["version"]
            requires = data.get("requires") or []
            if requires:
                self.release_requires.setdefault((ecosystem, package), {})[canonical] = [
                    {"package": r["package"],
                     "range": {"introduced": r["range"]["introduced"],
                               "fixed": r["range"]["fixed"]}} for r in requires]
        self.highest_day = max(self.highest_day, data["day"])

    def _m_advisory(self, data: dict) -> None:
        ecosystem = data.get("ecosystem", "plain")
        day = data["published_day"]
        row = {
            "advisory_id": data["advisory_id"],
            "ecosystem": ecosystem,
            "package": data["package"],
            "ranges": [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in data["ranges"]],
            "severity": data["severity"], "likelihood": data["likelihood"],
            "published_day": day, "exploited_day": None,
            "amended_day": None, "withdrawn_day": None,
        }
        self._advisories[row["advisory_id"]] = row
        self.adv_events[row["advisory_id"]] = [(day, row["severity"])]
        self.advisories_by_package.setdefault((ecosystem, row["package"]), set()).add(row["advisory_id"])
        self._recheck_all(row, day)
        self.highest_day = max(self.highest_day, day)

    def _recheck_all(self, row: dict, day: int) -> None:
        for deployment_id in sorted(self.deployments_data):
            self._recheck(deployment_id, self.dep_episodes[deployment_id],
                          self.dep_open[deployment_id],
                          self.deployments_data[deployment_id]["packages"], day, row)

    def _m_exploited(self, data: dict) -> None:
        row = self._advisories[data["advisory_id"]]
        row["exploited_day"] = data.get("since", data["day"])
        self.highest_day = max(self.highest_day, data["day"])

    def _m_amend(self, data: dict) -> None:
        row = self._advisories[data["advisory_id"]]
        day = data["day"]
        if "severity" in data:
            row["severity"] = data["severity"]
        if "ranges" in data:
            row["ranges"] = [{"introduced": r["introduced"], "fixed": r["fixed"]}
                             for r in data["ranges"]]
        row["amended_day"] = day
        self.adv_events[row["advisory_id"]].append((day, row["severity"]))
        if "ranges" in data:
            self._recheck_all(row, day)
        self.highest_day = max(self.highest_day, day)

    def _m_withdraw(self, data: dict) -> None:
        row = self._advisories[data["advisory_id"]]
        day = data["day"]
        row["withdrawn_day"] = day
        self._recheck_all(row, day)
        self.highest_day = max(self.highest_day, day)

    def _m_scan(self, data: dict) -> None:
        deployment_id = data["deployment_id"]
        day = data["day"]
        if day < self.highest_day:
            self._resim(deployment_id)
        else:
            row = self.deployments_data[deployment_id]
            packages = self._packages_of(data)
            row["packages"] = packages
            row["last_scan_day"] = day
            scans = self.dep_scans.setdefault(deployment_id, [])
            key = self._scan_key(packages)
            if scans and scans[-1][1] == key:
                key = scans[-1][1]
            scans.append((day, key, len(self._journal) - 1))
            self._refresh(deployment_id, self.dep_episodes.setdefault(deployment_id, []),
                          self.dep_open.setdefault(deployment_id, {}), packages, day,
                          self._advisories, self.advisories_by_package)
        self.highest_day = max(self.highest_day, day)

    def _m_change(self, data: dict) -> None:
        row = self.deployments_data[data["deployment_id"]]
        if "criticality" in data:
            row["criticality"] = data["criticality"]
        if "windows" in data:
            row["windows"] = list(data["windows"])
        self.dep_changes.setdefault(data["deployment_id"], []).append(
            (data["day"], row["criticality"], tuple(row["windows"])))
        self.highest_day = max(self.highest_day, data["day"])

    def _m_token(self, data: dict) -> None:
        old_token = data["old_token"]
        new_token = data["new_token"]
        caller = {"kind": data["kind"]}
        if data["kind"] == "team":
            caller["team_id"] = data["team_id"]
            self.teams[data["team_id"]]["token"] = new_token
        self.tokens.pop(old_token, None)
        self.tokens[new_token] = caller
        self.used_tokens.add(new_token)
        self.highest_day = max(self.highest_day, data["day"])

    def _m_plan(self, data: dict) -> None:
        self.plans[data["day"]] = {
            "day": data["day"], "slots": data["slots"],
            "upgrades": [dict(u) for u in data["upgrades"]],
        }
        self.highest_day = max(self.highest_day, data["day"])

    def _m_yank(self, data: dict) -> None:
        ecosystem, package = data.get("ecosystem", "plain"), data["package"]
        canonical = _version_key(ecosystem, data["version"])
        bag = self.yanks.setdefault((ecosystem, package), {})
        bag[canonical] = {"ecosystem": ecosystem, "package": package,
                          "version": data["version"], "day": data["day"]}
        self.highest_day = max(self.highest_day, data["day"])

    def _m_freeze(self, data: dict) -> None:
        self.freezes.append({"deployment_id": data["deployment_id"],
                             "from": data["from"], "until": data["until"],
                             "day": data["day"]})
        self.highest_day = max(self.highest_day, data["day"])

    def _m_accept(self, data: dict) -> None:
        self.acceptances.setdefault((data["deployment_id"], data["advisory_id"]), []).append(
            (data["from"], data["until"]))
        self.highest_day = max(self.highest_day, data["day"])

    def _m_idem(self, data: dict) -> None:
        self.idem[(data["caller_key"], data["key"])] = {
            "path": data["record"]["path"],
            "body_hash": data["record"]["body_hash"],
            "status": data["record"]["status"],
            "body": json.loads(json.dumps(data["record"]["body"])),
        }

    _MUTATIONS = {
        "release": _m_release, "advisory": _m_advisory, "exploited": _m_exploited,
        "scan": _m_scan, "change": _m_change, "token": _m_token, "plan": _m_plan,
        "yank": _m_yank, "freeze": _m_freeze, "accept": _m_accept, "idem": _m_idem,
        "amend": _m_amend, "withdraw": _m_withdraw,
    }

    # -- common checks -----------------------------------------------------
    def _stale(self, day: int) -> None:
        if day < self.highest_day:
            raise ApiError(409, "stale_time", "stale day")

    def _scan_stale(self, day: int) -> None:
        if day < max(self.highest_day - LATE_SCAN_DAYS, self.known_floor):
            raise ApiError(409, "stale_time", "stale day")

    def _commit(self, op: str, payload: dict) -> None:
        self._apply_entry({"op": op, "data": payload})
        self._append_wal(op, {"data": payload})

    def _own_deployment(self, deployment_id: str, caller: dict | None) -> dict:
        row = self.deployments_data.get(deployment_id)
        if row is None:
            raise ApiError(404, "not_found", "unknown deployment")
        if caller is not None and caller.get("kind") == "team" \
                and caller.get("team_id") != row["team_id"]:
            raise ApiError(404, "not_found", "unknown deployment")
        return row

    # -- state-changing operations ----------------------------------------
    def add_release(self, data: dict) -> dict:
        with self._lock:
            self._stale(data["day"])
            ecosystem, package = data.get("ecosystem", "plain"), data["package"]
            canonical = _version_key(ecosystem, data["version"])
            table = self.releases.get((ecosystem, package), {})
            if canonical in table:
                raise ApiError(409, "already_released", "release already exists")
            requires = [{"package": r["package"],
                         "range": {"introduced": r["range"]["introduced"],
                                   "fixed": r["range"]["fixed"]}}
                        for r in data.get("requires", [])]
            payload = {"ecosystem": ecosystem, "package": package,
                       "version": data["version"], "day": data["day"], "requires": requires}
            self._commit("release", payload)
            return {"release": {"ecosystem": ecosystem, "package": package,
                                "version": data["version"], "day": data["day"],
                                "requires": [dict(r) for r in requires]}}

    def add_advisory(self, data: dict) -> dict:
        with self._lock:
            self._stale(data["day"])
            advisory_id = data["advisory_id"]
            ecosystem = data.get("ecosystem", "plain")
            if advisory_id in self._advisories:
                raise ApiError(409, "already_exists", "advisory already exists")
            payload = {
                "advisory_id": advisory_id, "ecosystem": ecosystem,
                "package": data["package"],
                "ranges": [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in data["ranges"]],
                "severity": data["severity"], "likelihood": data["likelihood"],
                "published_day": data["day"],
            }
            self._commit("advisory", payload)
            return {"advisory": self._advisory_view(self._advisories[advisory_id])}

    def flag_exploited(self, advisory_id: str, data: dict) -> dict:
        with self._lock:
            self._stale(data["day"])
            row = self._advisories.get(advisory_id)
            if row is None:
                raise ApiError(404, "not_found", "unknown advisory")
            if row["withdrawn_day"] is not None:
                raise ApiError(409, "withdrawn", "advisory is withdrawn")
            if row["exploited_day"] is not None:
                raise ApiError(409, "already_exploited", "advisory already exploited")
            payload = {"advisory_id": advisory_id, "day": data["day"]}
            if data.get("since") is not None:
                if data["since"] < row["published_day"]:
                    raise ApiError(409, "before_publication", "since is before publication")
                payload["since"] = data["since"]
            self._commit("exploited", payload)
            return {"advisory": self._advisory_view(self._advisories[advisory_id])}

    def amend_advisory(self, advisory_id: str, data: dict) -> dict:
        with self._lock:
            row = self._advisories.get(advisory_id)
            if row is not None and "ranges" in data:
                validate_ranges(row["ecosystem"], data["ranges"])
            self._stale(data["day"])
            if row is None:
                raise ApiError(404, "not_found", "unknown advisory")
            if row["withdrawn_day"] is not None:
                raise ApiError(409, "withdrawn", "advisory is withdrawn")
            payload = {"advisory_id": advisory_id, "day": data["day"]}
            if "ranges" in data:
                payload["ranges"] = [{"introduced": r["introduced"], "fixed": r["fixed"]}
                                     for r in data["ranges"]]
            if "severity" in data:
                payload["severity"] = data["severity"]
            self._commit("amend", payload)
            return {"advisory": self._advisory_view(self._advisories[advisory_id])}

    def withdraw_advisory(self, advisory_id: str, data: dict) -> dict:
        with self._lock:
            self._stale(data["day"])
            row = self._advisories.get(advisory_id)
            if row is None:
                raise ApiError(404, "not_found", "unknown advisory")
            if row["withdrawn_day"] is not None:
                raise ApiError(409, "withdrawn", "advisory is withdrawn")
            self._commit("withdraw", {"advisory_id": advisory_id, "day": data["day"]})
            return {"advisory": self._advisory_view(self._advisories[advisory_id])}

    def scan(self, deployment_id: str, data: dict) -> dict:
        with self._lock:
            self._scan_stale(data["day"])
            if deployment_id not in self.deployments_data:
                raise ApiError(404, "not_found", "unknown deployment")
            for item in data["packages"]:
                ecosystem, package = item.get("ecosystem", "plain"), item["package"]
                canonical = _version_key(ecosystem, item["version"])
                if canonical not in self.releases.get((ecosystem, package), {}):
                    raise ApiError(409, "unknown_release", "unknown release")
            payload = {"deployment_id": deployment_id, "day": data["day"],
                       "packages": [{"ecosystem": p.get("ecosystem", "plain"), "package": p["package"],
                                     "version": p["version"]} for p in data["packages"]]}
            self._commit("scan", payload)
            return {"deployment": self._deployment_view(self.deployments_data[deployment_id])}

    def change_deployment(self, deployment_id: str, data: dict) -> dict:
        with self._lock:
            self._stale(data["day"])
            row = self.deployments_data.get(deployment_id)
            if row is None:
                raise ApiError(404, "not_found", "unknown deployment")
            payload = {"deployment_id": deployment_id, "day": data["day"]}
            if "criticality" in data:
                payload["criticality"] = data["criticality"]
            if "windows" in data:
                payload["windows"] = list(data["windows"])
            self._commit("change", payload)
            return {"deployment": self._deployment_view(self.deployments_data[deployment_id])}

    def create_token(self, data: dict) -> dict:
        with self._lock:
            day = data["day"]
            self._stale(day)
            kind = data["kind"]
            team_id = data.get("team_id")
            if kind == "team":
                if team_id not in self.teams:
                    raise ApiError(404, "not_found", "unknown team")
                old_token = self.teams[team_id]["token"]
            else:
                old_token = None
                for tok, caller in self.tokens.items():
                    if caller.get("kind") == kind:
                        old_token = tok
                        break
            if old_token is None:
                raise ApiError(404, "not_found", "unknown token")
            new_token = data["token"]
            if new_token in self.used_tokens:
                raise ApiError(409, "token_taken", "token already taken")
            payload = {"old_token": old_token, "new_token": new_token, "kind": kind,
                       "team_id": team_id, "day": day}
            self._commit("token", payload)
            if kind == "team":
                return {"token": {"team_id": team_id, "day": day}}
            return {"token": {"role": kind, "day": day}}

    def create_yank(self, data: dict) -> dict:
        with self._lock:
            self._stale(data["day"])
            ecosystem, package = data.get("ecosystem", "plain"), data["package"]
            canonical = _version_key(ecosystem, data["version"])
            table = self.releases.get((ecosystem, package), {})
            if canonical not in table:
                raise ApiError(409, "unknown_release", "unknown release")
            if canonical in self.yanks.get((ecosystem, package), {}):
                raise ApiError(409, "already_yanked", "release already yanked")
            release_text = table[canonical]
            payload = {"ecosystem": ecosystem, "package": package,
                       "version": release_text, "day": data["day"]}
            self._commit("yank", payload)
            return {"yank": {"ecosystem": ecosystem, "package": package,
                             "version": release_text, "day": data["day"]}}

    def create_freeze(self, data: dict, caller: dict | None) -> dict:
        with self._lock:
            self._stale(data["day"])
            deployment_id = data["deployment_id"]
            self._own_deployment(deployment_id, caller)
            payload = {"deployment_id": deployment_id, "from": data["from"],
                       "until": data["until"], "day": data["day"]}
            self._commit("freeze", payload)
            return {"freeze": {"deployment_id": deployment_id, "from": data["from"],
                               "until": data["until"], "day": data["day"]}}

    def create_acceptance(self, data: dict, caller: dict | None) -> dict:
        with self._lock:
            self._stale(data["day"])
            deployment_id, advisory_id = data["deployment_id"], data["advisory_id"]
            self._own_deployment(deployment_id, caller)
            if advisory_id not in self.dep_open.get(deployment_id, {}):
                raise ApiError(409, "not_exposed", "no open exposure to the advisory")
            payload = {"deployment_id": deployment_id, "advisory_id": advisory_id,
                       "from": data["day"], "until": data["until"], "day": data["day"]}
            self._commit("accept", payload)
            return {"acceptance": {"deployment_id": deployment_id, "advisory_id": advisory_id,
                                   "from": data["day"], "until": data["until"]}}

    def create_plan(self, day: int, slots: int) -> dict:
        with self._lock:
            self._stale(day)
            if day in self.plans:
                raise ApiError(409, "already_planned", "plan already exists for the day")
            try:
                from . import planner
            except ImportError:
                import planner
            upgrades = planner.build_plan(self, day, slots)
            normalized: list[dict] = []
            for upgrade in upgrades:
                normalized.append({"deployment_id": upgrade["deployment_id"],
                                   "ecosystem": upgrade.get("ecosystem", "plain"),
                                   "package": upgrade["package"],
                                   "version": upgrade["version"]})
            payload = {"day": day, "slots": slots, "upgrades": normalized}
            self._commit("plan", payload)
            return {"plan": {"day": day, "slots": slots,
                             "upgrades": [dict(u) for u in normalized]}}

    # -- idempotency -------------------------------------------------------
    def get_idem(self, caller_key: str, key: str) -> dict | None:
        with self._lock:
            record = self.idem.get((caller_key, key))
            if record is None:
                return None
            return {"path": record["path"], "body_hash": record["body_hash"],
                    "status": record["status"],
                    "body": json.loads(json.dumps(record["body"]))}

    def put_idem(self, caller_key: str, key: str, record: dict) -> None:
        if not isinstance(caller_key, str) or not caller_key:
            raise ApiError(422, "validation_failed", "invalid caller key")
        if not isinstance(key, str) or not key:
            raise ApiError(422, "validation_failed", "invalid idempotency key")
        if not isinstance(record, dict) or set(record) != {"path", "body_hash", "status", "body"}:
            raise ApiError(422, "validation_failed", "invalid idempotency record")
        status = record["status"]
        if not _is_int(status) or status < 100 or status > 599:
            raise ApiError(422, "validation_failed", "invalid idempotency status")
        if not isinstance(record["path"], str) or not isinstance(record["body_hash"], str):
            raise ApiError(422, "validation_failed", "invalid idempotency record")
        if record["body"] is not None and not isinstance(record["body"], (dict, list)):
            raise ApiError(422, "validation_failed", "invalid idempotency body")
        clean = {"path": record["path"], "body_hash": record["body_hash"],
                 "status": status, "body": json.loads(json.dumps(record["body"]))}
        with self._lock:
            payload = {"caller_key": caller_key, "key": key, "record": clean}
            self._commit("idem", payload)
            return None


__all__ = [
    "ApiError", "Store", "FORMAT", "STAGE1_FORMAT", "STAGE2_FORMAT", "STAGE3_FORMAT",
    "ECOSYSTEMS", "version_tuple",
    "validate_id", "validate_package", "validate_ecosystem", "validate_version",
    "validate_day", "validate_criticality", "validate_windows", "validate_ranges",
    "validate_reset_body", "validate_release_body", "validate_advisory_body",
    "validate_exploited_body", "validate_amendment_body", "validate_withdrawal_body",
    "validate_acceptance_body", "validate_scan_body", "validate_change_body",
    "validate_token_body", "validate_plan_body", "validate_yank_body",
    "validate_freeze_body", "validate_requires",
]
