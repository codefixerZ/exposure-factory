"""Domain store for the stage-1 Exposure service.

Implements strict validation, the state model (teams, deployments, releases,
advisories, scans, changes, tokens, exposures, plans, idempotency records),
exposure tracking, risk summary, crash-safe persistence (snapshot + WAL) and
state transfer (export/import).

Only the Python 3.12 standard library is used.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
from typing import Any

FORMAT = "exposure-stage1-export-v1"

_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_VERSION_RE = re.compile(r"^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$")

_TOKEN_ROLES = ("feed", "scanner")


class ApiError(Exception):
    """An error that maps directly onto the HTTP error envelope."""

    def __init__(self, status: int, code: str, message: str | None = None):
        super().__init__(code)
        self.status = int(status)
        self.code = str(code)
        self.message = message or self.code

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"ApiError(status={self.status!r}, code={self.code!r}, message={self.message!r})"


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


def validate_version(value: Any) -> str:
    if not isinstance(value, str) or not _VERSION_RE.fullmatch(value):
        raise _fail("invalid version")
    return value


def version_tuple(value: str) -> tuple[int, int, int]:
    found = _VERSION_RE.fullmatch(value) if isinstance(value, str) else None
    if not found:
        raise _fail("invalid version")
    return (int(found.group(1)), int(found.group(2)), int(found.group(3)))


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


def validate_ranges(value: Any) -> list[dict]:
    if not isinstance(value, list) or len(value) < 1 or len(value) > 10:
        raise _fail("invalid ranges")
    out: list[dict] = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"introduced", "fixed"}:
            raise _fail("invalid range")
        introduced = item["introduced"]
        fixed = item["fixed"]
        if introduced is not None:
            validate_version(introduced)
        if fixed is not None:
            validate_version(fixed)
        if introduced is not None and fixed is not None:
            if not version_tuple(introduced) < version_tuple(fixed):
                raise _fail("introduced must be older than fixed")
        out.append({"introduced": introduced, "fixed": fixed})
    return out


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


def validate_release_body(body: Any) -> dict:
    body = _need_fields(body, {"package", "version", "day"})
    return {"package": validate_package(body["package"]),
            "version": validate_version(body["version"]),
            "day": validate_day(body["day"])}


def validate_advisory_body(body: Any) -> dict:
    body = _need_fields(body, {"advisory_id", "package", "ranges", "severity", "likelihood", "day"})
    severity = body["severity"]
    likelihood = body["likelihood"]
    if not _is_int(severity) or severity < 0 or severity > 100:
        raise _fail("invalid severity")
    if not _is_int(likelihood) or likelihood < 0 or likelihood > 1000:
        raise _fail("invalid likelihood")
    return {"advisory_id": validate_id(body["advisory_id"]),
            "package": validate_package(body["package"]),
            "ranges": validate_ranges(body["ranges"]),
            "severity": severity, "likelihood": likelihood,
            "day": validate_day(body["day"])}


def validate_exploited_body(body: Any) -> dict:
    body = _need_fields(body, {"day"})
    return {"day": validate_day(body["day"])}


def validate_scan_body(body: Any) -> dict:
    body = _need_fields(body, {"day", "packages"})
    day = validate_day(body["day"])
    raw = body["packages"]
    if not isinstance(raw, list):
        raise _fail("packages must be a list")
    packages: list[dict] = []
    seen: set[str] = set()
    for item in raw:
        item = _need_fields(item, {"package", "version"})
        package = validate_package(item["package"])
        version = validate_version(item["version"])
        if package in seen:
            raise _fail("duplicate package")
        seen.add(package)
        packages.append({"package": package, "version": version})
    packages.sort(key=lambda row: row["package"])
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


# ---------------------------------------------------------------------------
# Version / range helpers and fix-by bands
# ---------------------------------------------------------------------------

def _older(left: str, right: str) -> bool:
    return version_tuple(left) < version_tuple(right)


def _in_range(version: str, one: dict) -> bool:
    value = version_tuple(version)
    introduced = one.get("introduced")
    fixed = one.get("fixed")
    if introduced is not None and value < version_tuple(introduced):
        return False
    if fixed is not None and value >= version_tuple(fixed):
        return False
    return True


def _covered(version: str, ranges: list[dict]) -> bool:
    return any(_in_range(version, one) for one in ranges)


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


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

class Store:
    """Thread-safe in-memory state with snapshot + write-ahead-log persistence."""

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
        self.releases: dict[str, set[str]] = {}
        self._advisories: dict[str, dict] = {}
        self.advisories_by_package: dict[str, set[str]] = {}
        self.exposures: dict[str, dict[str, dict]] = {}
        self.plans: dict[int, dict] = {}
        self.idem: dict[tuple[str, str], dict] = {}
        self.highest_day = 0
        self._generation = secrets.token_hex(16)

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
            if isinstance(snapshot, dict) and snapshot.get("format") == FORMAT:
                try:
                    self._load_payload(snapshot)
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
        mutate(self, payload)

    # -- serialization / state transfer ------------------------------------
    def _state_payload(self) -> dict:
        deployments = []
        for deployment_id in sorted(self.deployments_data):
            row = self.deployments_data[deployment_id]
            deployments.append({
                "deployment_id": row["deployment_id"],
                "team_id": row["team_id"],
                "criticality": row["criticality"],
                "windows": list(row["windows"]),
                "packages": [[p, v] for p, v in sorted(row["packages"].items())],
                "last_scan_day": row["last_scan_day"],
            })
        tokens = [{"token": tok, "caller": dict(caller)}
                  for tok, caller in sorted(self.tokens.items())]
        releases = {package: sorted(versions)
                    for package, versions in sorted(self.releases.items())}
        advisories = []
        for advisory_id in sorted(self._advisories):
            row = self._advisories[advisory_id]
            advisories.append({
                "advisory_id": row["advisory_id"],
                "package": row["package"],
                "ranges": [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in row["ranges"]],
                "severity": row["severity"],
                "likelihood": row["likelihood"],
                "published_day": row["published_day"],
                "exploited_day": row["exploited_day"],
            })
        exposures = []
        for deployment_id in sorted(self.exposures):
            for advisory_id in sorted(self.exposures[deployment_id]):
                row = self.exposures[deployment_id][advisory_id]
                exposures.append({k: row[k] for k in
                                  ("deployment_id", "advisory_id", "package", "version",
                                   "opened_day", "fix_by")})
        plans = []
        for day in sorted(self.plans):
            row = self.plans[day]
            plans.append({"day": row["day"], "slots": row["slots"],
                          "upgrades": [dict(u) for u in row["upgrades"]]})
        idem = [{"caller_key": ck, "key": key, "record": record}
                for (ck, key), record in sorted(self.idem.items())]
        return {
            "fixture": self.fixture,
            "holdings": deployments,
            "tokens": tokens,
            "used_tokens": sorted(self.used_tokens),
            "releases": releases,
            "advisories": advisories,
            "exposures": exposures,
            "plans": plans,
            "idem": idem,
            "highest_day": self.highest_day,
        }

    def _export_document(self) -> dict:
        payload = self._state_payload()
        checksum = _canonical_hash(payload)
        return {"format": FORMAT, "checksum": checksum, "payload": payload}

    def export_state(self) -> dict:
        with self._lock:
            return self._export_document()

    def _load_payload(self, doc: dict) -> None:
        payload = doc.get("payload")
        if not isinstance(payload, dict):
            raise _fail("invalid export document")
        expected = _canonical_hash(payload)
        if not isinstance(doc.get("checksum"), str) or not hmac.compare_digest(doc["checksum"], expected):
            raise _fail("invalid export checksum")
        state = self._rebuild_from_payload(payload)
        self._swap_state(state)

    def _swap_state(self, state: dict) -> None:
        self.fixture = state["fixture"]
        self.teams = state["teams"]
        self.deployments_data = state["deployments_data"]
        self.tokens = state["tokens"]
        self.used_tokens = state["used_tokens"]
        self.releases = state["releases"]
        self._advisories = state["advisories"]
        self.advisories_by_package = state["advisories_by_package"]
        self.exposures = state["exposures"]
        self.plans = state["plans"]
        self.idem = state["idem"]
        self.highest_day = state["highest_day"]

    def _rebuild_from_payload(self, payload: dict) -> dict:
        required = {"fixture", "holdings", "tokens", "used_tokens", "releases",
                    "advisories", "exposures", "plans", "idem", "highest_day"}
        if set(payload) != required:
            raise _fail("invalid export payload")
        fixture = payload["fixture"]
        if not isinstance(fixture, dict):
            raise _fail("invalid fixture")
        normalized_fixture = validate_reset_body(fixture)
        teams = {t["team_id"]: dict(t) for t in normalized_fixture["teams"]}
        tokens: dict[str, dict] = {}
        used_tokens: set[str] = set()
        fixture_tokens = {
            normalized_fixture["feed_token"]: {"kind": "feed"},
            normalized_fixture["scanner_token"]: {"kind": "scanner"},
            normalized_fixture["ops_token"]: {"kind": "ops"},
        }
        for team in normalized_fixture["teams"]:
            fixture_tokens[team["token"]] = {"kind": "team", "team_id": team["team_id"]}
        # used_tokens from the export; every token the reset created must be listed there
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
        if not all(t in used_tokens for t in fixture_tokens):
            raise _fail("invalid used_tokens")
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
            packages: dict[str, str] = {}
            for pair in raw_packages:
                if (not isinstance(pair, list) or len(pair) != 2
                        or not isinstance(pair[0], str) or not isinstance(pair[1], str)
                        or not _PACKAGE_RE.fullmatch(pair[0]) or not _VERSION_RE.fullmatch(pair[1])):
                    raise _fail("invalid package")
                if pair[0] in packages:
                    raise _fail("duplicate package")
                packages[pair[0]] = pair[1]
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
            if row["packages"] is None:
                raise _fail("invalid deployment record")
        # highest accepted day (nested day is allowed to have risen)
        highest_day = validate_day(payload["highest_day"])
        for row in deployments_data.values():
            if row["last_scan_day"] is not None and row["last_scan_day"] > highest_day:
                raise _fail("scan day above highest accepted day")

        raw_releases = payload["releases"]
        if not isinstance(raw_releases, dict):
            raise _fail("invalid releases")
        releases: dict[str, set[str]] = {}
        for package, versions in raw_releases.items():
            if not isinstance(package, str) or not _PACKAGE_RE.fullmatch(package):
                raise _fail("invalid package")
            if not isinstance(versions, list):
                raise _fail("invalid versions")
            bag: set[str] = set()
            for version in versions:
                if not isinstance(version, str) or not _VERSION_RE.fullmatch(version):
                    raise _fail("invalid version")
                if version in bag:
                    raise _fail("duplicate version")
                bag.add(version)
            releases[package] = bag
        for row in deployments_data.values():
            for package, version in row["packages"].items():
                if version not in releases.get(package, set()):
                    raise _fail("running package was not released")

        raw_advisories = payload["advisories"]
        if not isinstance(raw_advisories, list):
            raise _fail("invalid advisories")
        advisories: dict[str, dict] = {}
        advisories_by_package: dict[str, set[str]] = {}
        for item in raw_advisories:
            if not isinstance(item, dict) or set(item) != {
                    "advisory_id", "package", "ranges", "severity", "likelihood",
                    "published_day", "exploited_day"}:
                raise _fail("invalid advisory record")
            advisory_id = validate_id(item["advisory_id"])
            if advisory_id in advisories:
                raise _fail("duplicate advisory")
            package = validate_package(item["package"])
            ranges = validate_ranges(item["ranges"])
            severity = item["severity"]
            likelihood = item["likelihood"]
            if not _is_int(severity) or severity < 0 or severity > 100:
                raise _fail("invalid severity")
            if not _is_int(likelihood) or likelihood < 0 or likelihood > 1000:
                raise _fail("invalid likelihood")
            published_day = validate_day(item["published_day"])
            exploited_day = item["exploited_day"]
            if exploited_day is not None:
                exploited_day = validate_day(exploited_day)
            if published_day > highest_day:
                raise _fail("advisory published after highest accepted day")
            if exploited_day is not None and exploited_day > highest_day:
                raise _fail("advisory exploited after highest accepted day")
            advisories[advisory_id] = {
                "advisory_id": advisory_id, "package": package, "ranges": ranges,
                "severity": severity, "likelihood": likelihood,
                "published_day": published_day, "exploited_day": exploited_day,
            }
            advisories_by_package.setdefault(package, set()).add(advisory_id)

        raw_exposures = payload["exposures"]
        if not isinstance(raw_exposures, list):
            raise _fail("invalid exposures")
        exposures: dict[str, dict[str, dict]] = {}
        for item in raw_exposures:
            if not isinstance(item, dict) or set(item) != {
                    "deployment_id", "advisory_id", "package", "version",
                    "opened_day", "fix_by"}:
                raise _fail("invalid exposure record")
            deployment_id = validate_id(item["deployment_id"])
            advisory_id = validate_id(item["advisory_id"])
            if advisory_id in exposures.get(deployment_id, {}):
                raise _fail("duplicate exposure")
            if deployment_id not in deployments_data or advisory_id not in advisories:
                raise _fail("invalid exposure reference")
            package = validate_package(item["package"])
            version = validate_version(item["version"])
            opened_day = validate_day(item["opened_day"])
            if opened_day > highest_day:
                raise _fail("exposure opened after highest accepted day")
            fix_by = validate_day(item["fix_by"])
            advisory = advisories[advisory_id]
            if advisory["package"] != package:
                raise _fail("exposure advisory package mismatch")
            if not _covered(version, advisory["ranges"]):
                raise _fail("exposure is not holding")
            if deployments_data[deployment_id]["packages"].get(package) != version:
                raise _fail("exposure does not match what runs")
            if fix_by != opened_day + _fix_by_offset(advisory["severity"]):
                raise _fail("invalid fix_by")
            exposures.setdefault(deployment_id, {})[advisory_id] = {
                "deployment_id": deployment_id, "advisory_id": advisory_id,
                "package": package, "version": version,
                "opened_day": opened_day, "fix_by": fix_by,
            }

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
            if not isinstance(raw_upgrades, list) or len(raw_upgrades) > slots:
                raise _fail("invalid upgrades")
            upgrades: list[dict] = []
            seen_pairs: set[tuple[str, str]] = set()
            for upgrade in raw_upgrades:
                if not isinstance(upgrade, dict) or set(upgrade) != {
                        "deployment_id", "package", "version"}:
                    raise _fail("invalid upgrade")
                deployment_id = validate_id(upgrade["deployment_id"])
                package = validate_package(upgrade["package"])
                version = validate_version(upgrade["version"])
                if (deployment_id, package) in seen_pairs:
                    raise _fail("duplicate upgrade")
                seen_pairs.add((deployment_id, package))
                upgrades.append({"deployment_id": deployment_id,
                                 "package": package, "version": version})
            plans[day] = {"day": day, "slots": slots, "upgrades": upgrades}

        raw_idem = payload["idem"]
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

        return {"fixture": normalized_fixture, "teams": teams,
                "deployments_data": deployments_data, "tokens": tokens,
                "used_tokens": used_tokens, "releases": releases,
                "advisories": advisories, "advisories_by_package": advisories_by_package,
                "exposures": exposures, "plans": plans, "idem": idem,
                "highest_day": highest_day}

    def import_state(self, doc: Any) -> None:
        with self._lock:
            if not isinstance(doc, dict) or set(doc) != {"format", "checksum", "payload"}:
                raise _fail("invalid export document")
            if doc.get("format") != FORMAT:
                raise _fail("invalid export document")
            try:
                self._load_payload(doc)
            except ApiError:
                raise
            except Exception:
                raise _fail("invalid export document") from None
            self._generation = secrets.token_hex(16)
            self._wal_seq = 0
            self._write_snapshot()
            self._truncate_wal()

    # -- reset -------------------------------------------------------------
    def reset(self, body: Any) -> None:
        with self._lock:
            normalized = validate_reset_body(body)
            state = self._empty_state_for_fixture(normalized)
            self._swap_state(state)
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
                "advisories": {}, "advisories_by_package": {}, "exposures": {},
                "plans": {}, "idem": {}, "highest_day": 0}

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
        return {
            "deployment_id": row["deployment_id"],
            "team_id": row["team_id"],
            "criticality": row["criticality"],
            "windows": list(row["windows"]),
            "packages": [{"package": p, "version": v}
                         for p, v in sorted(row["packages"].items())],
            "last_scan_day": row["last_scan_day"],
        }

    def get_deployment(self, deployment_id: str, caller: dict | None) -> dict:
        with self._lock:
            row = self.deployments_data.get(deployment_id)
            if row is None:
                raise ApiError(404, "not_found", "unknown deployment")
            if caller is not None and caller.get("kind") == "team" \
                    and caller.get("team_id") != row["team_id"]:
                raise ApiError(404, "not_found", "unknown deployment")
            return self._deployment_view(row)

    def _advisory_view(self, row: dict) -> dict:
        return {
            "advisory_id": row["advisory_id"],
            "package": row["package"],
            "ranges": [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in row["ranges"]],
            "severity": row["severity"],
            "likelihood": row["likelihood"],
            "published_day": row["published_day"],
            "exploited_day": row["exploited_day"],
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
        return self._advisories

    def released_versions(self, package: str) -> list[str]:
        with self._lock:
            versions = self.releases.get(package, set())
            return sorted(versions, key=version_tuple)

    def version_older(self, left: str, right: str) -> bool:
        return version_tuple(left) < version_tuple(right)

    def covered(self, version: str, ranges: list[dict]) -> bool:
        return _covered(version, ranges)

    def open_exposure_rows(self) -> list[dict]:
        with self._lock:
            return [self._exposure_view(key, row) for key, row in self._open_items()]

    def windowed(self, deployment_id: str, day: int) -> bool:
        row = self.deployments_data.get(deployment_id)
        if row is None:
            return False
        return (day % 7) in row["windows"]

    def exposure_weight(self, exposure_row: dict, day: int) -> int:
        with self._lock:
            deployment = self.deployments_data.get(exposure_row["deployment_id"])
            advisory = self._advisories.get(exposure_row["advisory_id"])
            if deployment is None or advisory is None:
                return 0
            criticality = deployment["criticality"]
            severity = advisory["severity"]
            weight = criticality * severity
            exploited_day = advisory.get("exploited_day")
            if exploited_day is not None and exploited_day <= day:
                weight *= 10
            fix_by = exposure_row.get("fix_by")
            if fix_by is not None and day > fix_by:
                weight *= 5
            return weight

    def deployment_packages(self, deployment_id: str) -> dict[str, str]:
        with self._lock:
            row = self.deployments_data.get(deployment_id)
            return dict(row["packages"]) if row is not None else {}

    # -- exposure bookkeeping ----------------------------------------------
    def _open_items(self):
        for deployment_id in sorted(self.exposures):
            for advisory_id in sorted(self.exposures[deployment_id]):
                yield (deployment_id, advisory_id), self.exposures[deployment_id][advisory_id]

    def _exposure_view(self, key: tuple[str, str], row: dict) -> dict:
        advisory = self._advisories.get(row["advisory_id"])
        exploited = advisory is not None and advisory.get("exploited_day") is not None
        return {
            "deployment_id": row["deployment_id"],
            "advisory_id": row["advisory_id"],
            "package": row["package"],
            "version": row["version"],
            "opened_day": row["opened_day"],
            "fix_by": row["fix_by"],
            "exploited": exploited,
            "overdue": self.highest_day > row["fix_by"],
        }

    def list_exposures(self, caller: dict | None, deployment_id: str | None = None,
                       limit: int = 100, after: str | None = None) -> dict:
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
            rows: list[dict] = []
            for key, row in self._open_items():
                dep_id, adv_id = key
                if deployment_id is not None and dep_id != deployment_id:
                    continue
                if team_id is not None and self.deployments_data[dep_id]["team_id"] != team_id:
                    continue
                if after is not None and (dep_id, adv_id) <= after_key:
                    continue
                rows.append(self._exposure_view(key, row))
            page = rows[:limit]
            return {"exposures": page, "has_more": len(rows) > limit}

    def summary(self) -> dict:
        with self._lock:
            day = self.highest_day
            open_count = 0
            overdue = 0
            exploited_open = 0
            risk = 0
            for key, row in self._open_items():
                open_count += 1
                view = self._exposure_view(key, row)
                if view["overdue"]:
                    overdue += 1
                if view["exploited"]:
                    exploited_open += 1
                risk += self.exposure_weight(view, day)
            return {"day": day, "open_exposures": open_count, "overdue": overdue,
                    "exploited_open": exploited_open, "risk": risk}

    # -- internal state mutations (no persistence, no stale check) --------
    def _m_release(self, data: dict) -> None:
        package, version = data["package"], data["version"]
        self.releases.setdefault(package, set()).add(version)
        self.highest_day = max(self.highest_day, data["day"])

    def _m_advisory(self, data: dict) -> None:
        row = {
            "advisory_id": data["advisory_id"], "package": data["package"],
            "ranges": [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in data["ranges"]],
            "severity": data["severity"], "likelihood": data["likelihood"],
            "published_day": data["published_day"], "exploited_day": None,
        }
        self._advisories[row["advisory_id"]] = row
        self.advisories_by_package.setdefault(row["package"], set()).add(row["advisory_id"])
        day = data["published_day"]
        for deployment_id in sorted(self.deployments_data):
            packages = self.deployments_data[deployment_id]["packages"]
            version = packages.get(row["package"])
            if version is None:
                continue
            if _covered(version, row["ranges"]):
                held = self.exposures.setdefault(deployment_id, {})
                if row["advisory_id"] not in held:
                    held[row["advisory_id"]] = {
                        "deployment_id": deployment_id, "advisory_id": row["advisory_id"],
                        "package": row["package"], "version": version,
                        "opened_day": day,
                        "fix_by": day + _fix_by_offset(row["severity"]),
                    }
        self.highest_day = max(self.highest_day, day)

    def _m_exploited(self, data: dict) -> None:
        row = self._advisories[data["advisory_id"]]
        row["exploited_day"] = data["day"]
        self.highest_day = max(self.highest_day, data["day"])

    def _m_scan(self, data: dict) -> None:
        deployment_id = data["deployment_id"]
        day = data["day"]
        row = self.deployments_data[deployment_id]
        row["packages"] = {p["package"]: p["version"] for p in data["packages"]}
        row["last_scan_day"] = day
        self._refresh_exposures_for(deployment_id, day)
        self.highest_day = max(self.highest_day, day)

    def _refresh_exposures_for(self, deployment_id: str, day: int) -> None:
        packages = self.deployments_data[deployment_id]["packages"]
        held = self.exposures.get(deployment_id, {})
        for advisory_id in list(held):
            advisory = self._advisories[advisory_id]
            version = packages.get(advisory["package"])
            if version is not None and _covered(version, advisory["ranges"]):
                held[advisory_id]["version"] = version
            else:
                del held[advisory_id]
        for package, version in packages.items():
            for advisory_id in self.advisories_by_package.get(package, ()):
                if advisory_id in held:
                    continue
                advisory = self._advisories[advisory_id]
                if _covered(version, advisory["ranges"]):
                    held[advisory_id] = {
                        "deployment_id": deployment_id, "advisory_id": advisory_id,
                        "package": package, "version": version,
                        "opened_day": day,
                        "fix_by": day + _fix_by_offset(advisory["severity"]),
                    }
        if held:
            self.exposures[deployment_id] = held

    def _m_change(self, data: dict) -> None:
        row = self.deployments_data[data["deployment_id"]]
        if "criticality" in data:
            row["criticality"] = data["criticality"]
        if "windows" in data:
            row["windows"] = list(data["windows"])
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
        "idem": _m_idem,
    }

    # -- common checks -----------------------------------------------------
    def _stale(self, day: int) -> None:
        if day < self.highest_day:
            raise ApiError(409, "stale_time", "stale day")

    def _commit(self, op: str, payload: dict) -> None:
        self._apply_entry({"op": op, "data": payload})
        self._append_wal(op, {"data": payload})

    # -- state-changing operations ----------------------------------------
    def add_release(self, data: dict) -> dict:
        with self._lock:
            self._stale(data["day"])
            package, version = data["package"], data["version"]
            if version in self.releases.get(package, set()):
                raise ApiError(409, "already_released", "release already exists")
            payload = {"package": package, "version": version, "day": data["day"]}
            self._commit("release", payload)
            return {"release": {"package": package, "version": version, "day": data["day"]}}

    def add_advisory(self, data: dict) -> dict:
        with self._lock:
            self._stale(data["day"])
            advisory_id = data["advisory_id"]
            if advisory_id in self._advisories:
                raise ApiError(409, "already_exists", "advisory already exists")
            payload = {
                "advisory_id": advisory_id, "package": data["package"],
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
            if row["exploited_day"] is not None:
                raise ApiError(409, "already_exploited", "advisory already exploited")
            self._commit("exploited", {"advisory_id": advisory_id, "day": data["day"]})
            return {"advisory": self._advisory_view(self._advisories[advisory_id])}

    def scan(self, deployment_id: str, data: dict) -> dict:
        with self._lock:
            self._stale(data["day"])
            row = self.deployments_data.get(deployment_id)
            if row is None:
                raise ApiError(404, "not_found", "unknown deployment")
            for item in data["packages"]:
                if item["version"] not in self.releases.get(item["package"], set()):
                    raise ApiError(409, "unknown_release", "unknown release")
            payload = {"deployment_id": deployment_id, "day": data["day"],
                       "packages": [{"package": p["package"], "version": p["version"]}
                                    for p in data["packages"]]}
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
    "ApiError", "Store", "FORMAT", "version_tuple",
    "validate_id", "validate_package", "validate_version", "validate_day",
    "validate_criticality", "validate_windows", "validate_ranges",
    "validate_reset_body", "validate_release_body", "validate_advisory_body",
    "validate_exploited_body", "validate_scan_body", "validate_change_body",
    "validate_token_body", "validate_plan_body",
]
