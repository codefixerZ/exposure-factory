"""Patch planner for the stage-2 Exposure service.

The planner is a pure read-only function over the Store helpers described in
``factory/work/stage-2/decisions.md``.  ``EXPOSURE_PLANNER`` selects the policy:
``reference`` is the starting policy from stage-1 section 14 adapted for stage-2
ecosystems, shared slots, yanks and freezes, and ``improved`` is the candidate
policy evaluated under ``factory/work/stage-2/win-rule.md``.
"""
from __future__ import annotations

import functools
import importlib.util
import logging
import os
import pathlib
from typing import Any

try:
    from . import versions as _versions
except ImportError:
    try:
        import versions as _versions
    except ImportError:
        _versions_path = pathlib.Path(__file__).resolve().parent / "versions.py"
        if _versions_path.exists():
            _spec = importlib.util.spec_from_file_location("stage2_versions", _versions_path)
            _versions = importlib.util.module_from_spec(_spec)
            _spec.loader.exec_module(_versions)
        else:
            _versions = None

logger = logging.getLogger(__name__)

POLICIES = ("reference", "improved")
DEFAULT_POLICY = "improved"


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


def _deployments(store) -> dict:
    return _mapping(store.deployments) or {}


def _advisories(store) -> dict:
    return _mapping(store.advisories) or {}


def _eligible(store, deployment_id: str, day: int) -> bool:
    if hasattr(store, "eligible"):
        return bool(store.eligible(deployment_id, day))
    windowed = bool(store.windowed(deployment_id, day))
    frozen = bool(store.is_frozen(deployment_id, day)) if hasattr(store, "is_frozen") else False
    return windowed and not frozen


def _packages(store, deployment_id: str) -> dict[tuple[str, str], str]:
    value = store.deployment_packages(deployment_id)
    if isinstance(value, dict):
        out: dict[tuple[str, str], str] = {}
        for key, version in value.items():
            if isinstance(key, tuple) and len(key) == 2:
                out[(key[0], key[1])] = version
            elif isinstance(key, str):
                out[("plain", key)] = version
        return out
    out = {}
    for row in value or []:
        if isinstance(row, dict) and "package" in row and "version" in row:
            out[(row.get("ecosystem", "plain"), row["package"])] = row["version"]
    return out


def _released(store, ecosystem: str, package: str) -> list[str]:
    versions = list(store.released_versions(ecosystem, package) or [])
    if len(versions) <= 1:
        return versions
    try:
        return sorted(versions, key=lambda v: _version_key(ecosystem, v))
    except Exception:
        def compare(left: str, right: str) -> int:
            if store.version_older(ecosystem, left, right):
                return -1
            if store.version_older(ecosystem, right, left):
                return 1
            return 0
        return sorted(versions, key=functools.cmp_to_key(compare))


def _closers(store, ecosystem: str, running: str, ranges: list,
             released: list[str]) -> list[str]:
    return [version for version in released
            if store.version_older(ecosystem, running, version)
            and not store.covered(ecosystem, version, ranges)]


def _reference_plan(store, day: int, slots: int) -> list[dict]:
    """Stage-2 starting policy (stage-1 §14 adapted per R84/R85)."""
    if slots <= 0:
        return []
    deployments = _deployments(store)
    advisories = _advisories(store)
    released_cache: dict[tuple[str, str], list[str]] = {}
    package_cache: dict[str, dict[tuple[str, str], str]] = {}
    eligible_cache: dict[str, bool] = {}

    candidates = []
    for row in store.open_exposure_rows() or []:
        deployment_id = row.get("deployment_id")
        advisory_id = row.get("advisory_id")
        ecosystem = row.get("ecosystem", "plain")
        package = row.get("package")
        if deployment_id not in deployments or package is None:
            continue
        if deployment_id not in eligible_cache:
            eligible_cache[deployment_id] = _eligible(store, deployment_id, day)
        if not eligible_cache[deployment_id]:
            continue
        if deployment_id not in package_cache:
            package_cache[deployment_id] = _packages(store, deployment_id)
        pkg_key = (ecosystem, package)
        running = package_cache[deployment_id].get(pkg_key)
        if running is None:
            running = row.get("version")
        if running is None:
            continue
        advisory = advisories.get(advisory_id)
        if advisory is None:
            continue
        ranges = advisory.get("ranges", row.get("ranges", []))
        if pkg_key not in released_cache:
            released_cache[pkg_key] = _released(store, ecosystem, package)
        closers = _closers(store, ecosystem, running, ranges, released_cache[pkg_key])
        if not closers:
            continue
        weight = store.exposure_weight(row, day)
        candidates.append((-weight, deployment_id, advisory_id, ecosystem, package, closers))

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    upgrades: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    used_shared_slots: set[tuple[str, str, Any]] = set()
    used_slots = 0

    for _, deployment_id, _, ecosystem, package, closers in candidates:
        triple = (deployment_id, ecosystem, package)
        if triple in seen:
            continue
        chosen = None
        if used_slots < slots:
            chosen = closers[0]
        elif ecosystem != "plain":
            for version in closers:
                if (ecosystem, package, _version_key(ecosystem, version)) in used_shared_slots:
                    chosen = version
                    break
        if chosen is None:
            continue
        seen.add(triple)
        if ecosystem == "plain":
            used_slots += 1
        else:
            slot_key = (ecosystem, package, _version_key(ecosystem, chosen))
            if slot_key not in used_shared_slots:
                used_shared_slots.add(slot_key)
                used_slots += 1
        upgrades.append({
            "deployment_id": deployment_id,
            "ecosystem": ecosystem,
            "package": package,
            "version": chosen,
        })
    return upgrades


def _fix_by_offset(severity: int) -> int:
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    if severity >= 40:
        return 90
    return 180


def _next_eligible_gap(store, deployment_id: str, day: int, max_horizon: int = 21) -> int:
    """Days until ``deployment_id`` is next eligible after ``day`` (capped)."""
    for gap in range(1, max_horizon + 1):
        if _eligible(store, deployment_id, day + gap):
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
    """Slot-aware, multi-day lookahead planner for stage 2.

    For non-plain ecosystems, evaluates each candidate ``(ecosystem, package, version)``
    as a single shared slot across all eligible deployments running that package at an
    older version.  For ``plain``, evaluates each ``(deployment_id, package)`` as a
    single-deployment slot.  Values exposures over the horizon until each deployment's
    next eligible day (accounting for windows, known freezes, upcoming overdue jumps,
    and exploit likelihood).  Spends any leftover slots on preventive upgrades.
    """
    if slots <= 0:
        return []
    deployments = _deployments(store)
    advisories = _advisories(store)

    eligible_deps = [dep_id for dep_id in sorted(deployments)
                     if _eligible(store, dep_id, day)]
    if not eligible_deps:
        return []
    eligible_set = set(eligible_deps)

    # Precompute next-eligible gap and running packages for eligible deployments.
    dep_gap: dict[str, int] = {}
    dep_crit: dict[str, int] = {}
    package_cache: dict[str, dict[tuple[str, str], str]] = {}
    pkg_deployments: dict[tuple[str, str], list[str]] = {}
    for dep_id in eligible_deps:
        dep_gap[dep_id] = _next_eligible_gap(store, dep_id, day)
        dep_crit[dep_id] = int(deployments[dep_id].get("criticality", 1))
        pkgs = _packages(store, dep_id)
        package_cache[dep_id] = pkgs
        for pkg_key in pkgs:
            pkg_deployments.setdefault(pkg_key, []).append(dep_id)

    # Group advisories by (ecosystem, package) as (advisory_id, advisory) pairs.
    pkg_advisories: dict[tuple[str, str], list[tuple[str, dict]]] = {}
    for adv_id, adv in advisories.items():
        pkg_key = (adv.get("ecosystem", "plain"), adv.get("package"))
        if pkg_key in pkg_deployments:
            pkg_advisories.setdefault(pkg_key, []).append((adv_id, adv))

    # Collect open exposures on eligible deployments.
    open_by_dep_pkg: dict[tuple[str, str, str], list[dict]] = {}
    exposed_pkgs: set[tuple[str, str]] = set()
    for row in store.open_exposure_rows() or []:
        dep_id = row.get("deployment_id")
        if dep_id not in eligible_set:
            continue
        eco = row.get("ecosystem", "plain")
        pkg = row.get("package")
        adv_id = row.get("advisory_id")
        if pkg is None or adv_id not in advisories:
            continue
        pkg_key = (eco, pkg)
        if pkg_key not in package_cache[dep_id]:
            continue
        adv = advisories[adv_id]
        exploited_day = adv.get("exploited_day")
        exploited = exploited_day is not None and exploited_day <= day
        fix_by = row.get("fix_by", 10**9)
        val = _exposure_horizon_value(
            dep_crit[dep_id],
            int(adv.get("severity", 0)),
            exploited,
            int(adv.get("likelihood", 0)),
            fix_by,
            day,
            dep_gap[dep_id],
        )
        open_by_dep_pkg.setdefault((dep_id, eco, pkg), []).append({
            "advisory_id": adv_id,
            "value": val,
            "weight": store.exposure_weight(row, day),
            "ranges": adv.get("ranges", []),
        })
        exposed_pkgs.add(pkg_key)

    released_cache: dict[tuple[str, str], list[str]] = {}
    rel_keys_cache: dict[tuple[str, str], list[Any]] = {}

    def get_released(pkg_key: tuple[str, str]) -> tuple[list[str], list[Any]]:
        if pkg_key not in released_cache:
            eco, pkg = pkg_key
            rel = _released(store, eco, pkg)
            released_cache[pkg_key] = rel
            rel_keys_cache[pkg_key] = [_version_key(eco, v) for v in rel]
        return released_cache[pkg_key], rel_keys_cache[pkg_key]

    # Build candidate slot actions for exposed packages.
    # For each exposed package, compute coverage masks over its advisories and keep
    # only the newest released version per distinct coverage mask (strictly dominating).
    # Each slot action is represented as a dict so we can greedily select up to `slots`.
    plain_actions: list[dict] = []
    nonplain_pkg_data: dict[tuple[str, str], dict] = {}

    for pkg_key in sorted(exposed_pkgs):
        eco, pkg = pkg_key
        released, rel_keys = get_released(pkg_key)
        if not released:
            continue
        adv_list = pkg_advisories.get(pkg_key, [])
        adv_idx_by_id = {adv_id: i for i, (adv_id, _adv) in enumerate(adv_list)}

        # Compute coverage bitmask for each released version; keep newest per mask.
        mask_to_idx: dict[int, int] = {}
        for v_idx, v in enumerate(released):
            mask = 0
            for i, (_adv_id, adv) in enumerate(adv_list):
                if store.covered(eco, v, adv.get("ranges", [])):
                    mask |= (1 << i)
            mask_to_idx[mask] = v_idx

        cand_versions = sorted(mask_to_idx.items(), key=lambda item: item[1])
        # Precompute per-advisory penalty if newly opened on day.
        adv_new_info = []
        for _adv_id, adv in adv_list:
            sev = int(adv.get("severity", 0))
            exploited_day = adv.get("exploited_day")
            exploited = exploited_day is not None and exploited_day <= day
            likelihood = int(adv.get("likelihood", 0))
            fb = day + _fix_by_offset(sev)
            adv_new_info.append((sev, exploited, likelihood, fb))

        if eco == "plain":
            for dep_id in pkg_deployments.get(pkg_key, ()):
                exps = open_by_dep_pkg.get((dep_id, eco, pkg))
                if not exps:
                    continue
                running = package_cache[dep_id][pkg_key]
                run_key = _version_key(eco, running)
                open_mask = 0
                for exp in exps:
                    idx = adv_idx_by_id.get(exp["advisory_id"])
                    if idx is not None:
                        open_mask |= (1 << idx)
                best_score = None
                best_v = None
                best_closes = 0
                crit = dep_crit[dep_id]
                gap = dep_gap[dep_id]
                for mask, v_idx in cand_versions:
                    if not (run_key < rel_keys[v_idx]):
                        continue
                    closed_val = 0.0
                    closed_cnt = 0
                    for exp in exps:
                        idx = adv_idx_by_id.get(exp["advisory_id"])
                        if idx is not None and not (mask & (1 << idx)):
                            closed_val += exp["value"]
                            closed_cnt += 1
                    if closed_cnt == 0:
                        continue
                    # Penalty for any newly opened advisory not currently open.
                    newly_opened = mask & ~open_mask
                    penalty = 0.0
                    if newly_opened:
                        for i in range(len(adv_list)):
                            if newly_opened & (1 << i):
                                sev, exploited, likelihood, fb = adv_new_info[i]
                                penalty += _exposure_horizon_value(
                                    crit, sev, exploited, likelihood, fb, day, gap)
                    net_val = closed_val - penalty
                    score = (net_val, closed_cnt, v_idx)
                    if best_score is None or score > best_score:
                        best_score = score
                        best_v = released[v_idx]
                        best_closes = closed_cnt
                if best_v is not None:
                    plain_actions.append({
                        "ecosystem": "plain",
                        "package": pkg,
                        "deployment_id": dep_id,
                        "version": best_v,
                        "net_val": best_score[0],
                        "closed_cnt": best_closes,
                        "v_idx": best_score[2],
                    })
        else:
            # Non-plain: store candidate versions and per-deployment open info
            # so we can dynamically score shared-slot actions.
            dep_info: dict[str, tuple[Any, list[dict], int]] = {}
            for dep_id in pkg_deployments.get(pkg_key, ()):
                running = package_cache[dep_id][pkg_key]
                run_key = _version_key(eco, running)
                exps = open_by_dep_pkg.get((dep_id, eco, pkg), [])
                open_mask = 0
                for exp in exps:
                    idx = adv_idx_by_id.get(exp["advisory_id"])
                    if idx is not None:
                        open_mask |= (1 << idx)
                dep_info[dep_id] = (run_key, exps, open_mask)
            nonplain_pkg_data[pkg_key] = {
                "released": released,
                "rel_keys": rel_keys,
                "cand_versions": cand_versions,
                "adv_idx_by_id": adv_idx_by_id,
                "adv_new_info": adv_new_info,
                "dep_info": dep_info,
            }

    upgrades: list[dict] = []
    upgraded: set[tuple[str, str, str]] = set()
    used_shared_slots: set[tuple[str, str, Any]] = set()
    used_slots = 0

    def best_nonplain_for_pkg(pkg_key: tuple[str, str]):
        eco, pkg = pkg_key
        data = nonplain_pkg_data[pkg_key]
        released = data["released"]
        rel_keys = data["rel_keys"]
        adv_idx_by_id = data["adv_idx_by_id"]
        adv_new_info = data["adv_new_info"]
        dep_info = data["dep_info"]
        best = None
        for mask, v_idx in data["cand_versions"]:
            v = released[v_idx]
            v_key = rel_keys[v_idx]
            if (eco, pkg, v_key) in used_shared_slots:
                continue
            total_net = 0.0
            total_closed = 0
            chosen_deps: list[str] = []
            piggy_deps: list[str] = []
            for dep_id, (run_key, exps, open_mask) in dep_info.items():
                if (dep_id, eco, pkg) in upgraded:
                    continue
                if not (run_key < v_key):
                    continue
                newly_opened = mask & ~open_mask
                if exps:
                    closed_val = 0.0
                    closed_cnt = 0
                    for exp in exps:
                        idx = adv_idx_by_id.get(exp["advisory_id"])
                        if idx is not None and not (mask & (1 << idx)):
                            closed_val += exp["value"]
                            closed_cnt += 1
                    if closed_cnt == 0:
                        if newly_opened == 0:
                            piggy_deps.append(dep_id)
                        continue
                    penalty = 0.0
                    if newly_opened:
                        crit = dep_crit[dep_id]
                        gap = dep_gap[dep_id]
                        for i in range(len(adv_new_info)):
                            if newly_opened & (1 << i):
                                sev, exploited, likelihood, fb = adv_new_info[i]
                                penalty += _exposure_horizon_value(
                                    crit, sev, exploited, likelihood, fb, day, gap)
                    net_val = closed_val - penalty
                    if net_val > 0 or (net_val == 0 and newly_opened == 0):
                        total_net += net_val
                        total_closed += closed_cnt
                        chosen_deps.append(dep_id)
                else:
                    # Unexposed deployment: free piggyback if version is clean (mask == 0).
                    if mask == 0:
                        piggy_deps.append(dep_id)
            if total_closed == 0:
                continue
            # Small tie-breaker for free preventive piggybacks and newer version.
            piggy_bonus = 0.01 * sum(dep_crit[d] for d in piggy_deps)
            score = (total_net + piggy_bonus, total_closed, v_idx, -len(chosen_deps) - len(piggy_deps))
            if best is None or score > best[0]:
                best = (score, total_net, v, v_key, chosen_deps + piggy_deps)
        return best

    # Greedily pick the highest-value slot (plain or non-plain shared slot) up to `slots`.
    plain_actions.sort(key=lambda a: (a["net_val"], a["closed_cnt"], a["v_idx"]), reverse=True)
    plain_ptr = 0

    # Cache current best non-plain action per package; recompute only when that package is picked.
    nonplain_best: dict[tuple[str, str], Any] = {}
    for pkg_key in nonplain_pkg_data:
        b = best_nonplain_for_pkg(pkg_key)
        if b is not None:
            nonplain_best[pkg_key] = b

    while used_slots < slots:
        # Advance plain_ptr past already-upgraded or non-positive actions.
        while plain_ptr < len(plain_actions):
            pa = plain_actions[plain_ptr]
            if (pa["deployment_id"], "plain", pa["package"]) in upgraded or pa["net_val"] <= 0:
                plain_ptr += 1
            else:
                break
        best_plain = plain_actions[plain_ptr] if plain_ptr < len(plain_actions) else None

        best_np_pkg = None
        best_np = None
        for pkg_key, b in nonplain_best.items():
            if b[1] <= 0:
                continue
            if best_np is None or b[0] > best_np[0]:
                best_np = b
                best_np_pkg = pkg_key

        if best_plain is None and best_np is None:
            break

        choose_np = False
        if best_np is not None and best_plain is None:
            choose_np = True
        elif best_np is not None and best_plain is not None:
            choose_np = best_np[0][0] >= best_plain["net_val"]

        if choose_np:
            _, _, v, v_key, dep_list = best_np
            eco, pkg = best_np_pkg
            used_shared_slots.add((eco, pkg, v_key))
            used_slots += 1
            for dep_id in dep_list:
                triple = (dep_id, eco, pkg)
                if triple in upgraded:
                    continue
                upgraded.add(triple)
                upgrades.append({
                    "deployment_id": dep_id,
                    "ecosystem": eco,
                    "package": pkg,
                    "version": v,
                })
            # Recompute best remaining action for this package.
            nxt = best_nonplain_for_pkg(best_np_pkg)
            if nxt is None:
                nonplain_best.pop(best_np_pkg, None)
            else:
                nonplain_best[best_np_pkg] = nxt
        else:
            pa = best_plain
            plain_ptr += 1
            triple = (pa["deployment_id"], "plain", pa["package"])
            upgraded.add(triple)
            used_slots += 1
            upgrades.append({
                "deployment_id": pa["deployment_id"],
                "ecosystem": "plain",
                "package": pa["package"],
                "version": pa["version"],
            })

    # Rule-4 completion pass: if slots remain, ensure NO closable open exposure is left
    # unclosed (even if its net_val was <= 0 due to overlapping advisories).
    if used_slots < slots:
        for (dep_id, eco, pkg), exps in sorted(open_by_dep_pkg.items()):
            if used_slots >= slots:
                break
            if (dep_id, eco, pkg) in upgraded:
                continue
            running = package_cache[dep_id][(eco, pkg)]
            released, rel_keys = get_released((eco, pkg))
            run_key = _version_key(eco, running)
            chosen_v = None
            chosen_key = None
            for v, v_key in zip(reversed(released), reversed(rel_keys)):
                if not (run_key < v_key):
                    break
                if any(not store.covered(eco, v, exp["ranges"]) for exp in exps):
                    chosen_v = v
                    chosen_key = v_key
                    break
            if chosen_v is None:
                continue
            upgraded.add((dep_id, eco, pkg))
            if eco == "plain":
                used_slots += 1
            else:
                sk = (eco, pkg, chosen_key)
                if sk not in used_shared_slots:
                    used_shared_slots.add(sk)
                    used_slots += 1
            upgrades.append({
                "deployment_id": dep_id,
                "ecosystem": eco,
                "package": pkg,
                "version": chosen_v,
            })

    # Preventive spare-slot pass: spend any remaining slots on moving unexposed packages
    # to the newest non-yanked release outside all known advisories for that package.
    # Rank by total criticality of eligible deployments upgraded per slot!
    if used_slots < slots:
        spare_candidates = []
        for pkg_key, dep_list in pkg_deployments.items():
            eco, pkg = pkg_key
            released, rel_keys = get_released(pkg_key)
            if not released:
                continue
            adv_list = pkg_advisories.get(pkg_key, [])
            # Find newest released version outside all known advisories.
            safe_v = None
            safe_key = None
            for v, v_key in zip(reversed(released), reversed(rel_keys)):
                if not any(store.covered(eco, v, adv.get("ranges", [])) for _adv_id, adv in adv_list):
                    safe_v = v
                    safe_key = v_key
                    break
            if safe_v is None:
                continue
            if eco == "plain":
                for dep_id in dep_list:
                    if (dep_id, eco, pkg) in upgraded:
                        continue
                    run_key = _version_key(eco, package_cache[dep_id][pkg_key])
                    if run_key < safe_key:
                        spare_candidates.append((dep_crit[dep_id], eco, pkg, safe_v, safe_key, [dep_id]))
            else:
                if (eco, pkg, safe_key) in used_shared_slots:
                    # Free piggyback! Add immediately at 0 slot cost.
                    for dep_id in dep_list:
                        if (dep_id, eco, pkg) in upgraded:
                            continue
                        run_key = _version_key(eco, package_cache[dep_id][pkg_key])
                        if run_key < safe_key:
                            upgraded.add((dep_id, eco, pkg))
                            upgrades.append({
                                "deployment_id": dep_id,
                                "ecosystem": eco,
                                "package": pkg,
                                "version": safe_v,
                            })
                    continue
                eligible_for_safe = [
                    dep_id for dep_id in dep_list
                    if (dep_id, eco, pkg) not in upgraded
                    and _version_key(eco, package_cache[dep_id][pkg_key]) < safe_key
                ]
                if eligible_for_safe:
                    score = sum(dep_crit[d] for d in eligible_for_safe)
                    spare_candidates.append((score, eco, pkg, safe_v, safe_key, eligible_for_safe))

        spare_candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
        for _, eco, pkg, safe_v, safe_key, dep_list in spare_candidates:
            if used_slots >= slots:
                break
            if eco == "plain":
                dep_id = dep_list[0]
                if (dep_id, eco, pkg) in upgraded:
                    continue
                upgraded.add((dep_id, eco, pkg))
                used_slots += 1
                upgrades.append({
                    "deployment_id": dep_id,
                    "ecosystem": eco,
                    "package": pkg,
                    "version": safe_v,
                })
            else:
                sk = (eco, pkg, safe_key)
                if sk in used_shared_slots:
                    continue
                added_any = False
                for dep_id in dep_list:
                    if (dep_id, eco, pkg) in upgraded:
                        continue
                    upgraded.add((dep_id, eco, pkg))
                    upgrades.append({
                        "deployment_id": dep_id,
                        "ecosystem": eco,
                        "package": pkg,
                        "version": safe_v,
                    })
                    added_any = True
                if added_any:
                    used_shared_slots.add(sk)
                    used_slots += 1

    return upgrades


def _valid_plan(store, day: int, slots: int, upgrades: Any) -> bool:
    """Recheck spec rules 3 and 4 with stage-2 slot costing, yanks and freezes."""
    try:
        if not isinstance(upgrades, list) or slots < 0:
            return False
        deployments = _deployments(store)
        advisories = _advisories(store)
        released_cache: dict[tuple[str, str], list[str]] = {}
        released_keys_cache: dict[tuple[str, str], set[Any]] = {}
        package_cache: dict[str, dict[tuple[str, str], str]] = {}
        eligible_cache: dict[str, bool] = {}
        seen: set[tuple[str, str, str]] = set()
        used_shared_slots: set[tuple[str, str, Any]] = set()
        plain_count = 0

        for upgrade in upgrades:
            if not isinstance(upgrade, dict):
                return False
            if set(upgrade) != {"deployment_id", "ecosystem", "package", "version"}:
                return False
            deployment_id = upgrade["deployment_id"]
            ecosystem = upgrade["ecosystem"]
            package = upgrade["package"]
            version = upgrade["version"]
            if not all(isinstance(value, str)
                       for value in (deployment_id, ecosystem, package, version)):
                return False
            if deployment_id not in deployments:
                return False
            if deployment_id not in eligible_cache:
                eligible_cache[deployment_id] = _eligible(store, deployment_id, day)
            if not eligible_cache[deployment_id]:
                return False
            triple = (deployment_id, ecosystem, package)
            if triple in seen:
                return False
            seen.add(triple)
            if deployment_id not in package_cache:
                package_cache[deployment_id] = _packages(store, deployment_id)
            pkg_key = (ecosystem, package)
            running = package_cache[deployment_id].get(pkg_key)
            if running is None:
                return False
            if pkg_key not in released_cache:
                rel = _released(store, ecosystem, package)
                released_cache[pkg_key] = rel
                released_keys_cache[pkg_key] = {_version_key(ecosystem, v) for v in rel}
            v_key = _version_key(ecosystem, version)
            if v_key not in released_keys_cache[pkg_key]:
                return False
            if not store.version_older(ecosystem, running, version):
                return False
            if ecosystem == "plain":
                plain_count += 1
            else:
                used_shared_slots.add((ecosystem, package, v_key))

        taken = plain_count + len(used_shared_slots)
        if taken > slots:
            return False

        if taken < slots:
            for row in store.open_exposure_rows() or []:
                deployment_id = row.get("deployment_id")
                advisory_id = row.get("advisory_id")
                ecosystem = row.get("ecosystem", "plain")
                package = row.get("package")
                if deployment_id not in deployments or package is None:
                    continue
                if deployment_id not in eligible_cache:
                    eligible_cache[deployment_id] = _eligible(store, deployment_id, day)
                if not eligible_cache[deployment_id]:
                    continue
                if (deployment_id, ecosystem, package) in seen:
                    continue
                if deployment_id not in package_cache:
                    package_cache[deployment_id] = _packages(store, deployment_id)
                pkg_key = (ecosystem, package)
                running = package_cache[deployment_id].get(pkg_key)
                if running is None:
                    continue
                advisory = advisories.get(advisory_id)
                if advisory is None:
                    continue
                ranges = advisory.get("ranges", row.get("ranges", []))
                if pkg_key not in released_cache:
                    rel = _released(store, ecosystem, package)
                    released_cache[pkg_key] = rel
                    released_keys_cache[pkg_key] = {_version_key(ecosystem, v) for v in rel}
                if any(store.version_older(ecosystem, running, version)
                       and not store.covered(ecosystem, version, ranges)
                       for version in released_cache[pkg_key]):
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
