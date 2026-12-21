# Stage 3 coverage, weakest first

42 requirements: 0 without a check, 0 never red, 28 not exercised by the shipped tests; 12/12 faults caught at ccf9e40ad2d2be45945dfbe20cca3d3e0f0adea4

| R | Proof | Spec tests | In shipped tests | Requirement |
|---|---|---|---|---|
| R1 | by hand | 0 | no | Numbered section references such as §3 and §10 refer to `stage-1.md`; named sections such as "Versions" refer  |
| R2 | by hand | 0 | no | This stage has three parts. |
| R4 | only against empty-service | 1 | no | Code block: {"ecosystem": "wren", "package": "app", "version": "2.1.0", "day": 3, ; "requires": [{"package": " |
| R28 | only against empty-service | 1 | no | Every other query parameter of `GET /exposures` applies as without `as_of`. |
| R36 | only against empty-service | 1 | no | The package it names need not have a release yet. |
| R39 | only against empty-service | 1 | no | A deployment's upgrades on one day are carried out at the same time. |
| R41 | only against empty-service | 2 | no | When a walk adds an upgrade, walk the list again. |
| R17 | red under a fault | 1 | no | Both clients require `libz` below `1.1.0`, and an advisory covers `libz` below `1.1.0`. |
| R18 | red under a fault | 1 | no | The released `api 2.0.0` requires `libz` at `1.1.0` or newer. |
| R19 | red under a fault | 1 | no | The released `worker 2.0.0` requires `libz` from `1.1.0` up to, but excluding, `2.0.0`. |
| R22 | red under a fault | 1 | no | With two slots no set fits, and the exposure may stay open. |
| R32 | red under a fault | 1 | no | A response completed before the export is repeated exactly as it was. |
| R40 | red under a fault | 1 | no | An exposure that no such version closes is passed over. |
| R5 | red under a fault | 2 | no | A release without `requires` requires nothing. |
| R12 | red under a fault | 2 | no | Code block: {"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "wren", "package": "libz", ; "version":  |
| R16 | red under a fault | 2 | no | For example, a deployment runs `libz`, `api` and `worker` at `1.0.0`. |
| R21 | red under a fault | 2 | no | Moving to the also released `libz 2.0.0` would break the worker's requirement. |
| R30 | red under a fault | 2 | no | `POST /_test/import` also accepts a document exported by the stage-2 service. |
| R31 | red under a fault | 2 | no | Its releases require nothing, every package keeps its ecosystem, and the quarter continues from where the expo |
| R33 | red under a fault | 2 | no | After such an import, `as_of` must also be at least the highest `day` the document records; earlier is `422 va |
| R6 | red under a fault | 3 | no | Ranges are as in §3, in the ecosystem's order ("Versions"). |
| R7 | red under a fault | 3 | no | A requirement names a package other than the release's own, at most once per release. |
| R9 | red under a fault | 3 | no | The requirement **holds** when the deployment runs the required package at a version inside the requirement's  |
| R24 | red under a fault | 3 | no | Anything else is `422 validation_failed`, checked after `limit` and `after`. |
| R38 | red under a fault | 3 | no | A package a deployment runs is **top-level** when no other package the deployment runs requires it. |
| R20 | red under a fault | 4 | no | When the deployment has a window and three slots are available, moving both clients to `2.0.0` and `libz` to ` |
| R42 | red under a fault | 4 | no | Stop when there is none. |
| R37 | red under a fault | 6 | no | A package **requires** another on a deployment when the release of the version the deployment runs lists it. |
| R8 | red under a fault | 2 | yes | The release record always shows `requires`, `[]` when there is none. |
| R13 | red under a fault | 2 | yes | Rule 3 of §1 gains a third sentence, and rule 4 is replaced: |
| R34 | red under a fault | 2 | yes | The policy of §14 applies, with one change: an upgrade is added only when rule 3 allows it to be added to the  |
| R15 | red under a fault | 3 | yes | 4. A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, which rule  |
| R23 | red under a fault | 4 | yes | `GET /exposures` and `GET /summary` accept an `as_of` query parameter: a day, an integer from 0 to the highest |
| R26 | red under a fault | 4 | yes | The exposures are those open at the end of that day, with the `version` and `via` they had then. `exploited` i |
| R27 | red under a fault | 4 | yes | The summary's `day` is `as_of`, and its counts and `risk` are worked out from those exposures with weights on  |
| R11 | red under a fault | 6 | yes | Each is named by its package name, in package order, without repeats; the list is empty when no top-level pack |
| R25 | red under a fault | 6 | yes | With `as_of`, the response shows the fleet as it stood at the end of that day, after every request whose `day` |
| R29 | red under a fault | 6 | yes | `GET /deployments/{deployment_id}` accepts `as_of` too, with the same rule, and shows the deployment as it sto |
| R35 | red under a fault | 6 | yes | When a walk adds nothing, take the first exposure on the list that a set of upgrades of its deployment, which  |
| R14 | red under a fault | 8 | yes | 3. … After a deployment's upgrades in a plan are carried out together, every requirement of an upgraded packag |
| R10 | red under a fault | 9 | yes | Every exposure gains `via`: the top-level packages from which the exposure's package can be reached by followi |
| R3 | red under a fault | 11 | yes | A release may carry `"requires"`: a list of up to 10 requirements, each naming another package of the same eco |
