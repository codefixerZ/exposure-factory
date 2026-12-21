# Win rule — 4-planner (stage 4)

## Objective
Lower the quarter's loss (§11 with stage-4 accepted risk and revised advisories; the quarter
is played by `world_4.World`, read-only in the kickoff test dir) produced by
`stage-4/planner.py:build_plan(store, day, slots)` relative to the `reference` policy
(R45: the stage-3 starting policy with every open exposure accepted on the plan's day left
off the list), without breaking rules 3/4 with requirements and slot costing; rule 4 does
not count an exposure accepted on the plan's day (R38). The leaving-off applies to BOTH
policies, so the comparison isolates the choosing policy.

## Switch
`EXPOSURE_PLANNER` environment variable (or `policy=` argument):
- `reference` — stage-3 starting policy (with accepted exposures left off the list): §14 ranking (weight desc, deployment_id,
  advisory_id), add an upgrade only when rule 3 allows it and the version is the oldest
  closing version that rule 3 allows; re-walk after each add; when a walk adds nothing,
  take the first exposure a smallest legal set of upgrades of its deployment would close
  (rule 3 together, fewest upgrades), add it and walk again; stop when there is none.
- `improved` — candidate policy.

## Decision seeds (never used for exploration)
`101, 202, 303, 404, 505` — one `world_4.make_quarter(seed, ...)` quarter per seed (same seeds as stage 3's decision run; the quarters differ because stage 4's generator and `play` key differ).

## Scenarios
1. **small**: `deployments=24, teams=4, packages=14, advisories=40, days=30`.
2. **medium**: `deployments=80, teams=8, packages=40, advisories=160, days=60`.
3. **largest**: `world_3.largest()` = `deployments=300, teams=20, packages=100, advisories=600, days=180` (decision run and final table only).
4. **shared**: all three sizes with `profile="shared"` (bundle waves with shared windows and
   requirements chains; a bundle may need 3 upgrades at once).
5. **staggered**: all three sizes with `profile="staggered"`.
6. **interrupted** (against the assumption that a plan is carried out): all three sizes with
   `profile="interrupted"`: half of the teams cannot carry out upgrades for 4 days at a time,
   plus 10% of upgrades fail anywhere, plus 8% late scans and 15% acceptances.
7. **against-the-assumption (adversarial, unit/fuzz level)**: a synthetic world where an exposure on `libz`
   is closed only by moving both clients (`api`, `worker`) and `libz` together (3 slots),
   with 2 slots no set fits; yanked newest release; frozen deployment; slots=0/1/3/abundant;
   alternate version spellings sharing a canonical version; a requirement that no released
   version satisfies; acceptances covering the highest-weight exposures, acceptances starting
   tomorrow or ended yesterday, and an acceptance covering an exposure that another exposure's
   upgrade closes anyway (rule 4 must not count the accepted one; the guard must agree).
   Checked by `factory/work/stage-4/fuzz_planner.py` (>= 300 worlds, slots 0/1/just short/
   enough/plenty) and by the unit tests.

## Numbers watched (all seeds, mean and worst)
- Quarter loss (`World.result.loss`, §11) — lower is better.
- Score = `100 * (reference_loss - candidate_loss) / reference_loss` (same formula as
  `held.py:quarter_score`) — higher is better.
- Rule violations: `world_4.World.play()` / `world_4.audit()` exceptions — must be 0.
- Per-request time: slowest `POST /plans` — must stay under the 1 s spec limit (R18).
- Mean and worst planning time per call (Python-level) — informational.

## Win margin (fixed before measurement)
`improved` replaces `reference` as default only if on the 5 decision seeds:
- mean loss is lower than reference by **at least 2%** of reference mean loss;
- loss is lower on **at least 4 of 5** seeds;
- **worst-seed loss is not worse** than reference's worst-seed loss;
- **0** rule violations and 0 timeouts;
- Verifier's spec tests still pass.

The margin holds per cell (size x profile) AND over all cells together; a cell where `improved`
fails the margin is reported as such, and the default decision follows the all-cells rule only
if no cell has a worse mean loss than `reference` (any such cell keeps `reference` the default).

Otherwise `reference` stays the default (a valid result).

## Exploration seeds (separate)
`7, 19, 42, 77, 123` on small and medium only (all four profiles). Largest run only for the final decision run
and final table.
