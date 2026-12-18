# Builder A readings of numbers in stage 1 (values.md) - item 1-core

Format: `V<k>.<i> | op | number | unit | what it applies to`. Written from the spec before opening any other seat's file; unit wording later aligned with the verifier's NOTE (no value or op changed).

| V | op | number | unit | applies to |
|---|---|---|---|---|
| V21.1 | >= | 0 | integer day | every state-changing request carries day, integer 0 or more |
| V25.1 | = | 7 | modulus | d mod 7 in deployment windows |
| V26.1 | = | 3 | integer | version has three non-negative integer components |
| V26.2 | <= | 9 | digits | digits per version component |
| V26.3 | - | - | - | no leading zero in a version component |
| V26.4 | >= | 0 | component | 0 itself is allowed as a version component |
| V32.1 | - | - | - | package-name regex first character class |
| V32.2 | - | - | - | package-name regex later character class |
| V32.3 | >= | 0 | characters | package name characters after the first |
| V32.4 | <= | 63 | characters | package name characters after the first |
| V33.1 | >= | 1 | characters | id length minimum |
| V33.2 | <= | 64 | characters | id length maximum |
| V36.1 | - | - | - | cross-reference to section 12 |
| V36.2 | - | - | - | cross-reference to section 3 |
| V38.1 | - | - | - | reset example criticality |
| V38.2 | - | - | - | reset example windows |
| V38.3 | - | - | - | reset example windows |
| V39.1 | >= | 1 | - | criticality minimum |
| V39.2 | <= | 5 | - | criticality maximum |
| V40.1 | >= | 0 | - | windows value minimum |
| V40.2 | <= | 6 | - | windows value maximum |
| V42.1 | = | 0 | day | highest accepted day after a reset |
| V48.1 | - | - | - | token example day |
| V48.2 | = | 200 | status | successful POST /tokens response status |
| V48.3 | - | - | - | token example day |
| V53.1 | - | - | - | release example day |
| V53.2 | = | 201 | status | successful POST /releases response status |
| V53.3 | - | - | - | release example day |
| V55.1 | - | - | - | advisory example severity |
| V55.2 | - | - | - | advisory example likelihood |
| V55.3 | - | - | - | advisory example day |
| V56.1 | >= | 1 | ranges | range count minimum |
| V56.2 | <= | 10 | ranges | range count maximum |
| V57.1 | >= | 0 | - | severity minimum |
| V57.2 | <= | 100 | - | severity maximum |
| V57.3 | >= | 0 | per mille | likelihood minimum |
| V57.4 | <= | 1000 | per mille | likelihood maximum |
| V60.1 | - | - | - | advisory response example severity |
| V60.2 | - | - | - | advisory response example likelihood |
| V60.3 | - | - | - | advisory response example published_day |
| V61.1 | - | - | - | exploited example day |
| V61.2 | = | 200 | status | successful POST /advisories/{id}/exploited response status |
| V61.3 | - | - | - | exploited example day |
| V64.1 | - | - | - | scan example day |
| V64.2 | = | 200 | status | successful POST /deployments/{id}/scans response status |
| V65.1 | < | 2 | occurrences | a package listed twice is 422 validation_failed |
| V67.1 | - | - | - | deployment example criticality |
| V67.2 | - | - | - | deployment example windows |
| V67.3 | - | - | - | deployment example windows |
| V67.4 | - | - | - | deployment example last_scan_day |
| V70.1 | - | - | - | change example day |
| V70.2 | - | - | - | change example criticality |
| V70.3 | - | - | - | change example windows |
| V70.4 | - | - | - | change example windows |
| V70.5 | = | 200 | status | successful POST /deployments/{id}/changes response status |
| V71.1 | - | - | - | cross-reference to section 4 |
| V72.1 | - | - | - | cross-reference to section 11 |
| V72.2 | - | - | - | cross-reference to section 10 |
| V74.1 | - | - | - | cross-reference to section 1 |
| V74.2 | - | - | - | cross-reference to rule 2 |
| V75.1 | - | - | - | cross-reference to rule 2 |
| V76.1 | - | - | - | exposure example opened_day |
| V76.2 | - | - | - | exposure example fix_by |
| V78.1 | = | 7 | days | fix_by offset for severity 90 or more |
| V78.2 | >= | 90 | severity | threshold for +7 offset |
| V78.3 | = | 30 | days | fix_by offset for severity 70 to 89 |
| V78.4 | >= | 70 | severity | lower bound of 70..89 band |
| V78.5 | <= | 89 | severity | upper bound of 70..89 band |
| V78.6 | = | 90 | days | fix_by offset for severity 40 to 69 |
| V78.7 | >= | 40 | severity | lower bound of 40..69 band |
| V78.8 | <= | 69 | severity | upper bound of 40..69 band |
| V78.9 | = | 180 | days | fix_by offset for severity below 40 |
| V78.10 | < | 40 | severity | severity threshold below 40 |
| V83.1 | >= | 1 | limit | GET /exposures limit minimum |
| V83.2 | <= | 500 | limit | GET /exposures limit maximum |
| V83.3 | = | 100 | limit | GET /exposures default limit |
| V85.1 | = | 2 | ids | after must be two ids joined by / |
| V86.1 | - | - | - | plan example day |
| V86.2 | - | - | - | plan example slots |
| V86.3 | = | 201 | status | successful POST /plans response status |
| V86.4 | - | - | - | plan example day |
| V86.5 | - | - | - | plan example slots |
| V87.1 | >= | 0 | - | slots minimum |
| V87.2 | <= | 1000 | - | slots maximum |
| V88.1 | - | - | - | cross-reference to rule 3 |
| V88.2 | - | - | - | cross-reference to rule 4 |
| V88.3 | - | - | - | cross-reference to section 1 |
| V91.1 | - | - | - | cross-reference to section 1 |
| V91.2 | - | - | - | cross-reference to rule 1 |
| V92.1 | - | - | - | cross-reference to section 8 |
| V94.1 | = | 10 | multiplier | weight factor when advisory exploited_day <= d |
| V94.2 | = | 1 | multiplier | weight factor when advisory not exploited by d |
| V94.3 | = | 5 | multiplier | weight factor when d > fix_by |
| V94.4 | = | 1 | multiplier | weight factor when d <= fix_by |
| V95.1 | - | - | - | cross-reference to section 8 |
| V97.1 | - | - | - | summary example day |
| V97.2 | - | - | - | summary example open_exposures |
| V97.3 | - | - | - | summary example overdue |
| V97.4 | - | - | - | summary example exploited_open |
| V97.5 | - | - | - | summary example risk |
| V100.1 | >= | 1 | characters | Idempotency-Key header length minimum |
| V100.2 | <= | 200 | characters | Idempotency-Key header length maximum |
| V104.1 | - | - | - | cross-reference to section 2 |
| V105.1 | - | - | - | cross-reference to section 12 |
| V112.1 | - | - | - | cross-reference to section 11 |
