# Stage 3 ledger

Spec: `/Users/kojca/darkfactory-run/kickoff/challenges/exposure/spec/stage-3.md` (35 requirement lines found by factory/bin/ledger; the Lead adds any it missed, see skipped.md, and assigns each to a work item).

Status: open | handed | done | reviewed | rejected | accepted

| R | Section | Requirement | Item | Owner | Status | Evidence |
|---|---|---|---|---|---|---|
| R1 | Exposure — Stage 3: dependencies and reading the past | Numbered section references such as §3 and §10 refer to `stage-1.md`; named sections such as "Versions" refer to `stage-2.md`. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R2 | Exposure — Stage 3: dependencies and reading the past | This stage has three parts. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R3 | Requirements | A release may carry `"requires"`: a list of up to 10 requirements, each naming another package of the same ecosystem and a range of its versions: | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R4 | Requirements | Code block: {"ecosystem": "wren", "package": "app", "version": "2.1.0", "day": 3, ; "requires": [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}]} | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R5 | Requirements | A release without `requires` requires nothing. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R6 | Requirements | Ranges are as in §3, in the ecosystem's order ("Versions"). | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R7 | Requirements | A requirement names a package other than the release's own, at most once per release. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R8 | Requirements | The release record always shows `requires`, `[]` when there is none. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R9 | Requirements | The requirement **holds** when the deployment runs the required package at a version inside the requirement's range. | 3-graph | builder-b | done | eb6bd5a6099d201502b46bc2dcc4420f1024610f; 17 unit pass |
| R10 | Top-level packages | Every exposure gains `via`: the top-level packages from which the exposure's package can be reached by following requirements between packages the deployment runs, including the package itself when it is top-level. | 3-graph | builder-b | done | eb6bd5a6099d201502b46bc2dcc4420f1024610f; 17 unit pass |
| R11 | Top-level packages | Each is named by its package name, in package order, without repeats; the list is empty when no top-level package reaches it. | 3-graph | builder-b | done | eb6bd5a6099d201502b46bc2dcc4420f1024610f; 17 unit pass |
| R12 | Top-level packages | Code block: {"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "wren", "package": "libz", ; "version": "1.4.0", "via": ["api", "worker"], ...} | 3-graph | builder-b | done | eb6bd5a6099d201502b46bc2dcc4420f1024610f; 17 unit pass |
| R13 | Plans | Rule 3 of §1 gains a third sentence, and rule 4 is replaced: | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R14 | Plans | 3. … After a deployment's upgrades in a plan are carried out together, every requirement of an upgraded package holds, and so does every requirement on an upgraded package. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R15 | Plans | 4. A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R16 | Plans | For example, a deployment runs `libz`, `api` and `worker` at `1.0.0`. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R17 | Plans | Both clients require `libz` below `1.1.0`, and an advisory covers `libz` below `1.1.0`. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R18 | Plans | The released `api 2.0.0` requires `libz` at `1.1.0` or newer. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R19 | Plans | The released `worker 2.0.0` requires `libz` from `1.1.0` up to, but excluding, `2.0.0`. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R20 | Plans | When the deployment has a window and three slots are available, moving both clients to `2.0.0` and `libz` to `1.1.0` together closes the exposure, so rule 4 requires a plan that takes fewer than three slots to close it. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R21 | Plans | Moving to the also released `libz 2.0.0` would break the worker's requirement. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R22 | Plans | With two slots no set fits, and the exposure may stay open. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R23 | Reading the past | `GET /exposures` and `GET /summary` accept an `as_of` query parameter: a day, an integer from 0 to the highest accepted `day`. | 3-http | builder-b | done | a996bc045772abc15562e0a307ccec58e051abbc; 85 unit pass |
| R24 | Reading the past | Anything else is `422 validation_failed`, checked after `limit` and `after`. | 3-http | builder-b | done | a996bc045772abc15562e0a307ccec58e051abbc; 85 unit pass |
| R25 | Reading the past | With `as_of`, the response shows the fleet as it stood at the end of that day, after every request whose `day` was at most `as_of`, and nothing later: | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R26 | Reading the past | The exposures are those open at the end of that day, with the `version` and `via` they had then. `exploited` is whether the advisory's `exploited_day` is at most `as_of`, and `overdue` whether `as_of` is greater than `fix_by`. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R27 | Reading the past | The summary's `day` is `as_of`, and its counts and `risk` are worked out from those exposures with weights on that day (§11). | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R28 | Reading the past | Every other query parameter of `GET /exposures` applies as without `as_of`. | 3-http | builder-b | done | a996bc045772abc15562e0a307ccec58e051abbc; 85 unit pass |
| R29 | Reading the past | `GET /deployments/{deployment_id}` accepts `as_of` too, with the same rule, and shows the deployment as it stood at the end of that day: the criticality and windows it had then, what its latest scan up to that day reported, and that scan's `day` as `last_scan_day` (`null` when there was none). | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R30 | Upgrades | `POST /_test/import` also accepts a document exported by the stage-2 service. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R31 | Upgrades | Its releases require nothing, every package keeps its ecosystem, and the quarter continues from where the export left it. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R32 | Upgrades | A response completed before the export is repeated exactly as it was. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R33 | Upgrades | After such an import, `as_of` must also be at least the highest `day` the document records; earlier is `422 validation_failed`. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R34 | A starting policy | The policy of §14 applies, with one change: an upgrade is added only when rule 3 allows it to be added to the plan; the version it moves to is the oldest that closes the exposure and that rule 3 allows. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R35 | A starting policy | When a walk adds nothing, take the first exposure on the list that a set of upgrades of its deployment, which rule 3 allows to be added to the plan together, would close; add such a set with the fewest upgrades and walk again. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R36 | Requirements | The package it names need not have a release yet. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R37 | Requirements | A package **requires** another on a deployment when the release of the version the deployment runs lists it. | 3-core | builder-a | done | 99d19d2036236549b9157346ee4f477eeb747570; 37 unit pass |
| R38 | Top-level packages | A package a deployment runs is **top-level** when no other package the deployment runs requires it. | 3-graph | builder-b | done | eb6bd5a6099d201502b46bc2dcc4420f1024610f; 17 unit pass |
| R39 | Plans | A deployment's upgrades on one day are carried out at the same time. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R40 | A starting policy | An exposure that no such version closes is passed over. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R41 | A starting policy | When a walk adds an upgrade, walk the list again. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
| R42 | A starting policy | Stop when there is none. | 3-planner | optimiser | done | d4c05546487461a247bd8e3d077c7103517b106b |
