# Builder A readings of numbers in stage 2 (values.md) - item 2-core

Format: `V<k>.<i> | op | number | unit | what it applies to`. Written from the spec and handoff
values before opening any other seat's readings file.

| V | op | number | unit | applies to |
|---|---|---|---|---|
| V1.1 | - | - | - | cross-reference to section 3 of stage-1.md |
| V1.2 | - | - | - | cross-reference to section 9 of stage-1.md |
| V2.1 | - | - | - | stage 2 has six parts (structural count) |
| V5.1 | - | - | - | illustrative: two packages distinguished by ecosystem |
| V9.1 | - | - | - | range of stage-1 sections referenced begins at §1 |
| V9.2 | - | - | - | range of stage-1 sections referenced ends at §14 |
| V11.1 | - | - | - | release example version |
| V11.2 | - | - | - | release example day |
| V11.3 | - | - | - | deployment package example version |
| V11.4 | - | - | - | plan upgrade example version |
| V12.1 | - | - | - | cross-reference to section 3 of stage-1.md |
| V15.1 | <= | 64 | characters | version text maximum length before 422 validation_failed |
| V16.1 | = | 2 | versions | two versions are the same version when neither is older |
| V19.1 | <= | 9 | digits | a number has at most 9 digits |
| V19.2 | - | - | - | a number has no leading zero |
| V19.3 | >= | 0 | number | 0 itself is allowed as a number |
| V20.1 | - | - | - | cross-reference to section 3 of stage-1.md |
| V21.1 | - | - | - | cross-reference to section 3 of stage-1.md |
| V21.2 | = | 3 | numbers | plain version has three numbers separated by dots |
| V24.1 | - | - | - | identifier allowed digit characters 0-9 (start) |
| V24.2 | - | - | - | identifier allowed digit characters 0-9 (end) |
| V26.1 | = | 2 | versions | pair of wren versions compared |
| V29.1 | = | 2 | pre-releases | pair of pre-releases compared identifier by identifier |
| V29.2 | = | 2 | identifiers | two numeric identifiers compare as numbers |
| V29.3 | = | 2 | identifiers | two alphanumeric identifiers compare as strings |
| V31.1 | - | - | - | illustrative heron version 2.0 |
| V31.2 | - | - | - | illustrative heron version 1.4.2 |
| V31.3 | - | - | - | illustrative heron version 1!0.3 |
| V31.4 | - | - | - | illustrative heron version 1!0.3 |
| V31.5 | - | - | - | illustrative heron version 2.0.post3 |
| V31.6 | - | - | - | illustrative heron version 3.1.dev0 |
| V32.1 | = | 0 | epoch | heron version without an epoch has epoch 0 |
| V33.1 | <= | 5 | numbers | heron release is one to five numbers separated by dots |
| V35.1 | = | 2 | versions | pair of heron versions compared |
| V39.1 | = | 2 | suffixes | two suffixes of the same kind compare by their number |
| V40.1 | - | - | - | illustrative crane version 1.2 |
| V40.2 | - | - | - | illustrative crane version 1.2-3 |
| V40.3 | - | - | - | illustrative crane version revision 3 |
| V40.4 | - | - | - | illustrative crane version epoch 2 |
| V40.5 | - | - | - | illustrative crane version 0.9~rc1-1 |
| V40.6 | - | - | - | illustrative crane version 1.10+dfsg.1 |
| V40.7 | - | - | - | illustrative crane version 1.10+dfsg.1 |
| V41.1 | - | - | - | crane part allowed digit characters 0-9 (start) |
| V41.2 | - | - | - | crane part allowed digit characters 0-9 (end) |
| V41.3 | <= | 9 | digits | a run of digits in a crane upstream or revision is at most 9 digits long |
| V42.1 | = | 0 | revision | crane version without a revision has revision 0 |
| V43.1 | = | 2 | versions | pair of crane versions compared |
| V44.1 | = | 2 | parts | two crane parts compare by alternating runs |
| V45.1 | = | 2 | digit runs | two digit runs compare as numbers |
| V45.2 | = | 0 | digit run value | an empty digit run compares as 0 |
| V46.1 | = | 2 | non-digit runs | two non-digit runs compare character by character |
| V53.1 | - | - | - | yank example day |
| V53.2 | = | 200 | status | successful POST /yanks response status |
| V53.3 | - | - | - | yank example release version |
| V53.4 | - | - | - | yank example day |
| V59.1 | - | - | - | freeze example from day |
| V59.2 | - | - | - | freeze example until day |
| V59.3 | - | - | - | freeze example day |
| V59.4 | = | 201 | status | successful POST /freezes response status |
| V59.5 | - | - | - | freeze response example from day |
| V59.6 | - | - | - | freeze response example until day |
| V59.7 | - | - | - | freeze response example day |
