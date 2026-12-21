# Stage 3 review (Verifier)

R1: cross-reference sentence (§ numbers refer to stage-1.md, named sections to stage-2.md); nothing to run. Read against the two earlier specs while writing the tests: every §/section name used in the spec tests is taken from stage-1.md and stage-2.md.
R2: prose count ("three parts"); the three parts are covered by the tests of requirements/via/plans (R3-R22, R34-R42), reading the past (R23-R29) and the stage-2 import (R30-R33).
shipped: R3, R8, R10-R11, R13-R15, R23, R25-R27, R29, R34-R35
note: stage-3/graph.py requirements_hold is not called by the service (the planner checks rule 3 itself, core uses only via_map); a fault in it cannot change any answer, so the rule 3 faults were made in planner.py.
