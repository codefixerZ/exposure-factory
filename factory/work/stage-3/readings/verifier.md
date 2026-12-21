# Verifier readings of numbers in stage 3 (values.md)

Format: `V<k>.<i> | op | number | unit | what it applies to`. `-` in the op column means the number is illustrative or a cross-reference, not a rule.

| V | op | number | unit | applies to |
|---|---|---|---|---|
| V1.1 | - | - | - | cross-reference to section 3 of stage-1.md |
| V1.2 | - | - | - | cross-reference to section 10 of stage-1.md |
| V2.1 | - | - | - | prose count of three parts in stage 3 |
| V3.1 | <= | 10 | requirements | length of a release's `requires`; 10 accepted, 11 is 422; empty list allowed |
| V4.1 | - | - | - | illustrative day 3 in the release example |
| V6.1 | - | - | - | cross-reference to section 3 (ranges) |
| V13.1 | - | - | - | cross-reference to rule 3 of section 1 |
| V13.2 | - | - | - | "third sentence" ordinal, not a limit |
| V13.3 | - | - | - | cross-reference to rule 4 of section 1 |
| V15.1 | - | - | - | cross-reference to rule 3 |
| V20.1 | - | 3 | slots | example: three slots available; exposure closed by api, worker, libz (3 slots) |
| V20.2 | - | - | - | cross-reference to rule 4 |
| V20.3 | < | 3 | slots | boundary of the example: with three slots available, a plan taking fewer than three slots is what rule 4 forbids when a closing set of three exists; the plan must take exactly the three upgrades (api 2.0.0, worker 2.0.0, libz 1.1.0) |
| V22.1 | = | 2 | slots | example: with two slots no set fits (needs 3) so exposure may stay open |
| V23.1 | in [0, max] | 0 and highest accepted day | day | `as_of` valid range inclusive at both ends; max+1 is 422; negative, non-integer, empty is 422 |
| V27.1 | - | - | - | cross-reference to section 11 (weights on `as_of`) |
| V34.1 | - | - | - | cross-reference to section 14 |
| V34.2 | - | - | - | cross-reference to rule 3 |
| V34.3 | - | - | - | cross-reference to rule 3 |
| V35.1 | - | - | - | cross-reference to rule 3 |
