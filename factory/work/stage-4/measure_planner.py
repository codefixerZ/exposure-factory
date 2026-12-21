"""Measure the stage-4 planner policies on world_4 quarters.

usage: measure_planner.py --seeds 7,19 --scenarios small,medium --profiles standard,shared
       --policies reference,improved [--parallel 3] [--snapshot DIR]
Each job starts a copy of stage-4 as a service, plays one quarter, prints loss and slowest call.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
TEST = pathlib.Path("/Users/kojca/darkfactory-run/kickoff/challenges/exposure/test")
SIZES = {
    "small": dict(deployments=24, teams=4, packages=14, advisories=40, days=30),
    "medium": dict(deployments=80, teams=8, packages=40, advisories=160, days=60),
}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def job(args):
    snapshot, policy, seed, scenario, profile = args
    sys.path.insert(0, str(TEST))
    import world_4  # noqa
    size = world_4.largest(profile) if scenario == "largest" else SIZES[scenario]
    quarter = world_4.make_quarter(seed, profile=profile, **size)
    port = free_port()
    data = tempfile.mkdtemp(prefix="meas-")
    env = dict(os.environ, PORT=str(port), DATA_DIR=data, EXPOSURE_PLANNER=policy)
    proc = subprocess.Popen([sys.executable, "-u", "app.py"], cwd=snapshot, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    out = {"policy": policy, "seed": seed, "scenario": scenario, "profile": profile}
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        service = world_4.Http(f"http://127.0.0.1:{port}")
        started = time.time()
        try:
            world = world_4.World(quarter, service, 4)
            world.play()
            out.update(loss=world.result.loss, slowest=round(service.slowest, 3))
        except Exception as error:  # noqa
            out.update(loss=None, broke=f"{type(error).__name__}: {error}"[:300],
                       slowest=round(service.slowest, 3))
        out["seconds"] = round(time.time() - started, 1)
        service.close()
    finally:
        proc.terminate()
        try:
            err = proc.communicate(timeout=5)[1].decode()[-600:]
        except Exception:  # noqa
            err = ""
        if "Traceback" in err or "planner" in err:
            out["stderr"] = err
        shutil.rmtree(data, ignore_errors=True)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", default="7,19,42,77,123")
    p.add_argument("--scenarios", default="small")
    p.add_argument("--profiles", default="standard")
    p.add_argument("--policies", default="reference,improved")
    p.add_argument("--parallel", type=int, default=3)
    p.add_argument("--snapshot", default=None)
    a = p.parse_args()
    snap = a.snapshot or tempfile.mkdtemp(prefix="snap-")
    if not a.snapshot:
        shutil.rmtree(snap)
        shutil.copytree(ROOT / "stage-4", snap, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    jobs = [(snap, pol, int(s), sc, pr) for sc in a.scenarios.split(",")
            for pr in a.profiles.split(",") for s in a.seeds.split(",")
            for pol in a.policies.split(",")]
    with concurrent.futures.ProcessPoolExecutor(a.parallel) as pool:
        results = list(pool.map(job, jobs))
    for r in results:
        print(json.dumps(r))
    by = {}
    for r in results:
        by.setdefault((r["scenario"], r["profile"], r["policy"]), []).append(r)
    print("--- summary: scenario profile policy | n | mean loss | worst loss | broke | slowest")
    for k, rows in sorted(by.items()):
        losses = [r["loss"] for r in rows if r["loss"] is not None]
        print(k, len(rows), round(sum(losses) / len(losses)) if losses else None,
              max(losses) if losses else None, sum(r["loss"] is None for r in rows),
              max(r["slowest"] for r in rows))


if __name__ == "__main__":
    main()
