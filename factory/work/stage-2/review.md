# Stage 2 review (Verifier)

Spec tests: `stage-2/tests/spec/` (`python3 stage-2/tests/spec/run_spec.py`), 129 tests, every R1-R91 named in at least one `s2_r<k>` test.
Stage-1 behaviour is re-tested through the stage-2 service (records now carry `"ecosystem": "plain"`).
Plan rules 3/4 counted in slots are checked by an independent oracle over 250 generated worlds (fixed seed 20260807).

R1: section-reference note only; the §-numbers used by the tests are those of stage-1.md.
R2: structural sentence (six parts); each part has its own tests (ecosystems, shared slots, yanks, freezes, import, dashboard).
R3: structural sentence; covered by the ecosystem and version tests.
R84: the §14 policy is a starting point; plans are checked against rules 3/4 (slots), not against the policy ranking. R85 is checked for the "release as released" spelling and legality only.
R90: `test_s2_r68_r90_dashboard_public_html_no_external_hosts` scans the served page for any http(s) reference to a host other than the service.

shipped: R5-R9, R14-R52, R53-R58, R59-R61, R68-R75, R84-R85
