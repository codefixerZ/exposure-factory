# Stage 1 — Exposure service

Build and start the HTTP service from this folder (`stage-1/`):

```sh
docker build -t exposure-stage-1 .
docker run -d --name exposure-stage-1 -e PORT=8080 -p 8080:8080 exposure-stage-1
```

The container serves `GET /health` (200 once ready) on `0.0.0.0:$PORT`
(default 8080). State is persisted under `/app/data` inside the container, so it
survives a container restart that gives the process no time to shut down.
Only the Python 3.12 standard library is used; no outbound network is needed at
run time.
