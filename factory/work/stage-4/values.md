# Numbers in the spec, each under its full source sentence (factory/bin/ledger)

**R1** The requirements of stages 1 to 3 continue to apply, with the changes below.
- V1.1 `1` to 3 continue
- V1.2 `3` continue to apply,

**R2** Numbered section references such as §3 and §9 refer to `stage-1.md`; named sections such as "Reading the past" refer to `stage-3.md`.
- V2.1 `3` and §9 refer
- V2.2 `9` refer to `stage-1.md`;

**R3** This stage has six parts.
- V3.1 `six` parts.

**R5** Code block: POST /advisories/{advisory_id}/amendments feed ; {"day": 12, "ranges": [{"introduced": "1.0.0", "fixed": "1.3.0"}], "severity": 85} ; → 200 {"advisory": {...}} ; POST /advisories/{advisory_id}/withdrawal feed ; {"day": 14} ; → 200 {"advisory": {...}}
- V5.1 `12` , "ranges": [{"introduced":
- V5.2 `85` } ; →
- V5.3 `200` {"advisory": {...}} ;
- V5.4 `14` } ; →
- V5.5 `200` {"advisory": {...}}

**R6** An amendment carries `day` and at least one of `ranges` and `severity`, each as in §7.
- V6.1 `7` .

**R8** Both take an `Idempotency-Key` as in §12.
- V8.1 `12` .

**R9** Amending, withdrawing or flagging (§7) a withdrawn advisory is `409 withdrawn`.
- V9.1 `7` ) a withdrawn

**R11** Code block: POST /advisories/{advisory_id}/exploited feed ; {"day": 30, "since": 24} ; → 200 {"advisory": {..., "exploited_day": 24}}
- V11.1 `30` , "since": 24}
- V11.2 `24` } ; →
- V11.3 `200` {"advisory": {..., "exploited_day":
- V11.4 `24` }}

**R12** A flag may carry `since`: the day from which the advisory has been exploited, an integer from 0 to the flag's `day`.
- V12.1 `0` to the flag's

**R15** The advisory's `exploited_day` becomes `since`; without it, the flag's `day`, as in §7.
- V15.1 `7` .

**R16** What a deployment runs and what an advisory covers can now change for earlier days, so §1 rule 2, §9 and rule 5 are restated by moment.
- V16.1 `1` rule 2, §9
- V16.2 `2` , §9 and
- V16.3 `9` and rule 5
- V16.4 `5` are restated by

**R19** An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until the moment it stops. Its `opened_day` is the day of its first moment.
- V19.1 `2` starts to hold

**R20** Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the advisory's `severity` on the day read: the highest accepted `day`, or `as_of`.
- V20.1 `5` becomes: an exposure's
- V20.2 `9` gives for the

**R22** A scan's `day` may be up to 14 lower than the highest accepted `day`.
- V22.1 `14` lower than the

**R24** Every other request keeps §3's rule.
- V24.1 `3` 's rule.

**R30** Code block: POST /acceptances team (own deployments), ops ; {"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 12} ; → 201 {"acceptance": {"deployment_id": "d1", "advisory_id": "A1", "from": 12, "until": 40}}
- V30.1 `40` , "day": 12}
- V30.2 `12` } ; →
- V30.3 `201` {"acceptance": {"deployment_id": "d1",
- V30.4 `12` , "until": 40}}
- V30.5 `40` }}

**R34** An acceptance is idempotent as in §12.
- V34.1 `12` .

**R37** On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0.
- V37.1 `11` ) is 0.
- V37.2 `0` .

**R38** Rule 4 does not count an exposure accepted on the plan's day.
- V38.1 `4` does not count

**R40** The deployment then runs what it ran before, and the scanner reports a change only when there is one (§8).
- V40.1 `8` ).

**R45** The policy of stage 3 applies, with every open exposure accepted on the plan's day left off the list.
- V45.1 `3` applies, with every

