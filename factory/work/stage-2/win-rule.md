# Win rule — 2-planner (stage 2)

## Objective
Lower the quarter's loss (§11, R112/R134 inherited; stage-2 R84/R85 starting policy)
produced by `stage-2/planner.py:build_plan(store, day, slots)` relative to the stage-2
reference policy, without breaking rules 3/4 with slot costing (R47-R52, R58, R64).

## Switch
`EXPOSURE_PLANNER` environment variable (or `policy=` argument):
- `reference` — stage-1 §14 adapted per R84/R85: rank open exposures on eligible
  deployments closable by some non-yanked newer release by weight desc, deployment_id,
  advisory_id; add the oldest closing version that keeps slot cost <= slots; skip
  exposures no such version closes.
- `improved` — candidate policy.

## Decision seeds (never used for exploration)
`101, 202, 303, 404, 505` — one `world_2.make_quarter(seed)` quarter per seed.

## Scenarios
1. **small**: `deployments=24, teams=4, packages=14, advisories=40, days=30`.
2. **medium**: `deployments=80, teams=8, packages=40, advisories=160, days=60`.
3. **largest**: `world_2.largest()` = `deployments=300, teams=20, packages=100, advisories=600, days=180` (decision run and final table only).
4. **against-the-assumption**: shared-slot packages in `wren`/`heron`/`crane` where multiple
   deployments can share one slot; a yanked version is the newest release; a deployment is
   frozen on the plan day; `slots=0`, `slots=1` (scarce), `slots` abundant. Also a package
   written differently across deployments (same canonical version) so shared-slot counting
   is exercised.

## Numbers watched (all seeds, mean and worst)
- Quarter loss (`World.result.loss`, §11) — lower is better.
- Score = `100 * (reference_loss - candidate_loss) / reference_loss` (same formula as
  `held.py:quarter_score`) — higher is better.
- Rule violations: `world_2.World.play()` / `world_2.audit()` exceptions — must be 0.
- Per-request time: slowest `POST /plans` — must stay under the 1 s spec limit (R18).
- Mean and worst planning time per call (Python-level) — informational.

## Win margin (fixed before measurement)
`improved` replaces `reference` as default only if on the 5 decision seeds:
- mean loss is lower than reference by **at least 2%** of reference mean loss;
- loss is lower on **at least 4 of 5** seeds;
- **worst-seed loss is not worse** than reference's worst-seed loss;
- **0** rule violations and 0 timeouts;
- Verifier's spec tests still pass.

Otherwise `reference` stays the default (a valid result).

## Exploration seeds (separate)
`7, 19, 42, 77, 123` on small and medium only. Largest run only for the final decision run
and final table.
