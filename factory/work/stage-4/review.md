# Stage 4 review (Verifier)

R1: carry-over of stages 1-3 is checked by running the stage 1, 2 and 3 spec suites (copied into stage-4/tests/spec/; only two stale-scan assertions adapted to the 14-day rule) against the stage-4 service.
R2: pure convention on section numbering; I read the spec by its named sections and `stage-1.md` section numbers, nothing to run.
R3: structural sentence ("This stage has six parts"); checked by reading that each part (amendments/withdrawals, exploits found late, exposures over time and late scans, reading what was known, accepted risk, upgrades that fail and import) has tests in test_s4_amend, test_s4_exploit, test_s4_time, test_s4_late, test_s4_known, test_s4_accept, test_s4_plan, test_s4_import.
R4: introductory sentence of "Upgrades that fail"; its content is R39 and R40, tested in test_s4_plan.py (FailedUpgradeSpecTest).
R45: the policy is "a starting point, not a requirement" (section 14); not gradable by a spec test. Its effect (accepted exposures off the list) is the Optimiser's measurement in factory/work/stage-4/win-rule.md; the rule it must keep (R38) is tested by the randomised rule-4 oracle in test_s4_plan.py.

shipped: R5-R10, R11-R15, R16-R19, R22-R26, R30-R31, R35-R37, R46-R48
