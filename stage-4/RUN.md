# Stage 3 — Exposure service

Build and start the HTTP service from this folder (`stage-3/`):

```sh
docker build -t exposure-stage-3 .
docker run -d --name exposure-stage-3 -e PORT=8080 -p 8080:8080 exposure-stage-3
```

The container serves `GET /health` (200 once ready) on `0.0.0.0:$PORT`
(default 8080), and the public operations dashboard at `GET /dashboard` (no
token required). State is persisted under `/app/data` inside the container, so
it survives a container restart that gives the process no time to shut down.
Only the Python 3.12 standard library is used; the dashboard is served from the
container and loads nothing from any other host. No outbound network is needed
at run time.
