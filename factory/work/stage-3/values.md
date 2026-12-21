# Numbers in the spec, each under its full source sentence (factory/bin/ledger)

**R1** Numbered section references such as §3 and §10 refer to `stage-1.md`; named sections such as "Versions" refer to `stage-2.md`.
- V1.1 `3` and §10 refer
- V1.2 `10` refer to `stage-1.md`;

**R2** This stage has three parts.
- V2.1 `three` parts.

**R3** A release may carry `"requires"`: a list of up to 10 requirements, each naming another package of the same ecosystem and a range of its versions:
- V3.1 `10` requirements, each naming

**R4** Code block: {"ecosystem": "wren", "package": "app", "version": "2.1.0", "day": 3, ; "requires": [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}]}
- V4.1 `3` , ; "requires":

**R6** Ranges are as in §3, in the ecosystem's order ("Versions").
- V6.1 `3` , in the

**R13** Rule 3 of §1 gains a third sentence, and rule 4 is replaced:
- V13.1 `3` of §1 gains
- V13.2 `1` gains a third
- V13.3 `4` is replaced:

**R15** 4. A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure.
- V15.1 `3` allows to be

**R20** When the deployment has a window and three slots are available, moving both clients to `2.0.0` and `libz` to `1.1.0` together closes the exposure, so rule 4 requires a plan that takes fewer than three slots to close it.
- V20.1 `three` slots are available,
- V20.2 `4` requires a plan
- V20.3 `three` slots to close

**R22** With two slots no set fits, and the exposure may stay open.
- V22.1 `two` slots no set

**R23** `GET /exposures` and `GET /summary` accept an `as_of` query parameter: a day, an integer from 0 to the highest accepted `day`.
- V23.1 `0` to the highest

**R27** The summary's `day` is `as_of`, and its counts and `risk` are worked out from those exposures with weights on that day (§11).
- V27.1 `11` ).

**R34** The policy of §14 applies, with one change: an upgrade is added only when rule 3 allows it to be added to the plan; the version it moves to is the oldest that closes the exposure and that rule 3 allows.
- V34.1 `14` applies, with one
- V34.2 `3` allows it to
- V34.3 `3` allows.

**R35** When a walk adds nothing, take the first exposure on the list that a set of upgrades of its deployment, which rule 3 allows to be added to the plan together, would close; add such a set with the fewest upgrades and walk again.
- V35.1 `3` allows to be

