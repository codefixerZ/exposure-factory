# Stage 3 report

Accepted by the Verifier at f9ec2ddd05b5c1d3fd22f24d753e311aca10d4dc. Stage-gate: 42 requirements, 0 without a check, 0 never red, 12/12 faults caught.

## Weakest points
- R1 and R2 (cross-reference and "three parts" sentences) are proven by hand only.
- Only red against an empty service (weak proof): R4 (record example), R28 (other query parameters together with `as_of`), R36 (required package without a release), R39 (a deployment's same-day upgrades together), R41 (walk the list again).
- Next weakest: R17, R18, R19, R22, R32, R40 are each red under only one fault/test.
- Faults no test caught: none (12/12 caught; both controls red).
- Shipped tests do not exercise 28 of 42 requirements; the 14 they touch are R3, R8, R10, R11, R13-R15, R23, R25-R27, R29, R34, R35. The 28 unexercised are the rest of the list in coverage.md.
- `graph.requirements_hold` is not called by the service (the planner checks rule 3 itself), so a fault there cannot change an answer.

## Items and rounds
- 3-core (Builder A): 1 review round. 3-graph (Builder B): 1. 3-http (Builder B): 2 (keep-alive fix after early refusals with an unread body). 3-planner (Optimiser): 1.
- 3-verify (spec tests, coverage, faults): oracle for requirements across ecosystems fixed once on the Verifier's side.

## Rejections by cause
- Readings differed for V3.1 and V23.1 (Builder B): fixed, readings check passes.
- HTTP keep-alive broke after an early refusal (3-http): drain the unread body, a996bc0.
- 1 spec-test oracle error (Verifier's own): compared package names instead of (ecosystem, package).
- Builder A's unit failure in the planner test (stage-2 test not adapted) belonged to 3-planner and was fixed there.

## Check results
- Spec suite (stage 1/2/3): 201/0 in a clean copy of d4c0554, docker.
- Shipped checks: stage 1 8, stage 2 12, stage 3 6 passed, 0 failed; host and isolated, exit 0.
- Unit: 159 pass (core 37, graph 17, http+dashboard 85, planner), trivial-tests OK.
- Fuzz of the planner guard: 2800 worlds x 5 slot settings x 2 policies vs a brute-force oracle: 0 breaks.

## Objective (win rule 626934f, committed before results d4c0554)
Seeds 101,202,303,404,505, `world_3.py`: improved beat the reference (starting policy) on all 5 seeds in all 9 cells (3 scenarios x 3 profiles), 0 violations, 0 timeouts. Mean loss reduction: small 17.5-22.8%, medium 58.5-62.3%, largest 49.4-66.7%. Default is `EXPOSURE_PLANNER=improved`. Per-call time rose (largest, 3 jobs in parallel: 0.66 s worst vs the 1 s limit). A first decision run had timeouts on largest; only latency was changed and the whole matrix was rerun.

## Open risks
- Largest-scenario planning time is 0.66 s worst case against a 1 s limit; a slower grader machine could exceed it. The guard falls back to a valid plan (0 fallbacks seen).
- Several requirements rest on a single test (R17-R19, R22, R32, R40).
