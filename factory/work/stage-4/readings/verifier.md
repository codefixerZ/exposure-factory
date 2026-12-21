# Verifier readings of numbers in stage 4 (values.md)

Format: `V<k>.<i> | op | number | unit | what it applies to`. `-` in the op column means the number is illustrative or a cross-reference, not a rule.

| V | op | number | unit | applies to |
|---|---|---|---|---|
| V1.1 | - | - | - | stages 1 to 3 are named, not a limit |
| V1.2 | - | - | - | same |
| V2.1 | - | - | - | cross-reference to section 3 / stage-1.md |
| V2.2 | - | - | - | cross-reference to section 9 / stage-1.md |
| V3.1 | - | - | - | count of parts in prose, not a rule |
| V5.1 | - | - | - | example amendment `day` |
| V5.2 | - | - | - | example amendment `severity` |
| V5.3 | - | 200 | status | amendment success status |
| V5.4 | - | - | - | example withdrawal `day` |
| V5.5 | - | 200 | status | withdrawal success status |
| V6.1 | - | - | - | cross-reference to section 7 (ranges / severity validation) |
| V8.1 | - | - | - | cross-reference to section 12 (Idempotency-Key) |
| V9.1 | - | - | - | cross-reference to section 7 (flagging) |
| V11.1 | - | - | - | example flag `day` |
| V11.2 | - | - | - | example `since` |
| V11.3 | - | 200 | status | flag success status |
| V11.4 | - | - | - | example `exploited_day` equal to `since` |
| V12.1 | >= | 0 | day | `since` lower bound inclusive; upper bound is the flag's own `day`, inclusive (since == day is valid) |
| V15.1 | - | - | - | cross-reference to section 7 |
| V16.1 | - | - | - | cross-reference to rule 2 of section 1 |
| V16.2 | - | - | - | cross-reference to section 9 |
| V16.3 | - | - | - | cross-reference to rule 5 |
| V16.4 | - | - | - | cross-reference to rule 5 |
| V19.1 | - | - | - | cross-reference to rule 2 |
| V20.1 | - | - | - | cross-reference to rule 5 |
| V20.2 | - | - | - | cross-reference to section 9 |
| V22.1 | <= | 14 | days | a scan `day` may be at most 14 below the highest accepted `day` (diff 14 accepted, 15 is 409 stale_time) |
| V24.1 | - | - | - | cross-reference to section 3 |
| V30.1 | - | - | - | example acceptance `until` |
| V30.2 | - | - | - | example acceptance `day` |
| V30.3 | - | 201 | status | acceptance success status |
| V30.4 | - | - | - | example `from` equals the request `day` |
| V30.5 | - | - | - | example `until` |
| V34.1 | - | - | - | cross-reference to section 12 |
| V37.1 | - | - | - | cross-reference to section 11 (weight) |
| V37.2 | = | 0 | weight | weight of an exposure accepted on the day read |
| V38.1 | - | - | - | rule 4 reference, not a number |
| V40.1 | - | - | - | cross-reference to section 8 |
| V45.1 | - | - | - | stage 3 reference |
