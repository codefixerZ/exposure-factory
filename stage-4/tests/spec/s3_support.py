"""Support for the verifier's spec-derived Stage 3 tests (requires, via, plans, as_of, import)."""
from __future__ import annotations

from pathlib import Path

import spec_support as sp

_STAGE2: sp.Service | None = None


def stage2_svc() -> sp.Service:
    """Start (once) the frozen stage-2 service, the source of exports for the stage-3 import tests."""
    global _STAGE2
    if _STAGE2 is None:
        repo_root = Path(__file__).resolve().parents[3]
        _STAGE2 = sp.Service(stage_dir=repo_root / "stage-2", base_url_override="")
    return _STAGE2


def rq(package, introduced=None, fixed=None) -> dict:
    return {"package": package, "range": {"introduced": introduced, "fixed": fixed}}


def reset_body(deployments=None) -> dict:
    deps = deployments if deployments is not None else [
        {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
        {"deployment_id": "d2", "team_id": "t2", "criticality": 2, "windows": [1, 4]},
    ]
    return {
        "teams": [{"team_id": "t1", "token": sp.TEAM1}, {"team_id": "t2", "token": sp.TEAM2}],
        "deployments": deps,
        "feed_token": sp.FEED, "scanner_token": sp.SCANNER, "ops_token": sp.OPS,
    }


class S3Test(sp.SpecTest):

    def rel(self, package, version, day=0, requires=None, ecosystem=None, expect=201,
            key="auto", token=sp.FEED):
        body = {"package": package, "version": version, "day": day}
        if ecosystem is not None:
            body["ecosystem"] = ecosystem
        if requires is not None:
            body["requires"] = requires
        resp = self.s.post("/releases", body, token=token, key=key)
        self.assertEqual(resp.status, expect,
                         f"release {ecosystem or 'plain'} {package} {version} {requires}: "
                         f"{resp.status} {resp.text()[:400]}")
        return resp

    def exposures_by(self, query="", token=sp.OPS, key=("deployment_id", "advisory_id")) -> dict:
        resp = self.exposures(token, query)
        self.assertEqual(resp.status, 200, f"{query}: {resp.status} {resp.text()[:300]}")
        return {tuple(e[k] for k in key): e for e in resp.json()["exposures"]}

    def via_of(self, deployment_id="d1", token=sp.OPS) -> dict:
        """(ecosystem, package) -> via, for every exposure of the deployment."""
        resp = self.exposures(token, f"deployment_id={deployment_id}&limit=500")
        self.assertEqual(resp.status, 200, resp.text()[:300])
        out = {}
        for e in resp.json()["exposures"]:
            self.assertIn("via", e, f"exposure without via: {e}")
            out[(e["ecosystem"], e["package"])] = e["via"]
        return out

    def cover_all(self, running, day=0):
        """One advisory per (ecosystem, package) in `running`, covering every version below 9.0.0."""
        seen = set()
        for eco, pkg in running:
            if (eco, pkg) in seen:
                continue
            seen.add((eco, pkg))
            self.advisory(f"A-{eco}-{pkg}", pkg, [{"introduced": None, "fixed": "9.0.0"}],
                          severity=50, day=day, ecosystem=eco)
