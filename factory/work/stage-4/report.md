# Stage 4 report

Outcome: accepted. `ACCEPT stage-4 9cba0a43abbe6963dc4a350b6552ffe646f5149d`; `factory/bin/stage-gate 4` OK.

## Weakest points (top of coverage.md)

- R1-R4 (stage-continuity and framing sentences) are proven by hand only (review), no spec test.
- R27 (`known` with `as_of`), R43 (a response completed before the import is repeated exactly), R21, R39, R40, R28: each red only against the empty-service control, 1-5 tests each. No fault of the 12 targeted them specifically; a subtle error in the replay (`known`) would be caught only by those few tests.
- R32 (unknown deployment or another team's is 404 for acceptances): red under a fault only, 2 tests, not in shipped tests.
- R45 (starting policy leaves accepted exposures off) is a starting point, not gradable; checked through the rule-4 oracle (R38), not against a fixed expected plan.
- Faults no test caught: none; 12/12 caught plus 2 controls (limit 3/3, order 1/1, refusal 2/2, repeat 1/1, rule 3/3, state 1/1, time 1/1).

## Requirements the shipped tests do not exercise

20 of 48: R1, R2, R3, R4, R20, R21, R27, R28, R29, R32, R33, R34, R38, R39, R40, R41, R42, R43, R44, R45. They are covered only by the Verifier's spec tests (or by hand for R1-R4).

## Items, rounds, rejections

- 4-core (Builder A): amendments, withdrawals, `since`, moments, late scans, `known`, acceptances, stage-3 import, journal persistence. 9737f0099e0c0529e2b93925cdd78f7aec9d072d. 1 review round, 0 REJECT.
- 4-http (Builder B): routes, validation order, dashboard, Dockerfile, RUN.md. 594b03b11067acedb2a17ab166e5489683654461. 1 review round, 0 REJECT.
- 4-planner (Optimiser): planner with accepted exposures, rule 3/4 with requirements. e5cb50151aeb8e433fc30b7a47f9b4bc77639d98. 1 review round, 0 REJECT.
- 4-verify: spec tests `test_s4_*`, coverage, 12 faults + 2 controls, review.
- Rejections: none. Corrections that did happen: Builder A's V22.1 reading (`>=` 14) changed to `<=` 14 at the Verifier's request; four Verifier test adaptations (wrong `/summary` token, unwrapped advisory in the import test, pinned planner version) fixed in cb7fb95; the Optimiser's first decision run had one improved call over 1 s, so only latency was fixed and the full matrix redone.

## Checks

- Verifier spec suite (stage 1-4): 318 run, 0 failures (at e5cb501; later commits test-only).
- `factory/bin/check-stage 4`: pass, host and isolated.
- Faults: 12/12 caught, 2 controls behave as expected.
- Unit tests: test_planner 27 passed; `trivial-tests` OK.

## Objective (planner)

Win rule aff6e299b9345b336acfbe4d1de8550eb466f7aa committed before measuring. Decision seeds 101, 202, 303, 404, 505 on `world_4`. Improved beats reference in 5/5 seeds in all 12 cells (small, medium, largest x default, shared, staggered, ...); loss gain 17.7-62.9%; slowest improved call 0.558 s; fuzz 0 breaks. Default of `EXPOSURE_PLANNER` is `improved`.

## Open risks

- `known` replay and import repeat (R27, R43) rest on few tests.
- Win rule is measured on the simulator's quarters; the hidden test quarters may differ.
- No outbound-network run beyond the isolated check.
