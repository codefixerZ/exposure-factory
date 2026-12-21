"""Patch planner for the stage-4 Exposure service.

The planner is a read-only function over the Store helpers described in
``factory/work/stage-2/decisions.md`` and ``factory/work/stage-3/decisions.md``.
``EXPOSURE_PLANNER`` selects the policy: ``reference`` is the starting policy of
stage-1 section 14 with the stage-3 change (rule 3 with requirements, sets of
upgrades of one deployment), and ``improved`` is the candidate policy measured
under ``factory/work/stage-4/win-rule.md``.
"""
from __future__ import annotations

import functools
import gc
import itertools
import importlib.util
import logging
import os
import pathlib
import time
from typing import Any

try:
    from . import versions as _versions
except ImportError:
    try:
        import versions as _versions
    except ImportError:
        _versions_path = pathlib.Path(__file__).resolve().parent / "versions.py"
        if _versions_path.exists():
            _spec = importlib.util.spec_from_file_location("stage3_versions", _versions_path)
            _versions = importlib.util.module_from_spec(_spec)
            _spec.loader.exec_module(_versions)
        else:
            _versions = None

logger = logging.getLogger(__name__)

POLICIES = ("reference", "improved")
DEFAULT_POLICY = "improved"

Key = tuple  # (ecosystem, package)
_PLAN_IDS = itertools.count()
CAP_HITS = [0]
SEARCH_NODE_CAP = 60000
BUNDLE_BUDGET = 0.1


def _policy(policy: str | None = None) -> str:
    value = policy if policy is not None else os.environ.get("EXPOSURE_PLANNER", DEFAULT_POLICY)
    value = (value or "").strip().lower()
    return value if value in POLICIES else DEFAULT_POLICY


@functools.lru_cache(maxsize=65536)
def _version_key(ecosystem: str, version: str) -> Any:
    if _versions is not None:
        return _versions.parse_version(ecosystem, version)
    return version


def slot_cost(upgrades: list[dict]) -> int:
    """Count slots taken by ``upgrades`` under stage-2 Plans rules (R47-R52)."""
    grouped: set[tuple[str, str, Any]] = set()
    plain_count = 0
    for upgrade in upgrades:
        ecosystem = upgrade.get("ecosystem", "plain")
        if ecosystem == "plain":
            plain_count += 1
        else:
            grouped.add((ecosystem, upgrade["package"],
                         _version_key(ecosystem, upgrade["version"])))
    return plain_count + len(grouped)


def _mapping(value: Any) -> dict:
    return value() if callable(value) else value


class _Ctx:
    """Cached read-only view of the store for one planning call."""

    def __init__(self, store, day: int, slots: int):
        self.store = store
        self.day = day
        self.slots = slots
        self.t0 = time.monotonic()
        self.deadline: float | None = None
        self.timed_out = False
        self.deployments = _mapping(store.deployments) or {}
        self.advisories = _mapping(store.advisories) or {}
        self._eligible: dict[str, bool] = {}
        self._running: dict[str, dict[Key, str]] = {}
        self._released: dict[Key, tuple[list[str], list[Any]]] = {}
        self._requires: dict[tuple, tuple] = {}
        self._covers: dict[tuple, bool] = {}
        self._has_requires = hasattr(store, "requires_of")
        self._rev: dict[str, dict] = {}
        self._sets: dict[tuple, Any] = {}
        self._failed: set = set()
        self._distinct: dict[tuple, list[str]] = {}
        self._named: dict[str, dict] = {}

    def eligible(self, dep: str) -> bool:
        if dep not in self._eligible:
            if dep not in self.deployments:
                self._eligible[dep] = False
            elif hasattr(self.store, "eligible"):
                self._eligible[dep] = bool(self.store.eligible(dep, self.day))
            else:
                windowed = bool(self.store.windowed(dep, self.day))
                frozen = bool(self.store.is_frozen(dep, self.day)) \
                    if hasattr(self.store, "is_frozen") else False
                self._eligible[dep] = windowed and not frozen
        return self._eligible[dep]

    def running(self, dep: str) -> dict[Key, str]:
        if dep not in self._running:
            value = self.store.deployment_packages(dep)
            out: dict[Key, str] = {}
            if isinstance(value, dict):
                for key, version in value.items():
                    if isinstance(key, tuple) and len(key) == 2:
                        out[(key[0], key[1])] = version
                    elif isinstance(key, str):
                        out[("plain", key)] = version
            else:
                for row in value or []:
                    if isinstance(row, dict) and "package" in row and "version" in row:
                        out[(row.get("ecosystem", "plain"), row["package"])] = row["version"]
            self._running[dep] = out
        return self._running[dep]

    def released(self, key: Key) -> tuple[list[str], list[Any]]:
        if key not in self._released:
            eco, pkg = key
            versions = list(self.store.released_versions(eco, pkg) or [])
            if len(versions) > 1:
                try:
                    versions = sorted(versions, key=lambda v: _version_key(eco, v))
                except Exception:
                    def compare(left: str, right: str) -> int:
                        if self.store.version_older(eco, left, right):
                            return -1
                        if self.store.version_older(eco, right, left):
                            return 1
                        return 0
                    versions = sorted(versions, key=functools.cmp_to_key(compare))
            self._released[key] = (versions, [_version_key(eco, v) for v in versions])
        return self._released[key]

    def older(self, eco: str, left: str, right: str) -> bool:
        return _version_key(eco, left) < _version_key(eco, right)

    def newer_versions(self, key: Key, running: str) -> list[str]:
        versions, keys = self.released(key)
        run_key = _version_key(key[0], running)
        return [v for v, k in zip(versions, keys) if run_key < k]

    def requires(self, eco: str, pkg: str, version: str) -> tuple:
        if not self._has_requires:
            return ()
        cache_key = (eco, pkg, _version_key(eco, version))
        found = self._requires.get(cache_key)
        if found is None:
            rows = self.store.requires_of(eco, pkg, version) or []
            found = tuple((row["package"], row["range"]) for row in rows)
            self._requires[cache_key] = found
        return found

    def covers(self, eco: str, version: str, rng: dict) -> bool:
        cache_key = (eco, version, rng.get("introduced"), rng.get("fixed"))
        found = self._covers.get(cache_key)
        if found is None:
            found = bool(self.store.covered(eco, version, [rng]))
            self._covers[cache_key] = found
        return found

    def in_ranges(self, eco: str, version: str, advisory_id: str, ranges: list) -> bool:
        cache_key = (eco, version, advisory_id)
        found = self._covers.get(cache_key)
        if found is None:
            found = bool(self.store.covered(eco, version, ranges))
            self._covers[cache_key] = found
        return found

    def _holders(self, dep: str) -> dict[Key, list[tuple[Key, dict]]]:
        """Running packages' requirements, indexed by the package they name."""
        if dep not in self._rev:
            rev: dict[Key, list[tuple[Key, dict]]] = {}
            for key, version in self.running(dep).items():
                for name, rng in self.requires(key[0], key[1], version):
                    rev.setdefault((key[0], name), []).append((key, rng))
            self._rev[dep] = rev
        return self._rev[dep]

    def _ranges_naming(self, dep: str) -> dict[Key, set]:
        """Every range any release of a package ``dep`` runs (now or newer) puts on a package."""
        if dep not in self._named:
            named: dict[Key, set] = {}
            for key, version in self.running(dep).items():
                for newer_version in [version] + self.newer_versions(key, version):
                    for name, rng in self.requires(key[0], key[1], newer_version):
                        named.setdefault((key[0], name), set()).add(
                            (rng.get("introduced"), rng.get("fixed")))
            self._named[dep] = named
        return self._named[dep]

    def distinct_versions(self, dep: str, key: Key) -> list[list[str]]:
        """Newer releases of ``key`` for ``dep`` in classes (oldest first) of versions that
        behave alike under requirements: the same requirements of their own and the same
        standing against every range that names the package."""
        running = self.running(dep)[key]
        cache_key = (dep, key, _version_key(key[0], running))
        if cache_key not in self._distinct:
            named = sorted(self._ranges_naming(dep).get(key, ()),
                           key=lambda item: (str(item[0]), str(item[1])))
            seen: dict = {}
            out: list[list[str]] = []
            for version in self.newer_versions(key, running):
                signature = (
                    tuple((name, rng.get("introduced"), rng.get("fixed"))
                          for name, rng in self.requires(key[0], key[1], version)),
                    tuple(self.covers(key[0], version, {"introduced": a, "fixed": b})
                          for a, b in named))
                if signature not in seen:
                    seen[signature] = []
                    out.append(seen[signature])
                seen[signature].append(version)
            self._distinct[cache_key] = out
        return self._distinct[cache_key]

    def broken_all(self, dep: str, moves: dict[Key, str], stop_at_first: bool = False) -> list:
        """Requirements on or of a moved package that fail after ``moves``."""
        running = self.running(dep)
        found = []
        for key, version in moves.items():
            eco = key[0]
            for name, rng in self.requires(eco, key[1], version):
                other = (eco, name)
                have = moves.get(other, running.get(other))
                if have is None or not self.covers(eco, have, rng):
                    found.append((key, other, rng))
                    if stop_at_first:
                        return found
        rev = self._holders(dep)
        for other in moves:
            for holder, rng in rev.get(other, ()):
                if holder in moves:
                    continue
                if not self.covers(other[0], moves[other], rng):
                    found.append((holder, other, rng))
                    if stop_at_first:
                        return found
        return found

    def broken(self, dep: str, moves: dict[Key, str]) -> tuple | None:
        """First requirement on or of a moved package that fails after ``moves``."""
        found = self.broken_all(dep, moves, True)
        return found[0] if found else None


class _Plan:
    """A plan under construction: upgrades by deployment, with slot accounting."""

    def __init__(self, ctx: _Ctx):
        self.ctx = ctx
        self.moves: dict[str, dict[Key, str]] = {}
        self.upgrades: list[dict] = []
        self.plain = 0
        self.groups: set[tuple] = set()
        self.version = 0
        self.uid = next(_PLAN_IDS)

    @property
    def cost(self) -> int:
        return self.plain + len(self.groups)

    def has(self, dep: str, key: Key) -> bool:
        return key in self.moves.get(dep, ())

    def extra_cost(self, new: dict[Key, str]) -> int:
        plain = 0
        groups: set[tuple] = set()
        for key, version in new.items():
            if key[0] == "plain":
                plain += 1
            else:
                group = (key[0], key[1], _version_key(key[0], version))
                if group not in self.groups:
                    groups.add(group)
        return plain + len(groups)

    def can_add(self, dep: str, new: dict[Key, str]) -> bool:
        ctx = self.ctx
        done = self.moves.get(dep, {})
        running = ctx.running(dep)
        for key, version in new.items():
            if key in done or key not in running:
                return False
            if not ctx.older(key[0], running[key], version):
                return False
        if self.cost + self.extra_cost(new) > ctx.slots:
            return False
        return ctx.broken(dep, {**done, **new}) is None

    def add(self, dep: str, new: dict[Key, str]) -> None:
        moved = self.moves.setdefault(dep, {})
        self.version += 1
        for key, version in sorted(new.items()):
            if key[0] == "plain":
                self.plain += 1
            else:
                self.groups.add((key[0], key[1], _version_key(key[0], version)))
            moved[key] = version
            self.upgrades.append({"deployment_id": dep, "ecosystem": key[0],
                                  "package": key[1], "version": version})

    def try_add(self, dep: str, new: dict[Key, str]) -> bool:
        if self.can_add(dep, new):
            self.add(dep, new)
            return True
        return False


def find_set(ctx: _Ctx, plan: _Plan, dep: str, key: Key, targets: list[str],
             first: bool = False) -> dict[Key, str] | None:
    """A set of upgrades of ``dep`` that moves ``key`` to one of ``targets``, joins ``plan``
    under rule 3, and fits the slots. Fewest upgrades unless ``first``; among those, the
    fewest new slots. ``None`` when no such set exists (exhaustive)."""
    done = plan.moves.get(dep, {})
    running = ctx.running(dep)
    if key in done or key not in running:
        return None
    fail_key = (dep, key, tuple(targets), tuple(sorted(done.items())))
    if fail_key in ctx._failed:
        return None
    cache_key = (plan.uid, plan.version, dep, key, tuple(targets))
    cached = ctx._sets.get(cache_key)
    if cached is not None and (first or cached[1]):
        return cached[0]
    found, exhaustive = _search_set(ctx, plan, dep, key, targets, first, done, running)
    if found is None and exhaustive:
        ctx._failed.add(fail_key)
    if found is not None or exhaustive:
        ctx._sets[cache_key] = (found, not first)
    return found


def _search_set(ctx, plan, dep, key, targets, first, done, running):
    if not first:
        any_set, exhaustive = _search_set(ctx, plan, dep, key, targets, True, done, running)
        if any_set is None:
            return None, exhaustive
        return _search_set_minimal(ctx, plan, dep, key, targets, done, running, len(any_set))
    return _search_core(ctx, plan, dep, key, targets, True, done, running, 1 << 30)


def _search_set_minimal(ctx, plan, dep, key, targets, done, running, size):
    for limit in range(1, size + 1):
        found, exhaustive = _search_core(ctx, plan, dep, key, targets, False, done, running, limit)
        if found is not None or not exhaustive:
            return found, exhaustive
    return None, True


def _search_core(ctx, plan, dep, key, targets, first, done, running, limit):
    remaining = ctx.slots - plan.cost
    newer_cache: dict[Key, list[str]] = {}

    def newer(other: Key) -> list[str]:
        if other not in newer_cache:
            if other in done or other not in running:
                newer_cache[other] = []
            else:
                picked: list[str] = []
                for members in ctx.distinct_versions(dep, other):
                    picked.append(members[0])
                    if other[0] != "plain":
                        picked.extend(v for v in members[1:] if (
                            other[0], other[1], _version_key(other[0], v)) in plan.groups)
                newer_cache[other] = picked
        return newer_cache[other]

    nodes = [0]
    while True:
        seen: set = set()
        hit = [False]
        best: list = [None]

        def dfs(chosen: dict[Key, str]) -> bool:
            frozen = frozenset(chosen.items())
            if frozen in seen:
                return False
            seen.add(frozen)
            nodes[0] += 1
            if nodes[0] > SEARCH_NODE_CAP:
                return False
            if (nodes[0] & 31) == 0 and ctx.deadline is not None \
                    and time.monotonic() > ctx.deadline:
                nodes[0] = SEARCH_NODE_CAP + 1
                ctx.timed_out = True
                return False
            extra = plan.extra_cost(chosen)
            if extra > remaining:
                return False
            problems = ctx.broken_all(dep, {**done, **chosen})
            if not problems:
                if best[0] is None or extra < best[0][0]:
                    best[0] = (extra, dict(chosen))
                return first or extra == 0
            if len(chosen) >= limit:
                hit[0] = True
                return False
            options = None
            for holder, other, rng in problems:
                found = [(other, v) for v in newer(other)
                         if other not in chosen and ctx.covers(other[0], v, rng)]
                found += [(holder, v) for v in newer(holder) if holder not in chosen]
                if not found:
                    return False
                if options is None or len(found) < len(options):
                    options = found
            for package, version in options:
                chosen[package] = version
                stop = dfs(chosen)
                del chosen[package]
                if stop:
                    return True
            return False

        for version in targets:
            if dfs({key: version}):
                break
        if best[0] is not None:
            return best[0][1], True
        if nodes[0] > SEARCH_NODE_CAP:
            if ctx.timed_out:
                ctx.timed_out = False
            else:
                CAP_HITS[0] += 1
                logger.warning("planner set search hit its node cap on %s", dep)
            return None, False
        return None, True


class _Exposure:
    __slots__ = ("dep", "advisory", "key", "running", "ranges", "closers", "weight", "row")

    def __init__(self, dep, advisory, key, running, ranges, closers, weight, row):
        self.dep = dep
        self.advisory = advisory
        self.key = key
        self.running = running
        self.ranges = ranges
        self.closers = closers
        self.weight = weight
        self.row = row


def _exposures(ctx: _Ctx) -> list[_Exposure]:
    """Open, not accepted exposures on eligible deployments that some released newer version closes."""
    found = []
    closer_cache: dict[tuple, list[str]] = {}
    for row in ctx.store.open_exposure_rows() or []:
        dep = row.get("deployment_id")
        package = row.get("package")
        advisory_id = row.get("advisory_id")
        if package is None or dep not in ctx.deployments or not ctx.eligible(dep):
            continue
        if ctx.store.accepted_on(dep, advisory_id, ctx.day):
            continue
        key = (row.get("ecosystem", "plain"), package)
        running = ctx.running(dep).get(key)
        if running is None:
            running = row.get("version")
        advisory = ctx.advisories.get(advisory_id)
        if running is None or advisory is None:
            continue
        ranges = advisory.get("ranges", row.get("ranges", []))
        cache_key = (key, _version_key(key[0], running), advisory_id)
        closers = closer_cache.get(cache_key)
        if closers is None:
            closers = [v for v in ctx.newer_versions(key, running)
                       if not ctx.in_ranges(key[0], v, advisory_id, ranges)]
            closer_cache[cache_key] = closers
        if not closers:
            continue
        found.append(_Exposure(dep, advisory_id, key, running, ranges, closers,
                               ctx.store.exposure_weight(row, ctx.day), row))
    found.sort(key=lambda e: (-e.weight, e.dep, e.advisory))
    return found


def _complete(ctx: _Ctx, plan: _Plan, exposures: list[_Exposure], pick) -> None:
    """Walk the list adding single upgrades while a walk adds any; when a walk adds
    nothing, add the smallest set closing the first closable exposure and walk again;
    stop when none is left or the slots are taken. ``pick(plan, exposure)`` returns the
    version to move to, or None."""
    passed: dict[int, tuple] = {}
    while True:
        added = False
        full = plan.cost >= ctx.slots
        shared = {(group[0], group[1]) for group in plan.groups} if full else None
        if full and not shared:
            return
        for index, exposure in enumerate(exposures):
            if plan.has(exposure.dep, exposure.key):
                continue
            if full and exposure.key not in shared:
                continue
            tag = (plan.cost, len(plan.groups), len(plan.moves.get(exposure.dep, ())))
            if passed.get(index) == tag:
                continue
            version = pick(plan, exposure)
            if version is None:
                passed[index] = tag
            else:
                plan.add(exposure.dep, {exposure.key: version})
                added = True
        if added:
            continue
        for exposure in exposures:
            if plan.has(exposure.dep, exposure.key):
                continue
            if full and exposure.key not in shared:
                continue
            chosen = find_set(ctx, plan, exposure.dep, exposure.key, exposure.closers)
            if chosen is not None:
                plan.add(exposure.dep, chosen)
                break
        else:
            return


def _reference_pick(plan: _Plan, exposure: _Exposure) -> str | None:
    for version in exposure.closers:
        if plan.can_add(exposure.dep, {exposure.key: version}):
            return version
    return None


def _reference_plan(store, day: int, slots: int) -> list[dict]:
    """Stage-1 section 14 with the stage-3 change (A starting policy)."""
    if slots <= 0:
        return []
    ctx = _Ctx(store, day, slots)
    plan = _Plan(ctx)
    _complete(ctx, plan, _exposures(ctx), _reference_pick)
    return plan.upgrades


def _fix_by_offset(severity: int) -> int:
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    if severity >= 40:
        return 90
    return 180


def _next_eligible_gap(ctx: _Ctx, dep: str, max_horizon: int = 21) -> int:
    """Days until ``dep`` is next eligible after the plan's day (capped)."""
    store = ctx.store
    for gap in range(1, max_horizon + 1):
        day = ctx.day + gap
        if hasattr(store, "eligible"):
            ok = bool(store.eligible(dep, day))
        else:
            ok = bool(store.windowed(dep, day)) and not (
                hasattr(store, "is_frozen") and store.is_frozen(dep, day))
        if ok:
            return gap
    return max_horizon


def _exposure_horizon_value(criticality: int, severity: int, exploited: bool,
                            likelihood: int, fix_by: int, day: int, gap: int,
                            exploit_alpha: float = 0.25) -> float:
    """Expected loss of one exposure over ``[day, day + gap)``."""
    base = float(criticality * severity)
    if exploited:
        exp_mult = 10.0
    else:
        exp_mult = 1.0 + exploit_alpha * (likelihood / 1000.0) * 9.0
    unit = base * exp_mult
    if day > fix_by:
        return unit * 5.0 * gap
    end_day = day + gap - 1
    if end_day <= fix_by:
        return unit * gap
    normal_days = fix_by - day + 1
    overdue_days = gap - normal_days
    return unit * (normal_days + 5.0 * overdue_days)


def _improved_plan(store, day: int, slots: int) -> list[dict]:
    """Value-per-slot greedy over single upgrades, shared-slot upgrades and bundles.

    Each candidate action is a package moved to one version on many deployments (one
    slot) or a bundle: the smallest legal set of upgrades that lets a blocked upgrade
    through, shared by every deployment that needs the same set. Exposures are valued
    over the days until the deployment's next window. Leftover slots first close any
    remaining closable exposure (rule 4) and then go to preventive upgrades.
    """
    if slots <= 0:
        return []
    ctx = _Ctx(store, day, slots)
    plan = _Plan(ctx)
    exposures = _exposures(ctx)
    if not exposures:
        return []

    dep_gap: dict[str, int] = {}
    dep_crit: dict[str, int] = {}
    by_dep_key: dict[tuple, list[tuple[_Exposure, float]]] = {}
    for exposure in exposures:
        dep = exposure.dep
        if dep not in dep_gap:
            dep_gap[dep] = _next_eligible_gap(ctx, dep)
            dep_crit[dep] = int(ctx.deployments[dep].get("criticality", 1))
        advisory = ctx.advisories[exposure.advisory]
        exploited_day = advisory.get("exploited_day")
        value = _exposure_horizon_value(
            dep_crit[dep], int(advisory.get("severity", 0)),
            exploited_day is not None and exploited_day <= day,
            int(advisory.get("likelihood", 0)), exposure.row.get("fix_by", 10**9),
            day, dep_gap[dep])
        by_dep_key.setdefault((dep, exposure.key), []).append((exposure, value))

    pkg_advisories: dict[Key, list[tuple[str, dict]]] = {}
    for _, key in by_dep_key:
        if key not in pkg_advisories:
            pkg_advisories[key] = [
                (adv_id, adv) for adv_id, adv in ctx.advisories.items()
                if (adv.get("ecosystem", "plain"), adv.get("package")) == key]

    penalty_cache: dict[tuple, float] = {}

    def penalty(dep: str, key: Key, version: str, open_ids: frozenset) -> float:
        cache_key = (dep, key, _version_key(key[0], version), open_ids)
        found = penalty_cache.get(cache_key)
        if found is None:
            found = 0.0
            for adv_id, adv in pkg_advisories.get(key, ()):
                if adv_id in open_ids:
                    continue
                if ctx.in_ranges(key[0], version, adv_id, adv.get("ranges", [])):
                    severity = int(adv.get("severity", 0))
                    exploited_day = adv.get("exploited_day")
                    found += _exposure_horizon_value(
                        dep_crit.get(dep, 1), severity,
                        exploited_day is not None and exploited_day <= day,
                        int(adv.get("likelihood", 0)), day + _fix_by_offset(severity),
                        day, dep_gap.get(dep, 1))
            penalty_cache[cache_key] = found
        return found

    def net_value(dep: str, key: Key, version: str) -> tuple[float, int]:
        rows = by_dep_key.get((dep, key), ())
        open_ids = frozenset(e.advisory for e, _ in rows)
        closed = 0.0
        count = 0
        for exposure, value in rows:
            if not ctx.in_ranges(key[0], version, exposure.advisory, exposure.ranges):
                closed += value
                count += 1
        if count == 0:
            return 0.0, 0
        return closed - penalty(dep, key, version, open_ids), count

    legal_alone: dict[tuple, bool] = {}

    def alone(dep: str, key: Key, version: str) -> bool:
        cache_key = (dep, key, _version_key(key[0], version))
        if cache_key not in legal_alone:
            legal_alone[cache_key] = ctx.broken(dep, {key: version}) is None
        return legal_alone[cache_key]

    candidates: dict[Key, list[str]] = {}

    def candidate_versions(key: Key) -> list[str]:
        """The newest released version per distinct coverage signature."""
        if key not in candidates:
            versions, _ = ctx.released(key)
            adv_list = pkg_advisories.get(key, ())
            newest: dict[tuple, str] = {}
            for version in versions:
                signature = tuple(ctx.in_ranges(key[0], version, adv_id, adv.get("ranges", []))
                                  for adv_id, adv in adv_list)
                newest[signature] = version
            candidates[key] = list(newest.values())
        return candidates[key]

    singles: list[dict] = []
    blocked: list[tuple] = []
    dep_info_by_key: dict[Key, list[str]] = {}
    for (dep, key), _rows in by_dep_key.items():
        running = ctx.running(dep)[key]
        best = None
        any_closer = False
        for version in candidate_versions(key):
            if not ctx.older(key[0], running, version):
                continue
            net, count = net_value(dep, key, version)
            if count == 0:
                continue
            any_closer = True
            score = (net, count, _version_key(key[0], version))
            if best is not None and score <= best[0]:
                continue
            if not alone(dep, key, version):
                continue
            best = (score, version)
        if key[0] == "plain":
            if best is not None:
                singles.append({"dep": dep, "key": key, "version": best[1],
                                "net": best[0][0], "count": best[0][1]})
        else:
            dep_info_by_key.setdefault(key, []).append(dep)
        if best is None and any_closer:
            blocked.append((dep, key))

    bundle_groups: dict[frozenset, dict] = {}
    empty_plan = _Plan(ctx)
    def blocked_value(item: tuple) -> float:
        dep_, key_ = item
        running_ = ctx.running(dep_)[key_]
        return max((net_value(dep_, key_, v)[0] for v in candidate_versions(key_)
                    if ctx.older(key_[0], running_, v)), default=0.0)

    ctx.deadline = time.monotonic() + BUNDLE_BUDGET
    ranked = []
    for item in blocked:
        ranked.append((-blocked_value(item) if time.monotonic() < ctx.deadline else 0.0))
    blocked = [item for _, item in sorted(zip(ranked, blocked), key=lambda pair: pair[0])]
    for dep, key in blocked:
        if time.monotonic() > ctx.deadline:
            break
        running = ctx.running(dep)[key]
        targets = [v for v in candidate_versions(key) if ctx.older(key[0], running, v)
                   and net_value(dep, key, v)[1] > 0]
        chosen = find_set(ctx, empty_plan, dep, key, targets)
        if chosen is None:
            continue
        net, _ = net_value(dep, key, chosen[key])
        if net <= 0:
            continue
        group = bundle_groups.setdefault(frozenset(chosen.items()), {
            "moves": dict(chosen), "deps": [], "net": 0.0})
        group["deps"].append((dep, key))
        group["net"] += net
    ctx.deadline = None
    live_bundles = list(bundle_groups.values())
    for group in live_bundles:
        group["cost"] = max(empty_plan.extra_cost(group["moves"]), 1)

    dead: set = set()

    def best_nonplain(key: Key):
        best = None
        for version in candidate_versions(key):
            v_key = _version_key(key[0], version)
            group = (key[0], key[1], v_key)
            if group in plan.groups or group in dead:
                continue
            total = 0.0
            count = 0
            members: list[str] = []
            for dep in dep_info_by_key[key]:
                if plan.has(dep, key):
                    continue
                if not ctx.older(key[0], ctx.running(dep)[key], version):
                    continue
                net, closed = net_value(dep, key, version)
                if closed == 0 or net <= 0 or not alone(dep, key, version):
                    continue
                total += net
                count += closed
                members.append(dep)
            if count == 0:
                continue
            score = (total, count, v_key)
            if best is None or score > best[0]:
                best = (score, version, members)
        return best

    singles.sort(key=lambda a: (a["net"], a["count"], _version_key("plain", a["version"])),
                 reverse=True)
    single_ptr = 0
    np_best: dict[Key, Any] = {}
    for key in dep_info_by_key:
        found = best_nonplain(key)
        if found is not None:
            np_best[key] = found

    while plan.cost < slots:
        while single_ptr < len(singles):
            action = singles[single_ptr]
            if plan.has(action["dep"], action["key"]) or action["net"] <= 0:
                single_ptr += 1
            else:
                break
        choices: list[tuple[float, str, Any]] = []
        if single_ptr < len(singles):
            choices.append((singles[single_ptr]["net"], "single", singles[single_ptr]))
        np_pick = None
        for key, found in np_best.items():
            if np_pick is None or found[0][0] > np_pick[1][0][0]:
                np_pick = (key, found)
        if np_pick is not None:
            choices.append((np_pick[1][0][0], "np", np_pick))
        live_bundles = [g for g in live_bundles
                        if not all(plan.has(d, k) for d, k in g["deps"])]
        if live_bundles:
            top = max(live_bundles, key=lambda g: g["net"] / g["cost"])
            choices.append((top["net"] / top["cost"], "bundle", top))
        if not choices:
            break
        choices.sort(key=lambda c: -c[0])
        _, kind, payload = choices[0]
        if kind == "single":
            single_ptr += 1
            plan.try_add(payload["dep"], {payload["key"]: payload["version"]})
        elif kind == "np":
            key, found = payload
            _, version, members = found
            applied = False
            for dep in members:
                if plan.try_add(dep, {key: version}):
                    applied = True
            if not applied:
                dead.add((key[0], key[1], _version_key(key[0], version)))
            nxt = best_nonplain(key)
            if nxt is None:
                np_best.pop(key, None)
            else:
                np_best[key] = nxt
        else:
            for dep, key in payload["deps"]:
                if not plan.has(dep, key):
                    plan.try_add(dep, payload["moves"])
            live_bundles = [g for g in live_bundles if g is not payload]

    def improved_pick(plan_: _Plan, exposure: _Exposure) -> str | None:
        best = None
        for version in candidate_versions(exposure.key):
            if not ctx.older(exposure.key[0], exposure.running, version):
                continue
            if ctx.in_ranges(exposure.key[0], version, exposure.advisory, exposure.ranges):
                continue
            if not plan_.can_add(exposure.dep, {exposure.key: version}):
                continue
            net, count = net_value(exposure.dep, exposure.key, version)
            score = (net, count, _version_key(exposure.key[0], version))
            if best is None or score > best[0]:
                best = (score, version)
        if best is None:
            return _reference_pick(plan_, exposure)
        return best[1]

    _complete(ctx, plan, exposures, improved_pick)
    if plan.cost < slots:
        _preventive(ctx, plan)
        _complete(ctx, plan, exposures, improved_pick)
    return plan.upgrades


def _preventive(ctx: _Ctx, plan: _Plan) -> None:
    """Spend leftover slots on moving unexposed packages to the newest release outside
    every known advisory range, ranked by the criticality they cover."""
    store = ctx.store
    pkg_deployments: dict[Key, list[str]] = {}
    for dep in sorted(ctx.deployments):
        if ctx.eligible(dep):
            for key in ctx.running(dep):
                pkg_deployments.setdefault(key, []).append(dep)
    adv_by_key: dict[Key, list[dict]] = {}
    for adv in ctx.advisories.values():
        adv_by_key.setdefault((adv.get("ecosystem", "plain"), adv.get("package")), []).append(adv)
    options: list[tuple] = []
    for key, deps in pkg_deployments.items():
        versions, _ = ctx.released(key)
        safe = None
        for version in reversed(versions):
            if not any(store.covered(key[0], version, adv.get("ranges", []))
                       for adv in adv_by_key.get(key, ())):
                safe = version
                break
        if safe is None:
            continue
        movers = [d for d in deps if not plan.has(d, key)
                  and ctx.older(key[0], ctx.running(d)[key], safe)]
        if not movers:
            continue
        crit = [int(ctx.deployments[d].get("criticality", 1)) for d in movers]
        if key[0] == "plain":
            for dep, value in zip(movers, crit):
                options.append((value, key, safe, [dep]))
        else:
            options.append((sum(crit), key, safe, movers))
    options.sort(key=lambda item: (-item[0], item[1], item[3]))
    for _, key, safe, movers in options:
        if plan.cost >= ctx.slots:
            break
        for dep in movers:
            plan.try_add(dep, {key: safe})


def _valid_plan(store, day: int, slots: int, upgrades: Any) -> bool:
    """Recount rules 3 and 4 (with requirements and slot costing) from the answer alone."""
    try:
        if not isinstance(upgrades, list) or slots < 0:
            return False
        ctx = _Ctx(store, day, slots)
        seen: set[tuple[str, str, str]] = set()
        by_dep: dict[str, dict[Key, str]] = {}
        for upgrade in upgrades:
            if not isinstance(upgrade, dict):
                return False
            if set(upgrade) != {"deployment_id", "ecosystem", "package", "version"}:
                return False
            dep, eco, pkg, version = (upgrade["deployment_id"], upgrade["ecosystem"],
                                      upgrade["package"], upgrade["version"])
            if not all(isinstance(value, str) for value in (dep, eco, pkg, version)):
                return False
            if dep not in ctx.deployments or not ctx.eligible(dep):
                return False
            if (dep, eco, pkg) in seen:
                return False
            seen.add((dep, eco, pkg))
            key = (eco, pkg)
            running = ctx.running(dep).get(key)
            if running is None:
                return False
            _, keys = ctx.released(key)
            if _version_key(eco, version) not in set(keys):
                return False
            if not store.version_older(eco, running, version):
                return False
            by_dep.setdefault(dep, {})[key] = version
        taken = slot_cost(upgrades)
        if taken > slots:
            return False
        plan = _Plan(ctx)
        for dep, moves in by_dep.items():
            if ctx.broken(dep, moves) is not None:
                return False
            plan.moves[dep] = dict(moves)
        plan.plain = sum(1 for u in upgrades if u["ecosystem"] == "plain")
        plan.groups = {(u["ecosystem"], u["package"], _version_key(u["ecosystem"], u["version"]))
                       for u in upgrades if u["ecosystem"] != "plain"}
        if taken < slots:
            targets: dict[tuple, dict] = {}
            for exposure in _exposures(ctx):
                if (exposure.dep, *exposure.key) in seen:
                    continue
                group = targets.setdefault((exposure.dep, exposure.key), {})
                for version in exposure.closers:
                    group[_version_key(exposure.key[0], version)] = version
            for (dep, key), group in targets.items():
                ordered = [group[k] for k in sorted(group)]
                if find_set(ctx, plan, dep, key, ordered, first=True) is not None:
                    return False
        return True
    except Exception:  # a guard must never turn a valid reply into a 500
        logger.exception("planner guard failed")
        return False


def build_plan(store, day: int, slots: int, policy: str | None = None) -> list[dict]:
    """Return the upgrades for ``day`` under the selected policy."""
    collecting = gc.isenabled()
    gc.disable()
    try:
        return _build_plan(store, day, slots, policy)
    finally:
        if collecting:
            gc.enable()


def _build_plan(store, day: int, slots: int, policy: str | None) -> list[dict]:
    selected = _policy(policy)
    if selected == "improved":
        try:
            candidate = _improved_plan(store, day, slots)
        except Exception:
            logger.exception("improved planner failed on day %s; using reference", day)
            candidate = None
        if candidate is not None and _valid_plan(store, day, slots, candidate):
            return candidate
        logger.warning("planner policy improved gave no valid plan on day %s; using reference",
                       day)
    candidate = _reference_plan(store, day, slots)
    if not _valid_plan(store, day, slots, candidate):
        logger.warning("reference planner broke rules 3/4 on day %s", day)
    return candidate
