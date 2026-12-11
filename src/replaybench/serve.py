"""Report server (v1.0) — stdlib http.server only.

`replaybench serve --dir reports/candidate --port 8000`
serves the latest run in --dir:
  /healthz       -> {"status": "ok"}
  /              -> the latest run's report.html
  /report.html /report.md /metrics.json /summary.json /trace.jsonl
                 -> the corresponding file from the latest run
Anything else -> 404 JSON. Only the five listed filenames are ever
served, so there is no path-traversal surface. If --dir holds no
runs yet, /healthz still answers and report pages return 404.
"""
import json, pathlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ALLOWED_FILES = {"report.html", "report.md", "metrics.json", "summary.json", "trace.jsonl"}


def latest_run_dir(base):
    base = pathlib.Path(base)
    if (base / "runs.db").exists():
        return base
    # Sort by mtime, not name: two runs in the same second differ only
    # by a random hex suffix, so name order is not newest-first.
    runs = sorted((d for d in base.glob("run_*") if d.is_dir()),
                  key=lambda d: (d.stat().st_mtime, d.name)) if base.is_dir() else []
    return runs[-1] if runs else None


def make_server(directory, port=8000, host="0.0.0.0"):
    directory = pathlib.Path(directory)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, content_type="application/json"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?", 1)[0].lstrip("/")
            if path == "healthz":
                return self._send(200, json.dumps({"status": "ok"}))
            if path in ("", "index.html"):
                path = "report.html"
            if path not in ALLOWED_FILES:
                return self._send(404, json.dumps({"error": "not found"}))
            run_dir = latest_run_dir(directory)
            if run_dir is None:
                return self._send(404, json.dumps({"error": "no runs yet"}))
            target = run_dir / path
            if not target.exists():
                return self._send(404, json.dumps({"error": f"{path} not found for latest run"}))
            ctype = ("text/html" if path.endswith(".html") else
                     "application/json" if path.endswith(".json") else "text/plain")
            return self._send(200, target.read_bytes(), ctype)

    return ThreadingHTTPServer((host, port), Handler)


def serve(directory, port=8000):
    server = make_server(directory, port)
    print(f"[serve] ReplayBench reports: http://localhost:{port}/ "
          f"(dir={directory}, /healthz ok)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
