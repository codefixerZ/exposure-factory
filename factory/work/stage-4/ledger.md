# Stage 4 ledger

Spec: `/Users/kojca/darkfactory-run/kickoff/challenges/exposure/spec/stage-4.md` (45 requirement lines found by factory/bin/ledger; the Lead adds any it missed, see skipped.md, and assigns each to a work item).

Status: open | handed | done | reviewed | rejected | accepted

| R | Section | Requirement | Item | Owner | Status | Evidence |
|---|---|---|---|---|---|---|
| R1 | Exposure — Stage 4: revisions, late scans and accepted risk | The requirements of stages 1 to 3 continue to apply, with the changes below. | 4-http | builder-b | done | 594b03b11067acedb2a17ab166e5489683654461 |
| R2 | Exposure — Stage 4: revisions, late scans and accepted risk | Numbered section references such as §3 and §9 refer to `stage-1.md`; named sections such as "Reading the past" refer to `stage-3.md`. | 4-http | builder-b | done | 594b03b11067acedb2a17ab166e5489683654461 |
| R3 | Exposure — Stage 4: revisions, late scans and accepted risk | This stage has six parts. | 4-http | builder-b | done | 594b03b11067acedb2a17ab166e5489683654461 |
| R4 | Exposure — Stage 4: revisions, late scans and accepted risk | And a team may fail to carry out an upgrade of a plan. | 4-http | builder-b | done | 594b03b11067acedb2a17ab166e5489683654461 |
| R5 | Amendments and withdrawals | Code block: POST /advisories/{advisory_id}/amendments feed ; {"day": 12, "ranges": [{"introduced": "1.0.0", "fixed": "1.3.0"}], "severity": 85} ; → 200 {"advisory": {...}} ; POST /advisories/{advisory_id}/withdrawal feed ; {"day": 14} ; → 200 {"advisory": {...}} | 4-http | builder-b | done | 594b03b11067acedb2a17ab166e5489683654461 |
| R6 | Amendments and withdrawals | An amendment carries `day` and at least one of `ranges` and `severity`, each as in §7. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R7 | Amendments and withdrawals | A withdrawal carries `day` only. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R8 | Amendments and withdrawals | Both take an `Idempotency-Key` as in §12. | 4-http | builder-b | done | 594b03b11067acedb2a17ab166e5489683654461 |
| R9 | Amendments and withdrawals | Amending, withdrawing or flagging (§7) a withdrawn advisory is `409 withdrawn`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R10 | Amendments and withdrawals | The advisory record shows its current `ranges` and `severity`, and always carries `amended_day` (the day of its last amendment, or `null`) and `withdrawn_day` (or `null`). | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R11 | Exploits found late | Code block: POST /advisories/{advisory_id}/exploited feed ; {"day": 30, "since": 24} ; → 200 {"advisory": {..., "exploited_day": 24}} | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R12 | Exploits found late | A flag may carry `since`: the day from which the advisory has been exploited, an integer from 0 to the flag's `day`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R13 | Exploits found late | Anything else is `422 validation_failed`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R14 | Exploits found late | A `since` earlier than the advisory's `published_day` is `409 before_publication`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R15 | Exploits found late | The advisory's `exploited_day` becomes `since`; without it, the flag's `day`, as in §7. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R16 | Exposures over time | What a deployment runs and what an advisory covers can now change for earlier days, so §1 rule 2, §9 and rule 5 are restated by moment. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R17 | Exposures over time | Requests are ordered by `day`, and requests with the same `day` by the order the service accepted them. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R18 | Exposures over time | An advisory has, at a moment, the `ranges` and `severity` of its last amendment up to that moment, or those it was published with. It covers nothing before its publication or after its withdrawal. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R19 | Exposures over time | An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until the moment it stops. Its `opened_day` is the day of its first moment. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R20 | Exposures over time | Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the advisory's `severity` on the day read: the highest accepted `day`, or `as_of`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R21 | Exposures over time | An open exposure is one that holds now. "Reading the past" shows each day as it is known now, including what a late scan received afterwards says about it. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R22 | Late scans | A scan's `day` may be up to 14 lower than the highest accepted `day`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R23 | Late scans | Any lower is `409 stale_time`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R24 | Late scans | Every other request keeps §3's rule. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R25 | Late scans | A scan with a lower `day` than another scan of the same deployment changes what that deployment runs only until the later scan. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R26 | Late scans | `last_scan_day` is the highest `day` among the deployment's scans. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R27 | Reading what was known | `GET /exposures` and `GET /summary` also accept `known` together with `as_of`: a day from `as_of` up to the highest accepted `day`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R28 | Reading what was known | Anything else, or `known` without `as_of`, is `422 validation_failed`, checked after `as_of`. | 4-http | builder-b | done | 594b03b11067acedb2a17ab166e5489683654461 |
| R29 | Reading what was known | With `known`, the response shows day `as_of` as the service knew it at the end of day `known`: as if the only requests made were those it accepted before it first accepted a request with a `day` greater than `known`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R30 | Accepted risk | Code block: POST /acceptances team (own deployments), ops ; {"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 12} ; → 201 {"acceptance": {"deployment_id": "d1", "advisory_id": "A1", "from": 12, "until": 40}} | 4-http | builder-b | done | 594b03b11067acedb2a17ab166e5489683654461 |
| R31 | Accepted risk | `until` is a day, at least `day`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R32 | Accepted risk | An unknown deployment, or another team's to a team, is `404 not_found`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R33 | Accepted risk | An advisory to which the deployment has no open exposure, including an unknown one, is `409 not_exposed`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R34 | Accepted risk | An acceptance is idempotent as in §12. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R35 | Accepted risk | An exposure is **accepted** on a day when an acceptance of its deployment and advisory has `from` at most that day and `until` at least that day. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R36 | Accepted risk | Every exposure record carries `accepted_until`: the highest `until` among the acceptances covering the day read, or `null`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R37 | Accepted risk | On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R38 | Accepted risk | Rule 4 does not count an exposure accepted on the plan's day. | 4-planner | optimiser | done | e5cb50151aeb8e433fc30b7a47f9b4bc77639d98 |
| R39 | Upgrades that fail | A team may fail to carry out an upgrade of a plan. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R40 | Upgrades that fail | The deployment then runs what it ran before, and the scanner reports a change only when there is one (§8). | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R41 | Upgrades | `POST /_test/import` also accepts a document exported by the stage-3 service. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R42 | Upgrades | Its advisories were never amended or withdrawn, there are no acceptances, and the quarter continues from where the export left it. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R43 | Upgrades | A response completed before the export is repeated exactly as it was. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R44 | Upgrades | After such an import, a scan dated before the highest `day` the document records is `409 stale_time`, and `known` must also be at least that day; earlier is `422 validation_failed`. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R45 | A starting policy | The policy of stage 3 applies, with every open exposure accepted on the plan's day left off the list. | 4-planner | optimiser | done | e5cb50151aeb8e433fc30b7a47f9b4bc77639d98 |
| R46 | Amendments and withdrawals | From then on, the advisory has the new values. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R47 | Amendments and withdrawals | From then on, the advisory exposes nothing. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
| R48 | Exposures over time | A deployment runs, at a moment, what its last scan up to that moment reported. | 4-core | builder-a | done | 9737f0099e0c0529e2b93925cdd78f7aec9d072d |
