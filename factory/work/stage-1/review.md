# Stage 1 review (Verifier)

Spec-derived tests live in `stage-1/tests/spec/` (run with `python3 stage-1/tests/spec/run_spec.py`).
Every requirement R1-R138 has at least one named spec test. Requirements that cannot be tested
automatically are recorded below.

R1: reviewed the stage-1 source and commits; original implementation, no source code, API documentation or schemas from existing products in this domain were used.
R3: only the HTTP API is delivered and exercised; no other interface is required or checked.
R4: the service does not run the fleet; deployments change only via scans and plan upgrades are reported by scans.
R11: `stage-1/Dockerfile` and `stage-1/RUN.md` exist; the Dockerfile builds and the image starts without manual setup (run by the spec harness and by `stage-1/tests/spec/run_spec.py`).
R12: `factory/bin/check-stage` builds the submitted Dockerfile, starts the image with `-e PORT=<port>` and a port mapping, and exercises only HTTP.
R13: CPU 2 vCPU is a harness environment limit; service is a single light HTTP process, checked in stage host/isolated modes.
R14: Memory 3 GiB is a harness environment limit; checked in stage host/isolated modes and by the volume/data-size tests.
R15: Start to first healthy response <= 60 s: `run_spec.py` waits up to 60 s for `GET /health` 200; check-stage measures startup in host/isolated modes.
R17: Data volume limits (20 teams, 300 deployments, 100 packages, 3000 releases, 600 advisories, 30 packages per deployment, 180 days): data structures have no lower caps; tests exercise 120 advisories on one deployment, high exact arithmetic and 50 concurrent requests; full volume is exercised by the harness.
R18: Per-request timeout 1 s (10 s for `POST /_test/reset` and `POST /_test/import`): measured by check-stage host/isolated mode; the spec support uses the spec's timeouts.
R19: Outbound network is available during `docker build` and none at run time: Dockerfile needs no runtime downloads and the service makes no outbound calls (review + isolated check).
R34: `GET /health` returns `200` once the service is ready: checked by `test_s1_r34_r15_health_ready_200`, `test_s1_r11_r12_dockerfile_runmd_and_http_start` and by the runner's readiness gate.
R108: Section 14's starting policy is explicitly a starting point, not a requirement (R137); plans are checked against rules 3 and 4 of section 1 instead.
R109: Section 14's ranking/tie order is part of the non-required starting policy; plan output is not forced to that policy.
R110: Section 14's oldest-closing-version choice is part of the non-required starting policy; tests check upgrades are released, newer and close exposures (R8, R9, R90).
R111: Section 14's stop rule is part of the non-required starting policy; tests check the required at-most-`slots` bound (R8, R9).
R112: Quarter loss is the simulator's multi-day objective; no loss endpoint is required. Daily risk is tested through `GET /summary` (R94, R99, R134).
R113: Which upgrades go on the plan is the service's decision; tests accept any plan that satisfies rules 3 and 4 and the closing condition (R8, R9, R90).
R116: Vulnerability scanning, exploit detection, installing software and notifying people are out of scope; the service only exposes the HTTP API and tests exercise only it.
R118: Disk is kept across a restart of the container: verified by SIGKILL restart tests (R20, R104, R120) and harness volume settings.
R119: Runtime networking has no outbound access; verified by the isolated stage check and by the service making no outbound calls.
R120: Disk kept across restart of the container: verified by `test_s1_r20_r120_state_survives_kill_restart` and harness volume settings.
R129: The scanner is external; the service's contract is the scan endpoint and the scanner reports the result (R92); packages need no release for an advisory (R129 test).
R132: What runs changes in the world through a team's execution of a plan upgrade or its own deploy; the service learns this only through scans: tested that a plan does not change runs (R91) and a scan reporting the planned upgrade closes the exposure (R92).

fault empty-service--all: control, not a fault (empty success service; not in caught rate)
fault no-service--all: control, not a fault (service exits at start; not in caught rate)

shipped: R2, R4-R9, R22, R24, R34, R43, R46, R47, R53, R55, R57, R59-R61, R64, R67, R70-R72, R74-R82, R86-R88, R90-R92, R93-R99, R100, R112, R121-R125, R129, R130, R132
