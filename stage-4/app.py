"""Entry point for the stage-4 Exposure HTTP service.

Binds ``0.0.0.0:$PORT`` (default 8080) with a threaded HTTP server and keeps
state under ``$DATA_DIR`` (default ``/app/data``).
"""
from __future__ import annotations

import os
import signal
import sys
from http.server import ThreadingHTTPServer

try:
    from .core import Store
    from .http_api import make_handler
except ImportError:  # pragma: no cover - container runs this file as a script
    from core import Store
    from http_api import make_handler


class ExposureServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128


def main() -> int:
    port = int(os.environ.get("PORT", "8080"))
    data_dir = os.environ.get("DATA_DIR") or "/app/data"
    store = Store(data_dir)
    server = ExposureServer(("0.0.0.0", port), make_handler(store))

    def _stop(_signum, _frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        server.serve_forever(poll_interval=0.1)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
