"""Support for the verifier's spec-derived Stage 4 tests: helpers and an independent model.

The model below is written from the stage-4 sentences alone (moments, ordering by day then
acceptance order, ranges and severity by moment, acceptances, `known` as a cut of the
accepted-request journal). It shares no code with the service.
"""
from __future__ import annotations

from pathlib import Path

import spec_support as sp
from s3_support import S3Test, rq, reset_body  # noqa: F401  (re-exported)

_STAGE3: sp.Service | None = None


def stage3_svc() -> sp.Service:
    """Start (once) the frozen stage-3 service, the source of exports for the stage-4 import tests."""
    global _STAGE3
    if _STAGE3 is None:
        repo_root = Path(__file__).resolve().parents[3]
        _STAGE3 = sp.Service(stage_dir=repo_root / "stage-3", base_url_override="")
    return _STAGE3


def fix_days(severity: int) -> int:
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    if severity >= 40:
        return 90
    return 180


def vt(text: str) -> tuple:
    return tuple(int(x) for x in text.split("."))


def inside(version: str, rng: dict) -> bool:
    v = vt(version)
    lo, hi = rng["introduced"], rng["fixed"]
    return (lo is None or v >= vt(lo)) and (hi is None or v < vt(hi))


def covers(ranges: list, version: str) -> bool:
    return any(inside(version, r) for r in ranges)


class Model:
    """The service as the stage-4 spec describes it, for plain-ecosystem worlds without requirements."""

    def __init__(self, criticality: dict):
        self.crit0 = dict(criticality)
        self.j: list[dict] = []
        self.highest = 0

    def add(self, **entry) -> None:
        self.j.append(entry)
        self.highest = max(self.highest, entry["day"])

    def published(self) -> dict:
        return {r["id"]: r for r in self.j if r["kind"] == "adv"}

    def withdrawn(self) -> set:
        return {r["id"] for r in self.j if r["kind"] == "withdraw"}

    def exploited_day(self, advisory_id):
        days = [r["eday"] for r in self.j if r["kind"] == "flag" and r["id"] == advisory_id]
        return days[0] if days else None

    def view(self, as_of=None, known=None):
        """(exposure records, summary) for day `as_of` as known at the end of day `known`."""
        journal = self.j
        if known is not None:
            for i, r in enumerate(journal):
                if r["day"] > known:
                    journal = journal[:i]
                    break
        if as_of is None:
            as_of = self.highest
        order = sorted(((r["day"], i, r) for i, r in enumerate(journal) if r["day"] <= as_of),
                       key=lambda t: (t[0], t[1]))
        advs: dict = {}
        runs: dict = {}
        crit = dict(self.crit0)
        accepts: list = []
        opened: dict = {}
        for day, _, r in order:
            kind = r["kind"]
            if kind == "adv":
                advs[r["id"]] = {"pkg": r["pkg"], "ranges": r["ranges"], "sev": r["sev"], "gone": False}
            elif kind == "amend":
                a = advs[r["id"]]
                if r["ranges"] is not None:
                    a["ranges"] = r["ranges"]
                if r["sev"] is not None:
                    a["sev"] = r["sev"]
            elif kind == "withdraw":
                advs[r["id"]]["gone"] = True
            elif kind == "scan":
                runs[r["dep"]] = dict(r["pkgs"])
            elif kind == "change":
                crit[r["dep"]] = r["crit"]
            elif kind == "accept":
                accepts.append((r["dep"], r["adv"], day, r["until"]))
            holds = {(d, aid) for d, run in runs.items() for aid, a in advs.items()
                     if not a["gone"] and a["pkg"] in run and covers(a["ranges"], run[a["pkg"]])}
            for key in list(opened):
                if key not in holds:
                    del opened[key]
            for key in holds:
                opened.setdefault(key, day)
        flags = {r["id"]: r["eday"] for r in journal if r["kind"] == "flag"}
        records = []
        summary = {"day": as_of, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}
        for (dep, aid), start in sorted(opened.items()):
            a = advs[aid]
            fix_by = start + fix_days(a["sev"])
            eday = flags.get(aid)
            exploited = eday is not None and eday <= as_of
            until = [u for (d, x, frm, u) in accepts if d == dep and x == aid and frm <= as_of <= u]
            accepted_until = max(until) if until else None
            overdue = as_of > fix_by and accepted_until is None
            records.append({
                "deployment_id": dep, "advisory_id": aid, "ecosystem": "plain", "package": a["pkg"],
                "version": runs[dep][a["pkg"]], "via": [a["pkg"]], "opened_day": start,
                "fix_by": fix_by, "exploited": exploited, "overdue": overdue,
                "accepted_until": accepted_until})
            summary["open_exposures"] += 1
            summary["overdue"] += 1 if overdue else 0
            summary["exploited_open"] += 1 if exploited else 0
            if accepted_until is None:
                summary["risk"] += (crit[dep] * a["sev"] * (10 if exploited else 1)
                                    * (5 if as_of > fix_by else 1))
        return records, summary


class S4Test(S3Test):

    def amend(self, advisory_id="A1", day=0, ranges=None, severity=None, expect=200,
              token=sp.FEED, key="auto", **extra):
        body = {"day": day}
        if ranges is not None:
            body["ranges"] = ranges
        if severity is not None:
            body["severity"] = severity
        body.update(extra)
        resp = self.s.post(f"/advisories/{advisory_id}/amendments", body, token=token, key=key)
        self.assertEqual(resp.status, expect, f"amend {advisory_id} {body}: {resp.status} {resp.text()[:400]}")
        return resp

    def withdraw(self, advisory_id="A1", day=0, expect=200, token=sp.FEED, key="auto"):
        resp = self.s.post(f"/advisories/{advisory_id}/withdrawal", {"day": day}, token=token, key=key)
        self.assertEqual(resp.status, expect, f"withdraw {advisory_id}: {resp.status} {resp.text()[:400]}")
        return resp

    def flag_since(self, advisory_id="A1", day=0, since=None, expect=200, token=sp.FEED, key="auto"):
        body = {"day": day}
        if since is not None:
            body["since"] = since
        resp = self.s.post(f"/advisories/{advisory_id}/exploited", body, token=token, key=key)
        self.assertEqual(resp.status, expect, f"flag {advisory_id} {body}: {resp.status} {resp.text()[:400]}")
        return resp

    def accept(self, deployment_id="d1", advisory_id="A1", until=0, day=0, expect=201,
               token=sp.OPS, key="auto"):
        body = {"deployment_id": deployment_id, "advisory_id": advisory_id, "until": until, "day": day}
        resp = self.s.post("/acceptances", body, token=token, key=key)
        self.assertEqual(resp.status, expect, f"accept {body}: {resp.status} {resp.text()[:400]}")
        return resp

    def read(self, path, as_of=None, known=None, extra="", token=sp.OPS, expect=200):
        query = []
        if as_of is not None:
            query.append(f"as_of={as_of}")
        if known is not None:
            query.append(f"known={known}")
        if extra:
            query.append(extra)
        url = path + ("?" + "&".join(query) if query else "")
        resp = self.s.get(url, token=token)
        self.assertEqual(resp.status, expect, f"GET {url}: {resp.status} {resp.text()[:400]}")
        return resp.json()

    def expo(self, as_of=None, known=None, extra="", token=sp.OPS) -> dict:
        """(deployment_id, advisory_id) -> exposure record."""
        body = self.read("/exposures", as_of, known, ("limit=500&" + extra).rstrip("&"), token)
        return {(e["deployment_id"], e["advisory_id"]): e for e in body["exposures"]}

    def summ(self, as_of=None, known=None) -> dict:
        return self.read("/summary", as_of, known)

    def bad_read(self, path, query, token=sp.OPS):
        self.err(self.s.get(f"{path}?{query}", token=token), 422, "validation_failed")

    def setup_libz(self, severity=50, scan_day=4, version="1.0.0", ranges=None, advisory_day=0):
        """libz 1.0.0 .. 1.3.0 released; A1 over [1.0.0, 1.2.0) unless given; d1 scanned at `scan_day`."""
        for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
            self.release("libz", v, day=0)
        self.advisory("A1", "libz", ranges or [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                      severity=severity, likelihood=100, day=advisory_day)
        if scan_day is not None:
            self.scan("d1", [{"package": "libz", "version": version}], day=scan_day)
