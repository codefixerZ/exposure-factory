# Builder B readings of numbers in stage 1 (values.md) — item 1-http

Format: `V<k>.<i> | op | number | unit | what it applies to`. Written from the spec alone for the
R-ids of 1-http (R11-R12, R34, R118-R119; the handoff lists no numbers for those R-ids) plus
the resource-limit rows the ledger places under 1-http (R13-R19, R120) whose numbers live in
the Dockerfile/RUN.md I own.

| V | op | number | unit | applies to |
|---|---|---|---|---|
| V13.1 | <= | 2 | vCPU | container CPU limit for the service |
| V14.1 | <= | 3 | GiB | container memory limit for the service |
| V15.1 | <= | 60 | seconds | container start to first 200 from GET /health |
| V16.1 | <= | 50 | requests in flight | concurrent requests the service must serve |
| V17.1 | <= | 20 | teams | max data volume fixture |
| V17.2 | <= | 300 | deployments | max data volume fixture |
| V17.3 | <= | 100 | packages | max data volume fixture |
| V17.4 | <= | 3000 | releases | max data volume fixture |
| V17.5 | <= | 600 | advisories | max data volume fixture |
| V17.6 | <= | 30 | packages per deployment | max data volume fixture |
| V17.7 | <= | 180 | days | max data volume fixture |
| V18.1 | <= | 1 | seconds | per-request timeout for every request except the two below |
| V18.2 | <= | 10 | seconds | per-request timeout for POST /_test/reset and POST /_test/import |
