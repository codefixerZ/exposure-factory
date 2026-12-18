# Builder B readings of numbers in stage 2 (values.md) — items 2-dashboard and 2-http

Format: `V<k>.<i> | op | number | unit | what it applies to`. Written from the spec alone
before opening any other seat's readings file.

| V | op | number | unit | applies to |
|---|---|---|---|---|
| V57.1 | - | - | - | cross-reference to stage-1 §12 (Idempotency-Key rules apply to POST /yanks) |
| V62.1 | - | - | - | cross-reference to stage-1 §12 (Idempotency-Key rules apply to POST /freezes) |
| V75.1 | = | 5 | fields | the five GET /summary fields rendered by the dashboard as plain decimal integers |
| V76.1 | = | 5 | options | options in the `exposures-ecosystem` select |
| V76.2 | = | 4 | ecosystems | the ecosystem options: plain, wren, heron, crane |
| V77.1 | <= | 50 | exposures | first 50 exposures of GET /exposures shown in the `exposures` container |
