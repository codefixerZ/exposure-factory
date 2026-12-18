"""Patch planner for the stage-1 Exposure service.

The planner is a pure read-only function over the Store helpers described in
``factory/work/stage-1/decisions.md``.  ``EXPOSURE_PLANNER`` selects the policy:
``reference`` is the starting policy from spec section 14 and ``improved`` is the
measured default policy selected by the committed win rule.
"""
from __future__ import annotations

import functools
import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

POLICIES = ("reference", "improved")
DEFAULT_POLICY = "improved"


def _policy(policy: str | None = None) -> str:
    value = policy if policy is not None else os.environ.get("EXPOSURE_PLANNER", DEFAULT_POLICY)
    value = (value or "").strip().lower()
    return value if value in POLICIES else DEFAULT_POLICY


def _mapping(value: Any) -> dict:
    return value() if callable(value) else value


def _deployments(store) -> dict:
    return _mapping(store.deployments) or {}


def _advisories(store) -> dict:
    return _mapping(store.advisories) or {}


def _packages(store, deployment_id: str) -> dict[str, str]:
    value = store.deployment_packages(deployment_id)
    if isinstance(value, dict):
        return value
    out: dict[str, str] = {}
    for row in value or []:
        if isinstance(row, dict) and "package" in row and "version" in row:
            out[row["package"]] = row["version"]
    return out


def _released(store, package: str) -> list[str]:
    versions = list(store.released_versions(package) or [])

    def compare(left: str, right: str) -> int:
        if store.version_older(left, right):
            return -1
        if store.version_older(right, left):
            return 1
        return 0

    return sorted(versions, key=functools.cmp_to_key(compare))


def _closers(store, running: str, ranges: list, released: list[str]) -> list[str]:
    return [version for version in released
            if store.version_older(running, version)
            and not store.covered(version, ranges)]


def _reference_plan(store, day: int, slots: int) -> list[dict]:
    """Spec section 14 starting policy, implemented literally."""
    if slots <= 0:
        return []
    deployments = _deployments(store)
    advisories = _advisories(store)
    released_cache: dict[str, list[str]] = {}
    package_cache: dict[str, dict[str, str]] = {}
    candidates = []
    for row in store.open_exposure_rows() or []:
        deployment_id = row.get("deployment_id")
        advisory_id = row.get("advisory_id")
        package = row.get("package")
        if deployment_id not in deployments or package is None:
            continue
        if not store.windowed(deployment_id, day):
            continue
        if deployment_id not in package_cache:
            package_cache[deployment_id] = _packages(store, deployment_id)
        running = package_cache[deployment_id].get(package)
        if running is None:
            running = row.get("version")
        if running is None:
            continue
        advisory = advisories.get(advisory_id)
        if advisory is None:
            continue
        ranges = advisory.get("ranges", row.get("ranges", []))
        if package not in released_cache:
            released_cache[package] = _released(store, package)
        closers = _closers(store, running, ranges, released_cache[package])
        if not closers:
            continue
        weight = store.exposure_weight(row, day)
        candidates.append((-weight, deployment_id, advisory_id, package, closers))

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    upgrades: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for _, deployment_id, _, package, closers in candidates:
        if len(upgrades) >= slots:
            break
        pair = (deployment_id, package)
        if pair in seen:
            continue
        seen.add(pair)
        upgrades.append({
            "deployment_id": deployment_id,
            "package": package,
            "version": closers[0],
        })
    return upgrades


def _better_tie(index: int, best_index: int, prefer: str) -> bool:
    return index > best_index if prefer == "newest" else index < best_index


def _improved_plan(store, day: int, slots: int, prefer: str = "newest") -> list[dict]:
    """Choose one target per deployment/package that closes the most weight.

    Rule 4 still forces every actionable deployment/package pair into the plan while
    slots remain; this policy only improves which pairs get the scarce slots first and
    which released version is chosen for a pair.
    """
    if slots <= 0:
        return []
    deployments = _deployments(store)
    advisories = _advisories(store)
    released_cache: dict[str, list[str]] = {}
    package_cache: dict[str, dict[str, str]] = {}
    groups: dict[tuple[str, str], list[dict]] = {}

    for row in store.open_exposure_rows() or []:
        deployment_id = row.get("deployment_id")
        advisory_id = row.get("advisory_id")
        package = row.get("package")
        if deployment_id not in deployments or package is None:
            continue
        if not store.windowed(deployment_id, day):
            continue
        if deployment_id not in package_cache:
            package_cache[deployment_id] = _packages(store, deployment_id)
        running = package_cache[deployment_id].get(package)
        if running is None:
            continue
        advisory = advisories.get(advisory_id)
        if advisory is None:
            continue
        groups.setdefault((deployment_id, package), []).append({
            "advisory_id": advisory_id,
            "ranges": advisory.get("ranges", row.get("ranges", [])),
            "weight": store.exposure_weight(row, day),
            "running": running,
        })

    pair_candidates = []
    for (deployment_id, package), exposures in groups.items():
        if package not in released_cache:
            released_cache[package] = _released(store, package)
        released = released_cache[package]
        running = exposures[0]["running"]
        total_weight = sum(exposure["weight"] for exposure in exposures)
        best_key = None
        best_version = None
        best_closed_weight = 0
        best_closed_count = 0
        for index, version in enumerate(released):
            if not store.version_older(running, version):
                continue
            remaining_weight = 0
            closed_count = 0
            for exposure in exposures:
                if store.covered(version, exposure["ranges"]):
                    remaining_weight += exposure["weight"]
                else:
                    closed_count += 1
            if closed_count == 0:
                continue
            tie_index = -index if prefer == "newest" else index
            key = (remaining_weight, -closed_count, tie_index)
            if best_key is None or key < best_key:
                best_key = key
                best_version = version
                best_closed_weight = total_weight - remaining_weight
                best_closed_count = closed_count
        if best_version is not None:
            pair_candidates.append((best_closed_weight, best_closed_count,
                                    deployment_id, package, best_version))

    pair_candidates.sort(key=lambda item: (-item[0], -item[1], item[2], item[3]))
    upgrades = [{"deployment_id": deployment_id, "package": package, "version": version}
                for _, _, deployment_id, package, version in pair_candidates[:slots]]

    # Rule 4 leaves unused slots available for other rule-3 upgrades.  Spend them on
    # packages that are not currently exposed, moving each to the newest release that
    # stays outside every known advisory for the package.
    if len(upgrades) < slots:
        used = {(upgrade["deployment_id"], upgrade["package"]) for upgrade in upgrades}
        advisory_ranges: dict[str, list[list]] = {}
        for advisory in advisories.values():
            package = advisory.get("package")
            if package is not None:
                advisory_ranges.setdefault(package, []).append(advisory.get("ranges", []))
        for deployment_id in sorted(deployments):
            if len(upgrades) >= slots:
                break
            if not store.windowed(deployment_id, day):
                continue
            if deployment_id not in package_cache:
                package_cache[deployment_id] = _packages(store, deployment_id)
            running_packages = package_cache[deployment_id]
            for package in sorted(running_packages):
                if len(upgrades) >= slots:
                    break
                if (deployment_id, package) in used:
                    continue
                running = running_packages[package]
                if package not in released_cache:
                    released_cache[package] = _released(store, package)
                ranges = advisory_ranges.get(package, [])
                target = None
                for version in reversed(released_cache[package]):
                    if not store.version_older(running, version):
                        continue
                    if any(store.covered(version, one) for one in ranges):
                        continue
                    target = version
                    break
                if target is None:
                    continue
                used.add((deployment_id, package))
                upgrades.append({"deployment_id": deployment_id,
                                 "package": package, "version": target})
    return upgrades


def _valid_plan(store, day: int, slots: int, upgrades: Any) -> bool:
    """Recheck spec rules 3 and 4 from the finished answer alone."""
    try:
        if not isinstance(upgrades, list) or len(upgrades) > slots:
            return False
        deployments = _deployments(store)
        advisories = _advisories(store)
        released_cache: dict[str, list[str]] = {}
        package_cache: dict[str, dict[str, str]] = {}
        seen: set[tuple[str, str]] = set()
        for upgrade in upgrades:
            if not isinstance(upgrade, dict):
                return False
            if set(upgrade) != {"deployment_id", "package", "version"}:
                return False
            deployment_id = upgrade["deployment_id"]
            package = upgrade["package"]
            version = upgrade["version"]
            if not all(isinstance(value, str)
                       for value in (deployment_id, package, version)):
                return False
            if deployment_id not in deployments or not store.windowed(deployment_id, day):
                return False
            pair = (deployment_id, package)
            if pair in seen:
                return False
            seen.add(pair)
            if deployment_id not in package_cache:
                package_cache[deployment_id] = _packages(store, deployment_id)
            running = package_cache[deployment_id].get(package)
            if running is None:
                return False
            if package not in released_cache:
                released_cache[package] = _released(store, package)
            if version not in released_cache[package]:
                return False
            if not store.version_older(running, version):
                return False

        if len(upgrades) < slots:
            for row in store.open_exposure_rows() or []:
                deployment_id = row.get("deployment_id")
                advisory_id = row.get("advisory_id")
                package = row.get("package")
                if deployment_id not in deployments or package is None:
                    continue
                if not store.windowed(deployment_id, day):
                    continue
                if (deployment_id, package) in seen:
                    continue
                if deployment_id not in package_cache:
                    package_cache[deployment_id] = _packages(store, deployment_id)
                running = package_cache[deployment_id].get(package)
                if running is None:
                    continue
                advisory = advisories.get(advisory_id)
                if advisory is None:
                    continue
                ranges = advisory.get("ranges", row.get("ranges", []))
                if package not in released_cache:
                    released_cache[package] = _released(store, package)
                if any(store.version_older(running, version)
                       and not store.covered(version, ranges)
                       for version in released_cache[package]):
                    return False
        return True
    except Exception:  # a guard must never turn a valid reply into a 500
        return False


def build_plan(store, day: int, slots: int, policy: str | None = None) -> list[dict]:
    """Return the upgrades for ``day`` under the selected policy."""
    selected = _policy(policy)
    if selected == "improved":
        candidate = _improved_plan(store, day, slots)
    else:
        candidate = _reference_plan(store, day, slots)
    if not _valid_plan(store, day, slots, candidate):
        if selected != "reference":
            logger.warning("planner policy %s broke rules 3/4 on day %s; using reference",
                           selected, day)
            candidate = _reference_plan(store, day, slots)
        else:
            logger.warning("reference planner broke rules 3/4 on day %s", day)
    return candidate
