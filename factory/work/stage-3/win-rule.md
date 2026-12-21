# Win rule — 3-planner (stage 3)

## Objective
Lower the quarter's loss (§11, R112/R134 inherited; stage-3 R13/R15 and starting policy
R34/R35) produced by `stage-3/planner.py:build_plan(store, day, slots)` relative to the
stage-3 `reference` policy, without breaking rules 3/4 with requirements and slot costing
(R13-R22, R47-R52, R58, R64).

## Switch
`EXPOSURE_PLANNER` environment variable (or `policy=` argument):
- `reference` — stage-3 starting policy: §14 ranking (weight desc, deployment_id,
  advisory_id), add an upgrade only when rule 3 allows it and the version is the oldest
  closing version that rule 3 allows; re-walk after each add; when a walk adds nothing,
  take the first exposure a smallest legal set of upgrades of its deployment would close
  (rule 3 together, fewest upgrades), add it and walk again; stop when there is none.
- `improved` — candidate policy.

## Decision seeds (never used for exploration)
`101, 202, 303, 404, 505` — one `world_3.make_quarter(seed, ...)` quarter per seed.

## Scenarios
1. **small**: `deployments=24, teams=4, packages=14, advisories=40, days=30`.
2. **medium**: `deployments=80, teams=8, packages=40, advisories=160, days=60`.
3. **largest**: `world_3.largest()` = `deployments=300, teams=20, packages=100, advisories=600, days=180` (decision run and final table only).
4. **shared**: small/medium with `profile="shared"` (bundle waves with shared windows and
   requirements chains; a bundle may need 3 upgrades at once).
5. **staggered**: small/medium with `profile="staggered"` (bundle waves with staggered
   windows; only part of a cohort is eligible each day).
6. **against-the-assumption (adversarial)**: a synthetic quarter where an exposure on `libz`
   is closed only by moving both clients (`api`, `worker`) and `libz` together (3 slots),
   with 2 slots no set fits; yanked newest release; frozen deployment; slots=0/1/3/abundant;
   alternate version spellings sharing a canonical version; a requirement that no released
   version satisfies.

## Numbers watched (all seeds, mean and worst)
- Quarter loss (`World.result.loss`, §11) — lower is better.
- Score = `100 * (reference_loss - candidate_loss) / reference_loss` (same formula as
  `held.py:quarter_score`) — higher is better.
- Rule violations: `world_3.World.play()` / `world_3.audit()` exceptions — must be 0.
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
