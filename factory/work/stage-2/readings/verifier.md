# Verifier readings of numbers in stage 2 (values.md)

Format: `V<k>.<i> | op | number | unit | what it applies to`. `-` in the op column means the number is illustrative or a cross-reference, not a rule; `-` in the unit column means dimensionless.

| V | op | number | unit | applies to |
|---|---|---|---|---|
| V1.1 | - | - | - | cross-reference to section 3 |
| V1.2 | - | - | - | cross-reference to section 9 of stage-1.md |
| V2.1 | = | 6 | parts | number of parts in stage 2 |
| V5.1 | = | 2 | packages | libz in wren and libz in crane are two packages |
| V9.1 | - | - | - | cross-reference to section 1 |
| V9.2 | - | - | - | cross-reference to section 14 |
| V11.1 | - | - | - | release example version |
| V11.2 | - | - | - | release example day |
| V11.3 | - | - | - | scan example version |
| V11.4 | - | - | - | plan example version |
| V12.1 | - | - | - | cross-reference to section 3 ordering |
| V15.1 | <= | 64 | characters | maximum version text length |
| V16.1 | - | - | - | two versions are the same version (definition) |
| V19.1 | <= | 9 | digits | maximum digits in a number |
| V19.2 | - | - | - | no leading zero |
| V19.3 | >= | 0 | - | 0 itself is an allowed number |
| V20.1 | - | - | - | cross-reference to string ordering in section 3 |
| V21.1 | = | 3 | components | plain MAJOR.MINOR.PATCH components |
| V21.2 | = | 3 | numbers | plain MAJOR.MINOR.PATCH numbers |
| V24.1 | - | - | - | identifier first character class 0-9 |
| V24.2 | - | - | - | identifier first character class 9/A-Z/a-z |
| V26.1 | - | - | - | wren versions compare by the following rules |
| V29.1 | - | - | - | two pre-releases compare identifier by identifier |
| V29.2 | - | - | - | two numeric identifiers compare as numbers |
| V29.3 | - | - | - | two alphanumeric identifiers compare as strings |
| V31.1 | - | - | - | heron version example 2.0 |
| V31.2 | - | - | - | heron version example 1.4.2 |
| V31.3 | - | - | - | heron version example epoch ! |
| V31.4 | - | - | - | heron version example 1!0.3 |
| V31.5 | - | - | - | heron version example 2.0.post3 |
| V31.6 | - | - | - | heron version example 3.1.dev0 |
| V32.1 | = | 0 | epoch | version without epoch has epoch 0 |
| V33.1 | <= | 5 | numbers | heron release has one to five numbers |
| V35.1 | - | - | - | heron versions compare by the following rules |
| V39.1 | - | - | - | two suffixes of the same kind compare by number |
| V40.1 | - | - | - | crane version example 1.2 |
| V40.2 | - | - | - | crane version example 1.2-3 |
| V40.3 | - | - | - | crane version example revision 3 |
| V40.4 | - | - | - | crane version example epoch 2 |
| V40.5 | - | - | - | crane version example upstream 0.9~rc1 |
| V40.6 | - | - | - | crane version example revision 1 |
| V40.7 | - | - | - | crane version example upstream 1.10+dfsg.1 |
| V41.1 | - | - | - | crane char class starts with 0-9 |
| V41.2 | - | - | - | crane char class includes 9, A-Z, a-z |
| V41.3 | <= | 9 | digits | maximum digits per digit run in crane |
| V42.1 | = | 0 | revision | version without a revision has revision 0 |
| V43.1 | - | - | - | crane versions compare by epoch, upstream, revision |
| V44.1 | - | - | - | two parts compare by alternating runs |
| V45.1 | - | - | - | two digit runs compare as numbers |
| V45.2 | = | 0 | - | empty digit run is 0 |
| V46.1 | - | - | - | non-digit run ordering ~ < end < letter < . < + |
| V49.1 | - | - | - | cross-reference to rule 3 |
| V49.2 | - | - | - | cross-reference to rule 4 |
| V49.3 | - | - | - | cross-reference to section 1 |
| V51.1 | - | - | - | cross-reference to rule 3 |
| V52.1 | - | - | - | example upgrade heron libz to 2.0 on d1-d3 |
| V52.2 | - | - | - | example upgrade heron libz to 2.1 on d4 |
| V52.3 | - | - | - | example upgrade crane libz to 2.0 |
| V53.1 | - | - | - | yank example day |
| V53.2 | = | 200 | status | successful POST /yanks response status |
| V53.3 | - | - | - | yank response example version 2.0 (as released) |
| V53.4 | - | - | - | yank example day in answer |
| V57.1 | - | - | - | cross-reference to section 12 |
| V58.1 | - | - | - | cross-reference to rule 3 |
| V58.2 | - | - | - | cross-reference to rule 1 |
| V59.1 | - | - | - | freeze example from 12 |
| V59.2 | - | - | - | freeze example until 15 |
| V59.3 | - | - | - | freeze example day 10 |
| V59.4 | = | 201 | status | successful POST /freezes response status |
| V59.5 | - | - | - | freeze response example from 12 |
| V59.6 | - | - | - | freeze response example until 15 |
| V59.7 | - | - | - | freeze response example day 10 |
| V62.1 | - | - | - | cross-reference to section 12 |
| V64.1 | - | - | - | cross-reference to rule 3 |
| V64.2 | - | - | - | cross-reference to rule 1 |
| V75.1 | = | 5 | fields | summary has five fields |
| V76.1 | = | 5 | options | ecosystem select has five options |
| V76.2 | = | 4 | ecosystems | four ecosystems plus empty string |
| V77.1 | = | 50 | exposures | dashboard shows the first 50 exposures |
| V84.1 | - | - | - | cross-reference to section 14 |
