# Numbers in the spec, each under its full source sentence (factory/bin/ledger)

**R9** 4. A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would close an open exposure.
- V9.1 `3` would close an

**R13** CPU | 2 vCPU
- V13.1 `2` vCPU

**R14** Memory | 3 GiB
- V14.1 `3` GiB

**R15** Start to first healthy response | 60 s
- V15.1 `60` s

**R16** Concurrent requests | up to 50 in flight
- V16.1 `50` in flight

**R17** Data volume | up to 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 days
- V17.1 `20` teams, 300 deployments,
- V17.2 `300` deployments, 100 packages,
- V17.3 `100` packages, 3,000 releases,
- V17.4 `3,000` releases, 600 advisories,
- V17.5 `600` advisories, 30 packages
- V17.6 `30` packages per deployment
- V17.7 `180` days

**R18** Per-request timeout | 1 s (10 s for `POST /_test/reset` and `POST /_test/import`)
- V18.1 `1` s (10 s
- V18.2 `10` s for `POST

**R21** **Days.** Every request that changes state carries `day`, an integer 0 or more.
- V21.1 `0` or more.

**R25** A day `d` is in a deployment's windows when `d mod 7` is one of its `windows`.
- V25.1 `7` ` is one

**R26** **Versions.** A version is `MAJOR.MINOR.PATCH`: three non-negative integers of at most 9 digits each, separated by dots, with no leading zero (`0` itself is allowed) and nothing else.
- V26.1 `three` non-negative integers of
- V26.2 `9` digits each, separated
- V26.3 `zero` (`0` itself is
- V26.4 `0` ` itself is

**R32** **Names.** A package name matches `^[a-z0-9][a-z0-9-]{0,63}$`.
- V32.1 `9` ][a-z0-9-]{0,63}$`.
- V32.2 `9` -]{0,63}$`.
- V32.3 `0` ,63}$`.
- V32.4 `63` }$`.

**R33** Ids (`team_id`, `deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`.
- V33.1 `1` ,64}$`.
- V33.2 `64` }$`.

**R36** A request is checked in this order, and the first failure is the response: the token, what the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3), then the state the request needs.
- V36.1 `12` ), `stale_time` (§3),
- V36.2 `3` ), then the

**R38** Code block: { ; "teams": [{"team_id": "t1", "token": "..."}], ; "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]}], ; "feed_token": "...", "scanner_token": "...", "ops_token": "..." ; }
- V38.1 `3` , "windows": [0,
- V38.2 `0` , 3]}], ;
- V38.3 `3` ]}], ; "feed_token":

**R39** `criticality` is an integer from 1 to 5.
- V39.1 `1` to 5.
- V39.2 `5` .

**R40** `windows` is a non-empty list of distinct integers from 0 to 6.
- V40.1 `0` to 6.
- V40.2 `6` .

**R42** After a reset the highest accepted `day` is 0 and there are no releases, advisories, scans or plans.
- V42.1 `0` and there are

**R48** Code block: POST /tokens ops ; {"team_id": "t1", "token": "...", "day": 12} ; → 200 {"token": {"team_id": "t1", "day": 12}}
- V48.1 `12` } ; →
- V48.2 `200` {"token": {"team_id": "t1",
- V48.3 `12` }}

**R53** Code block: POST /releases feed ; {"package": "libz", "version": "1.2.0", "day": 0} ; → 201 {"release": {"package": "libz", "version": "1.2.0", "day": 0}}
- V53.1 `0` } ; →
- V53.2 `201` {"release": {"package": "libz",
- V53.3 `0` }}

**R55** Code block: POST /advisories feed ; {"advisory_id": "A1", "package": "libz", ; "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], ; "severity": 75, "likelihood": 120, "day": 3}
- V55.1 `75` , "likelihood": 120,
- V55.2 `120` , "day": 3}
- V55.3 `3` }

**R56** `ranges` holds 1 to 10 ranges.
- V56.1 `1` to 10 ranges.
- V56.2 `10` ranges.

**R57** `severity` is an integer from 0 to 100 and `likelihood` an integer from 0 to 1,000 (per mille).
- V57.1 `0` to 100 and
- V57.2 `100` and `likelihood` an
- V57.3 `0` to 1,000 (per
- V57.4 `1,000` (per mille).

**R60** Code block: {"advisory": {"advisory_id": "A1", "package": "libz", ; "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], ; "severity": 75, "likelihood": 120, ; "published_day": 3, "exploited_day": null}}
- V60.1 `75` , "likelihood": 120,
- V60.2 `120` , ; "published_day":
- V60.3 `3` , "exploited_day": null}}

**R61** Code block: POST /advisories/{advisory_id}/exploited feed ; {"day": 9} ; → 200 {"advisory": {..., "exploited_day": 9}}
- V61.1 `9` } ; →
- V61.2 `200` {"advisory": {..., "exploited_day":
- V61.3 `9` }}

**R64** Code block: POST /deployments/{deployment_id}/scans scanner ; {"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]} ; → 200 {"deployment": {...}}
- V64.1 `4` , "packages": [{"package":
- V64.2 `200` {"deployment": {...}}

**R65** A package listed twice is `422 validation_failed`.
- V65.1 `twice` is `422 validation_failed`.

**R67** Code block: GET /deployments/{deployment_id} team (own), ops ; {"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3, ; "windows": [0, 3], ; "packages": [{"package": "libz", "version": "1.0.0"}], ; "last_scan_day": 4}}
- V67.1 `3` , ; "windows":
- V67.2 `0` , 3], ;
- V67.3 `3` ], ; "packages":
- V67.4 `4` }}

**R70** Code block: POST /deployments/{deployment_id}/changes ops ; {"day": 20, "criticality": 5, "windows": [1, 4]} ; → 200 {"deployment": {...}}
- V70.1 `20` , "criticality": 5,
- V70.2 `5` , "windows": [1,
- V70.3 `1` , 4]} ;
- V70.4 `4` ]} ; →
- V70.5 `200` {"deployment": {...}}

**R71** A change carries `day` and at least one of `criticality` and `windows`, each as in §4.
- V71.1 `4` .

**R72** From the change's `day` on, the deployment has the new values: its record, its weights (§11) and the plans asked for after the change (§10) use them.
- V72.1 `11` ) and the
- V72.2 `10` ) use them.

**R74** An exposure is one deployment exposed to one advisory (§1, rule 2).
- V74.1 `1` , rule 2).
- V74.2 `2` ).

**R75** It opens on the day rule 2 starts to hold, through a scan or through the advisory's publication, and closes on the day it stops holding.
- V75.1 `2` starts to hold,

**R76** Code block: {"deployment_id": "d1", "advisory_id": "A1", "package": "libz", "version": "1.0.0", ; "opened_day": 4, "fix_by": 34, "exploited": false, "overdue": false}
- V76.1 `4` , "fix_by": 34,
- V76.2 `34` , "exploited": false,

**R78** `fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to 69 and `+ 180` below 40.
- V78.1 `7` ` for `severity`
- V78.2 `90` or more, `+
- V78.3 `30` ` for 70
- V78.4 `70` to 89, `+
- V78.5 `89` , `+ 90`
- V78.6 `90` ` for 40
- V78.7 `40` to 69 and
- V78.8 `69` and `+ 180`
- V78.9 `180` ` below 40.
- V78.10 `40` .

**R83** Optional query parameters: `deployment_id` (only that deployment's), `limit` (1 to 500, default 100) and `after` (`<deployment_id>/<advisory_id>`: the list continues with the exposures that sort after it).
- V83.1 `1` to 500, default
- V83.2 `500` , default 100)
- V83.3 `100` ) and `after`

**R85** A `limit` outside its range or an `after` that is not two ids joined by `/` is `422 validation_failed`.
- V85.1 `two` ids joined by

**R86** Code block: POST /plans ops ; {"day": 7, "slots": 12} ; → 201 {"plan": {"day": 7, "slots": 12, ; "upgrades": [{"deployment_id": "d1", "package": "libz", "version": "1.2.0"}]}}
- V86.1 `7` , "slots": 12}
- V86.2 `12` } ; →
- V86.3 `201` {"plan": {"day": 7,
- V86.4 `7` , "slots": 12,
- V86.5 `12` , ; "upgrades":

**R87** `slots` is an integer from 0 to 1,000.
- V87.1 `0` to 1,000.
- V87.2 `1,000` .

**R88** The plan follows rules 3 and 4 of §1.
- V88.1 `3` and 4 of
- V88.2 `4` of §1.
- V88.3 `1` .

**R91** A plan changes nothing a deployment runs (§1, rule 1).
- V91.1 `1` , rule 1).
- V91.2 `1` ).

**R92** Each deployment's team carries out the plan's upgrades for it on the plan's day, and the scanner reports the result (§8).
- V92.1 `8` ).

**R94** Code block: weight = criticality × severity × (10 if the advisory's exploited_day ≤ d else 1) ; × (5 if d > fix_by else 1)
- V94.1 `10` if the advisory's
- V94.2 `1` ) ; ×
- V94.3 `5` if d >
- V94.4 `1` )

**R95** with the criticality the deployment has on day `d` (§8).
- V95.1 `8` ).

**R97** Code block: {"day": 41, "open_exposures": 212, "overdue": 9, "exploited_open": 14, "risk": 187400}
- V97.1 `41` , "open_exposures": 212,
- V97.2 `212` , "overdue": 9,
- V97.3 `9` , "exploited_open": 14,
- V97.4 `14` , "risk": 187400}
- V97.5 `187400` }

**R100** `POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`, `POST /deployments/{id}/scans`, `POST /deployments/{id}/changes`, `POST /tokens` and `POST /plans` require an `Idempotency-Key` header of 1 to 200 characters; a missing or invalid one is `422 validation_failed`.
- V100.1 `1` to 200 characters;
- V100.2 `200` characters; a missing

**R104** A repeat is recognised after a restart of the container (§2).
- V104.1 `2` ).

**R105** `GET /_test/export` returns a JSON document from which `POST /_test/import` restores the service: the teams, deployments and tokens of the reset, every release, advisory, scan, change, new token, exposure and plan, the highest accepted `day`, and the completed responses of §12.
- V105.1 `12` .

**R112** How well a quarter went is its loss (§11).
- V112.1 `11` ).

