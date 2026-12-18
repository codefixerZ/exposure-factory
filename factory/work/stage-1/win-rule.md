# Win rule — 1-planner (stage 1)

## Objective
Lower the quarter's loss (§11, R134, R112) produced by the plan returned by
`stage-1/planner.py:build_plan(store, day, slots)` relative to the §14 starting policy,
without breaking §1 rules 3/4 (§10, R8, R9, R88, R90).

## Switch
`EXPOSURE_PLANNER` environment variable (or `policy=` argument to `build_plan`):
- `reference` — exact §14 starting policy (measured zero point; default until a candidate wins).
- `improved` — candidate policy.

## Decision seeds (never used for exploration)
`101, 202, 303, 404, 505` — one `world_1.make_quarter(seed)` quarter per seed.

## Scenarios
1. **standard-small**: `deployments=24, teams=4, packages=14, advisories=40, days=30`.
2. **standard-medium**: `deployments=80, teams=8, packages=40, advisories=160, days=60`.
3. **largest**: `world_1.largest()` = `deployments=300, teams=20, packages=100, advisories=600, days=180` (decision run and final table only).
4. **against-the-assumption (adversarial)**: a synthetic quarter where the newest released
   version is inside an older advisory's range while an intermediate version is outside it,
   and where two advisories on the same package need different fixed versions. Also
   `slots=0`, `slots=1` (scarce), and `slots >= actionable pairs` (abundant).

## Numbers watched (all seeds, mean and worst)
- Quarter loss (`World.result.loss`, §11) — lower is better.
- Score = `100 * (reference_loss - candidate_loss) / reference_loss` (same formula as
  `challenges/exposure/test/held.py:quarter_score`, computed against the reference policy on
  the same seed) — higher is better.
- Rule violations: `world_1.World.play()` / `world_1.audit()` exceptions — must be 0.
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
`7, 19, 42, 77, 123` on standard-small and standard-medium only. Largest run only for the
final decision run and final table.
