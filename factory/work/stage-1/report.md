# Stage 1 report

## Weakest points

From the top of `factory/work/stage-1/coverage.md` (138 requirements, 0 without a check, 0 never red, 12/12 faults caught):

- 82 of 138 requirements are not exercised by the shipped stage-1 sample tests; they are proven by the Verifier's spec-derived suite (`stage-1/tests/spec/`, 94 tests) and the fault check.
- 16 requirements are proven only against the `empty-service` control, not by a targeted fault patch: R1, R3, R11, R12, R13, R14, R15, R18, R19, R38, R39, R40, R41, R44, R45, R48, R52, R69, R116, R117, R118, R119. Most are declarative, resource-limit or review-only rules; their behaviour is checked by the spec suite and/or `check-stage` host+isolated runs, but no fault patch isolates them.
- The planner's default is `improved` (selected by the Optimiser's pre-committed win rule), with `EXPOSURE_PLANNER=reference` as the §14 baseline switch. Independent measurement on 5 decision seeds showed 5/5 lower loss and 0 rule violations; held-quarter performance is unverified in this package.

## Requirements not exercised by shipped tests

82 of 138: R1, R3, R10-R21, R23, R25-R33, R35-R42, R44, R45, R48-R52, R54, R56, R58, R62, R63, R65, R66, R68, R69, R73, R83-R85, R89, R101-R107, R108-R111, R113-R120, R126-R128, R131, R133-R138.
All have named spec-derived tests or explicit hand-check lines in `review.md`.

## Items, reviews and changes

- `1-core` (Builder A, `cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf`): domain store, validation, exposures, risk, persistence, idempotency storage, export/import. 1 review round; 49 core unit tests, 101 total unit tests passed. V42.1 reading wording aligned in `c3ca5c76fa54b2d1428db7001b419c758ab01d8b`.
- `1-http` (Builder B, `0e412e1358cb206a73dfc27560785e284d7d557a`): HTTP routes, auth/permission/check order, idempotency wrapper, Dockerfile, RUN.md. 2 review rounds: first `3f00dd6` rejected because the stdlib listen backlog (5) caused 50 concurrent requests to time out under the 1 s limit; fixed by `ExposureServer.request_queue_size = 128` and a regression test. 44 HTTP unit tests, 102 total unit tests passed.
- `1-planner` (Optimiser, `9e999d7cf0a1a05f951fa7c3ba401465a07545e0`): planner with reference and improved policies. 2 review rounds: first `78145a2` rejected because the default was still `reference`; fixed by making `improved` the default and locking it with a test. 9 planner unit tests passed.
- Verifier: spec-derived suite `stage-1/tests/spec/` (94 tests, 0 failed in clean Docker image), fault set 12/12 caught across 8 classes (controls empty-service and no-service), `review.md`, `faults.json`, `coverage.md`, and final `ACCEPT stage-1 341a64c1918dc98ad0bc6586f42e754b4ee14253`.

## Check results

- `factory/bin/check-stage 1 host` -> exit 0, shipped stage-1 checks 8 passed.
- `factory/bin/check-stage 1 isolated` -> exit 0, shipped stage-1 checks 8 passed.
- `python3 stage-1/tests/spec/run_spec.py` (clean copy, Docker image) -> exit 0, 94 passed.
- `factory/bin/fault-check 1 a20bd4154c0527f9b7758ee1a61b5375873968ce -- "python3 stage-1/tests/spec/run_spec.py"` -> exit 0, 12/12 faults caught.
- `factory/bin/stage-gate 1` -> exit 0, `STAGE-GATE OK`.

## Objective numbers

- Planner win rule committed before measurement at `da8859e`.
- Decision seeds 101, 202, 303, 404, 505 (world_1): small reference mean 188815.0 -> improved 125229.8 (5/5 wins, 0 violations, slowest 1.02 ms); medium reference 2431046.4 -> improved 1681044.6 (5/5 wins, 0 violations, slowest 1.35 ms); largest seed 101 reference 301626349 -> improved 122623352 (0 violations, slowest 38.45 ms).

## Open risks

- Stage 1 sample checks are only 3% of the graded suite; held quarters and the full concurrency/restart/volume matrix remain unverified until judging.
- Persistence uses snapshot + fsync WAL; SIGKILL restart was exercised in spec tests, but disk-full or directory fsync edge cases are not fault-injected.
- No human input was sought; interpretation decisions are recorded in `factory/work/stage-1/decisions.md`.
