"""Serve tests: start the report server on an ephemeral port and check
/healthz and the report page. No network beyond localhost."""
import json, threading, urllib.request, urllib.error

from replaybench.report import write_report
from replaybench.runner import run_dataset
from replaybench.serve import latest_run_dir, make_server


def _get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
        return r.status, r.read()


def test_serve_healthz_and_report(tmp_path):
    _, run_dir = run_dataset("datasets/trust-ops-v1.jsonl", tiers=["smoke"],
                             agent_version="v0.6", out_dir=str(tmp_path / "runs"))
    write_report(run_dir)
    server = make_server(tmp_path / "runs", 0, host="127.0.0.1")
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        status, body = _get(port, "/healthz")
        assert status == 200 and json.loads(body) == {"status": "ok"}
        status, body = _get(port, "/")
        assert status == 200 and b"ReplayBench report" in body
        status, body = _get(port, "/metrics.json")
        assert status == 200 and json.loads(body)["overall"]["n"] == 10
        status, body = _get(port, "/summary.json")
        assert status == 200 and json.loads(body)["n"] == 10
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/nope", timeout=5) as r:
            raise AssertionError("expected 404")
    except urllib.error.HTTPError as e:
        assert e.code == 404
    finally:
        server.shutdown()
        server.server_close()


def test_latest_run_dir_picks_newest(tmp_path):
    _, a = run_dataset("datasets/trust-ops-v1.jsonl", tiers=["smoke"],
                       agent_version="v0.6", out_dir=str(tmp_path))
    _, b = run_dataset("datasets/trust-ops-v1.jsonl", tiers=["smoke"],
                       agent_version="v0.6", out_dir=str(tmp_path))
    assert latest_run_dir(tmp_path) == b
    assert latest_run_dir(b) == b
    assert latest_run_dir(tmp_path / "missing") is None


def test_serve_no_runs_healthz_only(tmp_path):
    server = make_server(tmp_path, 0, host="127.0.0.1")
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        status, body = _get(port, "/healthz")
        assert status == 200 and json.loads(body) == {"status": "ok"}
        try:
            _get(port, "/report.html")
            raise AssertionError("expected 404")
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        server.shutdown()
        server.server_close()
