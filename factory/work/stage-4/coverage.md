# Stage 4 coverage, weakest first

48 requirements: 0 without a check, 0 never red, 20 not exercised by the shipped tests; 12/12 faults caught at 1d22a22dd87aa794d48e95faae698d06861d4760

| R | Proof | Spec tests | In shipped tests | Requirement |
|---|---|---|---|---|
| R1 | by hand | 0 | no | The requirements of stages 1 to 3 continue to apply, with the changes below. |
| R2 | by hand | 0 | no | Numbered section references such as §3 and §9 refer to `stage-1.md`; named sections such as "Reading the past" |
| R3 | by hand | 0 | no | This stage has six parts. |
| R4 | by hand | 0 | no | And a team may fail to carry out an upgrade of a plan. |
| R27 | only against empty-service | 1 | no | `GET /exposures` and `GET /summary` also accept `known` together with `as_of`: a day from `as_of` up to the hi |
| R43 | only against empty-service | 1 | no | A response completed before the export is repeated exactly as it was. |
| R21 | only against empty-service | 3 | no | An open exposure is one that holds now. "Reading the past" shows each day as it is known now, including what a |
| R39 | only against empty-service | 3 | no | A team may fail to carry out an upgrade of a plan. |
| R40 | only against empty-service | 4 | no | The deployment then runs what it ran before, and the scanner reports a change only when there is one (§8). |
| R28 | only against empty-service | 5 | no | Anything else, or `known` without `as_of`, is `422 validation_failed`, checked after `as_of`. |
| R7 | only against empty-service | 2 | yes | A withdrawal carries `day` only. |
| R11 | only against empty-service | 2 | yes | Code block: POST /advisories/{advisory_id}/exploited feed ; {"day": 30, "since": 24} ; → 200 {"advisory": {... |
| R13 | only against empty-service | 2 | yes | Anything else is `422 validation_failed`. |
| R24 | only against empty-service | 2 | yes | Every other request keeps §3's rule. |
| R30 | only against empty-service | 2 | yes | Code block: POST /acceptances team (own deployments), ops ; {"deployment_id": "d1", "advisory_id": "A1", "unti |
| R31 | only against empty-service | 2 | yes | `until` is a day, at least `day`. |
| R26 | only against empty-service | 3 | yes | `last_scan_day` is the highest `day` among the deployment's scans. |
| R6 | only against empty-service | 4 | yes | An amendment carries `day` and at least one of `ranges` and `severity`, each as in §7. |
| R10 | only against empty-service | 4 | yes | The advisory record shows its current `ranges` and `severity`, and always carries `amended_day` (the day of it |
| R5 | only against empty-service | 5 | yes | Code block: POST /advisories/{advisory_id}/amendments feed ; {"day": 12, "ranges": [{"introduced": "1.0.0", "f |
| R48 | only against empty-service | 5 | yes | A deployment runs, at a moment, what its last scan up to that moment reported. |
| R15 | only against empty-service | 6 | yes | The advisory's `exploited_day` becomes `since`; without it, the flag's `day`, as in §7. |
| R25 | only against empty-service | 7 | yes | A scan with a lower `day` than another scan of the same deployment changes what that deployment runs only unti |
| R32 | red under a fault | 2 | no | An unknown deployment, or another team's to a team, is `404 not_found`. |
| R41 | red under a fault | 2 | no | `POST /_test/import` also accepts a document exported by the stage-3 service. |
| R42 | red under a fault | 2 | no | Its advisories were never amended or withdrawn, there are no acceptances, and the quarter continues from where |
| R33 | red under a fault | 3 | no | An advisory to which the deployment has no open exposure, including an unknown one, is `409 not_exposed`. |
| R34 | red under a fault | 3 | no | An acceptance is idempotent as in §12. |
| R20 | red under a fault | 4 | no | Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the advisory's `severity |
| R44 | red under a fault | 4 | no | After such an import, a scan dated before the highest `day` the document records is `409 stale_time`, and `kno |
| R45 | red under a fault | 6 | no | The policy of stage 3 applies, with every open exposure accepted on the plan's day left off the list. |
| R38 | red under a fault | 10 | no | Rule 4 does not count an exposure accepted on the plan's day. |
| R29 | red under a fault | 11 | no | With `known`, the response shows day `as_of` as the service knew it at the end of day `known`: as if the only  |
| R12 | red under a fault | 2 | yes | A flag may carry `since`: the day from which the advisory has been exploited, an integer from 0 to the flag's  |
| R9 | red under a fault | 3 | yes | Amending, withdrawing or flagging (§7) a withdrawn advisory is `409 withdrawn`. |
| R14 | red under a fault | 3 | yes | A `since` earlier than the advisory's `published_day` is `409 before_publication`. |
| R23 | red under a fault | 3 | yes | Any lower is `409 stale_time`. |
| R35 | red under a fault | 3 | yes | An exposure is **accepted** on a day when an acceptance of its deployment and advisory has `from` at most that |
| R8 | red under a fault | 4 | yes | Both take an `Idempotency-Key` as in §12. |
| R17 | red under a fault | 4 | yes | Requests are ordered by `day`, and requests with the same `day` by the order the service accepted them. |
| R18 | red under a fault | 4 | yes | An advisory has, at a moment, the `ranges` and `severity` of its last amendment up to that moment, or those it |
| R36 | red under a fault | 4 | yes | Every exposure record carries `accepted_until`: the highest `until` among the acceptances covering the day rea |
| R37 | red under a fault | 4 | yes | On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0. |
| R46 | red under a fault | 4 | yes | From then on, the advisory has the new values. |
| R47 | red under a fault | 4 | yes | From then on, the advisory exposes nothing. |
| R16 | red under a fault | 5 | yes | What a deployment runs and what an advisory covers can now change for earlier days, so §1 rule 2, §9 and rule  |
| R22 | red under a fault | 7 | yes | A scan's `day` may be up to 14 lower than the highest accepted `day`. |
| R19 | red under a fault | 9 | yes | An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until the moment it stop |
