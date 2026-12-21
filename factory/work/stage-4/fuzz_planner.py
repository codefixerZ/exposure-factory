"""Guard fuzz for stage-4/planner.py: random small worlds with acceptances, slots at 0, 1, just short, enough, plenty.

  factory/.venv/env/bin/python factory/work/stage-4/fuzz_planner.py [--cases 400] [--seed 1]

For each world and slot count both policies run. The answer is recounted by a brute force
written here (rule 3 with requirements, slot cost, rule 4 by enumerating every set of one
deployment's upgrades), independent of the planner's own search. Counts how often the
improved policy's own answer was invalid (a guard step-in = a bug in the choosing code).
"""
import argparse
import itertools
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "stage-4"))
sys.path.insert(0, str(ROOT / "stage-4" / "tests" / "unit"))

import planner  # noqa: E402
import versions  # noqa: E402
from test_planner import FakeStore, exposure  # noqa: E402

ECOS = ["plain", "wren", "heron", "crane"]


def spell(eco, major, minor):
    if eco in ("heron", "crane") and minor == 0 and random.random() < 0.5:
        return f"{major}"
    return f"{major}.{minor}.0" if eco in ("plain", "wren") else f"{major}.{minor}"


def make_world(rng):
    random.seed(rng.random())
    eco = rng.choice(ECOS)
    packages = [f"p{i}" for i in range(rng.randint(2, 4))]
    releases = {}
    for pkg in packages:
        count = rng.randint(2, 5)
        releases[(eco, pkg)] = [spell(eco, 1, i) for i in range(count)]
    yanked = {}
    for pkg in packages:
        if rng.random() < 0.25 and len(releases[(eco, pkg)]) > 2:
            yanked[(eco, pkg)] = [releases[(eco, pkg)][-1]]
    # requirements: some versions require another package in a range
    requires = {}
    for pkg in packages:
        for index, ver in enumerate(releases[(eco, pkg)]):
            if rng.random() < 0.45:
                other = rng.choice([p for p in packages if p != pkg])
                top = len(releases[(eco, other)])
                low = rng.randint(0, top - 1)
                high = rng.randint(low + 1, top)
                rng_row = {"introduced": releases[(eco, other)][low],
                           "fixed": releases[(eco, other)][high] if high < top and rng.random() < 0.8 else None}
                requires[(eco, pkg, ver)] = [{"package": other, "range": rng_row}]
    advisories = {}
    for i in range(rng.randint(1, 3)):
        pkg = rng.choice(packages)
        vs = releases[(eco, pkg)]
        low = rng.randint(0, len(vs) - 1)
        high = rng.randint(low + 1, len(vs))
        advisories[f"A{i}"] = {
            "ecosystem": eco, "package": pkg,
            "ranges": [{"introduced": vs[low], "fixed": vs[high] if high < len(vs) else None}],
            "severity": rng.choice([10, 30, 50, 80]), "likelihood": rng.randint(0, 3),
            "exploited_day": rng.choice([None, None, 0])}
    deployments, running, freezes = {}, {}, {}
    for i in range(rng.randint(2, 5)):
        dep = f"d{i}"
        deployments[dep] = {"criticality": rng.randint(1, 5),
                            "windows": [0] if rng.random() < 0.85 else [3]}
        if rng.random() < 0.12:
            freezes[dep] = [(0, 3)]
        chosen = rng.sample(packages, rng.randint(1, len(packages)))
        running[dep] = {(eco, p): rng.choice(releases[(eco, p)][:-1]) for p in chosen}
    store = FakeStore(deployments=deployments, advisories=advisories, releases=releases,
                      yanked=yanked, freezes=freezes, running=running, requires=requires)
    rows = []
    for dep, pkgs in running.items():
        for (e, pkg), ver in pkgs.items():
            for adv_id, adv in advisories.items():
                if adv["package"] == pkg and versions.covered(e, ver, adv["ranges"]):
                    rows.append(exposure(dep, adv_id, e, pkg, ver, fix_by=rng.choice([5, 30])))
    store._exposures = rows
    for row in rows:
        roll = rng.random()
        if roll < 0.25:
            store._accepted.append((row["deployment_id"], row["advisory_id"], 0, rng.choice([0, 5])))
        elif roll < 0.32:
            store._accepted.append((row["deployment_id"], row["advisory_id"], 1, 9))
        elif roll < 0.38:
            store._accepted.append((row["deployment_id"], row["advisory_id"], -5, -1))
    return store, eco


def legal(store, eco, dep, moves, run):
    """Rule 3 requirement check on the post-upgrade state, written independently."""
    after = dict(run)
    after.update(moves)
    for pkg, ver in moves.items():
        for row in store.requires_of(eco, pkg[1], ver):
            have = after.get((eco, row["package"]))
            if have is None or not versions.covered(eco, have, [row["range"]]):
                return False
    for pkg, ver in run.items():
        if pkg in moves:
            continue
        for row in store.requires_of(eco, pkg[1], ver):
            if (eco, row["package"]) in moves and not versions.covered(
                    eco, moves[(eco, row["package"])], [row["range"]]):
                return False
    return True


def recount(store, eco, day, slots, plan):
    """Return a list of rule breaks of ``plan`` found by brute force."""
    problems = []
    if len(plan) and slots == 0:
        problems.append("upgrades with zero slots")
    seen = set()
    by_dep = {}
    for u in plan:
        key = (u["deployment_id"], u["ecosystem"], u["package"])
        if key in seen:
            problems.append("duplicate")
        seen.add(key)
        dep = u["deployment_id"]
        if not store.eligible(dep, day):
            problems.append("not eligible")
        run = store.deployment_packages(dep).get((u["ecosystem"], u["package"]))
        if run is None or not versions.version_older(eco, run, u["version"]):
            problems.append("not newer")
        if not any(versions.same_version(eco, u["version"], v)
                   for v in store.released_versions(eco, u["package"])):
            problems.append("not released/yanked")
        by_dep.setdefault(dep, {})[(eco, u["package"])] = u["version"]
    for dep, moves in by_dep.items():
        if not legal(store, eco, dep, moves, store.deployment_packages(dep)):
            problems.append("requirement broken")
    cost = planner.slot_cost(plan)
    if cost > slots:
        problems.append(f"cost {cost} > slots {slots}")
        return problems
    if cost < slots:
        for dep in store.deployments:
            if not store.eligible(dep, day):
                continue
            run = store.deployment_packages(dep)
            open_rows = [r for r in store.open_exposure_rows() if r["deployment_id"] == dep
                         and not store.accepted_on(dep, r["advisory_id"], day)]
            if not open_rows:
                continue
            keys = [k for k in run if (dep, k[0], k[1]) not in seen]
            options = []
            for k in keys:
                newer = [v for v in store.released_versions(eco, k[1])
                         if versions.version_older(eco, run[k], v)]
                options.append([None] + newer)
            for combo in itertools.product(*options):
                moves = {k: v for k, v in zip(keys, combo) if v is not None}
                if not moves:
                    continue
                if not legal(store, eco, dep, {**by_dep.get(dep, {}), **moves}, run):
                    continue
                if planner.slot_cost(plan + [
                        {"deployment_id": dep, "ecosystem": k[0], "package": k[1], "version": v}
                        for k, v in moves.items()]) > slots:
                    continue
                for row in open_rows:
                    k = (row["ecosystem"], row["package"])
                    adv = store.advisories[row["advisory_id"]]
                    if k in moves and not versions.covered(eco, moves[k], adv["ranges"]):
                        problems.append(f"rule 4: {dep} {moves} closes {row['advisory_id']}")
                        return problems
    return problems


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=int, default=400)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    stats = {p: {"runs": 0, "breaks": 0, "guard": 0, "exc": 0} for p in planner.POLICIES}
    scarce = {"zero": 0, "one": 0, "short": 0, "exact": 0, "plenty": 0}
    first_bad = []
    for _ in range(args.cases):
        store, eco = make_world(rng)
        base = planner.build_plan(store, 0, 50, policy="reference")
        need = planner.slot_cost(base)
        for label, slots in (("zero", 0), ("one", 1), ("short", max(need - 1, 0)),
                             ("exact", need), ("plenty", need + 5)):
            scarce[label] += 1
            for policy in planner.POLICIES:
                stats[policy]["runs"] += 1
                try:
                    if policy == "improved":
                        own = planner._improved_plan(store, 0, slots)
                        if not planner._valid_plan(store, 0, slots, own):
                            stats[policy]["guard"] += 1
                            first_bad.append(("guard", label, slots, own))
                    answer = planner.build_plan(store, 0, slots, policy=policy)
                except Exception as error:
                    stats[policy]["exc"] += 1
                    first_bad.append(("exception", policy, repr(error)))
                    continue
                problems = recount(store, eco, 0, slots, answer)
                if problems:
                    stats[policy]["breaks"] += 1
                    first_bad.append((policy, label, slots, problems[:2]))
    print("cases", args.cases, "slot settings", scarce)
    for policy, row in stats.items():
        print(policy, row)
    for item in first_bad[:5]:
        print("BAD", item)
    bad = any(r["breaks"] or r["exc"] or r["guard"] for r in stats.values())
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
