# Builder A readings of numbers in stage 1 (values.md) - item 1-core

Format: `V<k>.<i> | op | number | unit | what it applies to`. Reading from spec alone, before opening verifier.md or optimiser.md.

| V | op | number | unit | applies to |
|---|---|---|---|---|
| V21.1 | >= | 0 | integer day | `day` on every state-changing request; 0 itself allowed |
| V25.1 | = | 7 | modulus | `d mod 7` must be one of a deployment's `windows` |
| V26.1 | = | 3 | components | a version has exactly MAJOR.MINOR.PATCH |
| V26.2 | <= | 9 | digits | max digits per version component |
| V26.3 | - | - | - | no leading zero in each component (0 itself allowed) |
| V26.4 | >= | 0 | component | 0 itself is a valid component |
| V32.1 | - | - | - | package regex: first char `[a-z0-9]` |
| V32.2 | - | - | - | package regex: following chars `[a-z0-9-]` |
| V32.3 | >= | 0 | chars | package name chars after the first |
| V32.4 | <= | 63 | chars | package name chars after the first (total length 1..64) |
| V33.1 | >= | 1 | chars | id min length (`team_id`, `deployment_id`, `advisory_id`) |
| V33.2 | <= | 64 | chars | id max length |
| V36.1 | - | - | - | cross-reference to section 12 (idempotency check point) |
| V36.2 | - | - | - | cross-reference to section 3 (stale_time check point) |
| V38.1 | - | - | - | reset example criticality value (illustrative) |
| V38.2 | - | - | - | reset example windows value (illustrative) |
| V38.3 | - | - | - | reset example criticality field position (illustrative) |
| V39.1 | >= | 1 | criticality | deployment criticality minimum |
| V39.2 | <= | 5 | criticality | deployment criticality maximum |
| V40.1 | >= | 0 | weekday | minimum window value (day mod 7) |
| V40.2 | <= | 6 | weekday | maximum window value; windows non-empty distinct |
| V42.1 | = | 0 | day | highest accepted day after reset |
| V48.1 | - | - | - | token example day (illustrative) |
| V48.2 | = | 200 | status | POST /tokens success status |
| V48.3 | - | - | - | token example day echo (illustrative) |
| V53.1 | - | - | - | release example day (illustrative) |
| V53.2 | = | 201 | status | POST /releases success status |
| V53.3 | - | - | - | release example day echo (illustrative) |
| V55.1 | - | - | - | advisory example severity (illustrative) |
| V55.2 | - | - | - | advisory example likelihood (illustrative) |
| V55.3 | - | - | - | advisory example day (illustrative) |
| V56.1 | >= | 1 | ranges | advisory `ranges` minimum count |
| V56.2 | <= | 10 | ranges | advisory `ranges` maximum count |
| V57.1 | >= | 0 | severity | minimum severity |
| V57.2 | <= | 100 | severity | maximum severity |
| V57.3 | >= | 0 | per mille | minimum likelihood |
| V57.4 | <= | 1000 | per mille | maximum likelihood |
| V60.1 | - | - | - | advisory response example severity (illustrative) |
| V60.2 | - | - | - | advisory response example published_day position (illustrative) |
| V60.3 | - | - | - | advisory response example published_day echo (illustrative) |
| V61.1 | - | - | - | exploited example day (illustrative) |
| V61.2 | = | 200 | status | POST /advisories/{id}/exploited success status |
| V61.3 | - | - | - | exploited example day echo (illustrative) |
| V64.1 | - | - | - | scan example day (illustrative) |
| V64.2 | = | 200 | status | POST /deployments/{id}/scans success status |
| V65.1 | - | - | - | duplicate package -> 422 |
| V67.1 | - | - | - | deployment response example criticality (illustrative) |
| V67.2 | - | - | - | deployment response example windows (illustrative) |
| V67.3 | - | - | - | deployment response example windows second value (illustrative) |
| V67.4 | - | - | - | deployment response example last_scan_day (illustrative) |
| V70.1 | - | - | - | change example day (illustrative) |
| V70.2 | - | - | - | change example criticality (illustrative) |
| V70.3 | - | - | - | change example windows value 1 (illustrative) |
| V70.4 | - | - | - | change example windows value 4 (illustrative) |
| V70.5 | = | 200 | status | POST /deployments/{id}/changes success status |
| V71.1 | - | - | - | cross-reference to section 4 for validation of change fields |
| V72.1 | - | - | - | cross-reference to section 11 for weights |
| V72.2 | - | - | - | cross-reference to section 10 for plans |
| V74.1 | - | - | - | cross-reference to section 1 rule 2 |
| V74.2 | - | - | - | cross-reference to §1 rule 2 (definition of exposure) |
| V75.1 | - | - | - | cross-reference to §1 rule 2 (open condition) |
| V76.1 | - | - | - | exposure example opened_day (illustrative) |
| V76.2 | - | - | - | exposure example fix_by (illustrative) |
| V78.1 | = | 7 | days | fix_by offset when severity >= 90 |
| V78.2 | >= | 90 | severity | threshold for +7 offset |
| V78.3 | = | 30 | days | fix_by offset when severity 70..89 |
| V78.4 | >= | 70 | severity | lower bound of 70..89 band (+30) |
| V78.5 | <= | 89 | severity | upper bound of 70..89 band (+30) |
| V78.6 | = | 90 | days | fix_by offset when severity 40..69 |
| V78.7 | >= | 40 | severity | lower bound of 40..69 band (+90) |
| V78.8 | <= | 69 | severity | upper bound of 40..69 band (+90) |
| V78.9 | = | 180 | days | fix_by offset when severity < 40 |
| V78.10 | < | 40 | severity | severity band receiving +180 |
| V83.1 | >= | 1 | exposures | `limit` minimum (default 100) |
| V83.2 | <= | 500 | exposures | `limit` maximum |
| V83.3 | = | 100 | exposures | `limit` default |
| V85.1 | = | 2 | ids | `after` must be two ids joined by `/` (one `/` separator) |
| V86.1 | - | - | - | plan example day (illustrative) |
| V86.2 | - | - | - | plan example slots (illustrative) |
| V86.3 | = | 201 | status | POST /plans success status |
| V86.4 | - | - | - | plan response example day echo (illustrative) |
| V86.5 | - | - | - | plan response example slots echo (illustrative) |
| V87.1 | >= | 0 | slots | plan `slots` minimum |
| V87.2 | <= | 1000 | slots | plan `slots` maximum |
| V91.1 | - | - | - | cross-reference to section 1 rule 1 |
| V91.2 | - | - | - | cross-reference to §1 rule 1 (plan does not change what runs) |
| V92.1 | - | - | - | cross-reference to section 8 (scanner reports) |
| V94.1 | = | 10 | multiplier | weight factor when advisory exploited_day <= d |
| V94.2 | = | 1 | multiplier | weight factor when not exploited by d |
| V94.3 | = | 5 | multiplier | weight factor when d > fix_by |
| V94.4 | = | 1 | multiplier | weight factor when d <= fix_by |
| V95.1 | - | - | - | cross-reference to section 8 (criticality on day d) |
| V97.1 | - | - | - | summary example day (illustrative) |
| V97.2 | - | - | - | summary example open_exposures (illustrative) |
| V97.3 | - | - | - | summary example overdue (illustrative) |
| V97.4 | - | - | - | summary example exploited_open (illustrative) |
| V97.5 | - | - | - | summary example risk (illustrative) |
| V100.1 | >= | 1 | characters | Idempotency-Key minimum length |
| V100.2 | <= | 200 | characters | Idempotency-Key maximum length |
| V104.1 | - | - | - | cross-reference to section 2 (restart) |
| V105.1 | - | - | - | cross-reference to section 12 (completed responses) |
