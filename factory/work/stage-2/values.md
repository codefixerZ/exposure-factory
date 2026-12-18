# Numbers in the spec, each under its full source sentence (factory/bin/ledger)

**R1** Numbered section references such as §3 and §9 refer to `stage-1.md`.
- V1.1 `3` and §9 refer
- V1.2 `9` refer to `stage-1.md`.

**R2** This stage has six parts.
- V2.1 `six` parts.

**R5** A package is its ecosystem and its name together: `libz` in `wren` and `libz` in `crane` are two packages, each with its own releases and advisories.
- V5.1 `two` packages, each with

**R9** Wherever §1-§14 speak of a package, they mean a package in its ecosystem.
- V9.1 `1` -§14 speak of
- V9.2 `14` speak of a

**R11** Code block: {"release": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}} ; {"advisory": {"advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...}} ; {"deployment": {..., "packages": [{"ecosystem": "heron", "package": "libz", "version": "1.9"}]}} ; {"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...} ; {"plan": {..., "upgrades": [{"deployment_id": "d1", "ecosystem": "heron", "package": "libz", ; "version": "2.0"}]}}
- V11.1 `2.0` ", "day": 0}}
- V11.2 `0` }} ; {"advisory":
- V11.3 `1.9` "}]}} ; {"deployment_id":
- V11.4 `2.0` "}]}}

**R12** A deployment's `packages` are in order of ecosystem name, then package name, each compared as a string (§3).
- V12.1 `3` ).

**R15** Where a version is expected (a release, a range, a scan), text that is not a version of the package's ecosystem, or is longer than 64 characters, is `422 validation_failed`.
- V15.1 `64` characters, is `422

**R16** Two versions are **the same version** when neither is older than the other, even when they are written differently.
- V16.1 `Two` versions are **the

**R19** Below, a **number** is a non-negative integer written in decimal with at most 9 digits and no leading zero (`0` itself is allowed).
- V19.1 `9` digits and no
- V19.2 `zero` (`0` itself is
- V19.3 `0` ` itself is

**R20** Strings compare character by character as in §3.
- V20.1 `3` .

**R21** As §3: `MAJOR.MINOR.PATCH`, three numbers separated by dots, compared component by component.
- V21.1 `3` : `MAJOR.MINOR.PATCH`, three
- V21.2 `three` numbers separated by

**R24** A pre-release and build metadata are each one or more identifiers separated by dots. An identifier is one or more of the characters `0-9`, `A-Z`, `a-z` and `-`.
- V24.1 `0` -9`, `A-Z`, `a-z`
- V24.2 `9` `, `A-Z`, `a-z`

**R26** Two `wren` versions compare by these rules, in order:
- V26.1 `Two` `wren` versions compare

**R29** 3. Two pre-releases compare identifier by identifier from the left, at the first pair that differs: two numeric identifiers as numbers, two alphanumeric identifiers as strings, and a numeric identifier is newer than an alphanumeric one. A pre-release whose identifiers are all equal to the first identifiers of a longer one is older than it.
- V29.1 `Two` pre-releases compare identifier
- V29.2 `two` numeric identifiers as
- V29.3 `two` alphanumeric identifiers as

**R31** An optional epoch and `!`, then a release, then at most one suffix: `2.0`, `1.4.2`, `1!0.3`, `2.0rc1`, `2.0.post3`, `3.1.dev0`.
- V31.1 `2.0` `, `1.4.2`, `1!0.3`,
- V31.2 `1.4` .2`, `1!0.3`, `2.0rc1`,
- V31.3 `1` !0.3`, `2.0rc1`, `2.0.post3`,
- V31.4 `0.3` `, `2.0rc1`, `2.0.post3`,
- V31.5 `2.0` .post3`, `3.1.dev0`.
- V31.6 `3.1` .dev0`.

**R32** The epoch is a number. A version without one has epoch 0.
- V32.1 `0` .

**R33** The release is one to five numbers separated by dots.
- V33.1 `five` numbers separated by

**R35** Two `heron` versions compare by these rules, in order:
- V35.1 `Two` `heron` versions compare

**R39** 4. Two suffixes of the same kind, by their number.
- V39.1 `Two` suffixes of the

**R40** An optional epoch and `:`, then an upstream part, then optionally `-` and a revision: `1.2`, `1.2-3`, `2:0.9~rc1-1`, `1.10+dfsg.1`.
- V40.1 `1.2` `, `1.2-3`, `2:0.9~rc1-1`,
- V40.2 `1.2` -3`, `2:0.9~rc1-1`, `1.10+dfsg.1`.
- V40.3 `3` `, `2:0.9~rc1-1`, `1.10+dfsg.1`.
- V40.4 `2` :0.9~rc1-1`, `1.10+dfsg.1`.
- V40.5 `0.9` ~rc1-1`, `1.10+dfsg.1`.
- V40.6 `1` `, `1.10+dfsg.1`.
- V40.7 `1.10` +dfsg.1`.

**R41** The upstream part starts with a digit. The upstream part and the revision are each one or more of the characters `0-9`, `A-Z`, `a-z`, `.`, `+` and `~`. A run of digits in either is at most 9 digits long and may have leading zeros.
- V41.1 `0` -9`, `A-Z`, `a-z`,
- V41.2 `9` `, `A-Z`, `a-z`,
- V41.3 `9` digits long and

**R42** A version without a revision has revision `0`.
- V42.1 `0` `.

**R43** Two `crane` versions compare by the epoch, as a number, then the upstream parts, then the revisions.
- V43.1 `Two` `crane` versions compare

**R44** Two parts compare by splitting each, from the left, into alternating runs: a run of characters that are not digits (perhaps empty), then a run of digits (perhaps empty), and so on to the end.
- V44.1 `Two` parts compare by

**R45** Two digit runs compare as numbers; an empty run is 0.
- V45.1 `Two` digit runs compare
- V45.2 `0` .

**R46** Two non-digit runs compare character by character. In this order, `~` is older than the end of a run, which is older than any letter; letters are older than `.`, which is older than `+`. Letters compare as strings.
- V46.1 `Two` non-digit runs compare

**R49** Rules 3 and 4 of §1 count slots, not upgrades:
- V49.1 `3` and 4 of
- V49.2 `4` of §1 count
- V49.3 `1` count slots, not

**R51** 4. A plan's upgrades take fewer than `slots` slots only when no further upgrade allowed by 3 would close an open exposure.
- V51.1 `3` would close an

**R52** Upgrades of `heron libz` to `2.0` on `d1`, `d2` and `d3` take one slot; an upgrade of `heron libz` to `2.1` on `d4` takes a second, and one of `crane libz` to `2.0` a third.
- V52.1 `2.0` ` on `d1`,
- V52.2 `2.1` ` on `d4`
- V52.3 `2.0` ` a third.

**R53** Code block: POST /yanks feed ; {"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 9} ; → 200 {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}}
- V53.1 `9` } ; →
- V53.2 `200` {"yank": {"ecosystem": "heron",
- V53.3 `2.0` ", "day": 9}}
- V53.4 `9` }}

**R57** A yank takes an `Idempotency-Key` as in §12.
- V57.1 `12` .

**R58** From the yank on, no plan upgrades to the yanked release: rule 3 of §1 allows only released versions that are not yanked.
- V58.1 `3` of §1 allows
- V58.2 `1` allows only released

**R59** Code block: POST /freezes team (own deployments), ops ; {"deployment_id": "d1", "from": 12, "until": 15, "day": 10} ; → 201 {"freeze": {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}}
- V59.1 `12` , "until": 15,
- V59.2 `15` , "day": 10}
- V59.3 `10` } ; →
- V59.4 `201` {"freeze": {"deployment_id": "d1",
- V59.5 `12` , "until": 15,
- V59.6 `15` , "day": 10}}
- V59.7 `10` }}

**R62** A freeze takes an `Idempotency-Key` as in §12.
- V62.1 `12` .

**R64** On a day it is frozen, a plan has no upgrade of it, whatever its windows (rule 3 of §1).
- V64.1 `3` of §1).
- V64.2 `1` ).

**R75** `summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk` | The five fields of `GET /summary`, each as a plain decimal integer
- V75.1 `five` fields of `GET

**R76** `exposures-ecosystem` | `select` with five options, whose values are the empty string (every ecosystem) and the four ecosystems. Choosing one shows the matching exposures
- V76.1 `five` options, whose values
- V76.2 `four` ecosystems. Choosing one

**R77** `exposures` | Container. Its children are the exposure rows: the first 50 exposures of `GET /exposures` in the chosen ecosystem, in that order
- V77.1 `50` exposures of `GET

**R84** The policy of §14 applies, with every package in its ecosystem, every version compared in that ecosystem's order, slots counted as in "Plans", no deployment frozen on the plan's day and no yanked release.
- V84.1 `14` applies, with every

