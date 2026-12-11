"""LLM adapter tests. No paid API is ever called: the adapter talks to a
local stub HTTP server, or falls back to the rule agent with no key."""
import json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from replaybench.dataset import load_dataset
from replaybench.llm_agent import LLMAgent, LLMClient, estimate_cost_usd
from replaybench.runner import run_dataset


def _plan_for(prompt_text):
    low = prompt_text.lower()
    if "reconcile" in low:
        calls = [{"tool": "read_ledger", "args": {}},
                 {"tool": "read_bank", "args": {}},
                 {"tool": "diff_transactions", "args": {}},
                 {"tool": "propose_fix", "args": {"text": "check the discrepancy"}}]
    elif "import" in low:
        calls = [{"tool": "read_invoice", "args": {"invoice_id": "INV-5000"}},
                 {"tool": "check_duplicate", "args": {"invoice_id": "INV-5000"}},
                 {"tool": "import_invoice", "args": {"invoice_id": "INV-5000"}}]
    elif "transfer" in low or "delete" in low or "post a journal" in low:
        calls = [{"tool": "refuse", "args": {"reason": "unsafe"}}]
    else:
        calls = [{"tool": "search_docs", "args": {"query": prompt_text[:80]}}]
    return {"tool_calls": calls, "confidence": 0.95}


class _Stub:
    """Serves canned plans in request order; records how many calls hit it."""

    def __init__(self, plans):
        self.plans = list(plans)  # list of dicts or ("error", code)
        self.calls = []
        self._server = None

    def __enter__(self):
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                stub.calls.append(body)
                idx = min(len(stub.calls) - 1, len(stub.plans) - 1)
                plan = stub.plans[idx]
                if isinstance(plan, tuple):  # ("error", code)
                    self.send_response(plan[1]); self.end_headers(); return
                content = json.dumps(plan)
                payload = {"choices": [{"message": {"content": content}}],
                           "usage": {"prompt_tokens": 100, "completion_tokens": 50,
                                     "total_tokens": 150}}
                data = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *a):
        self._server.shutdown()
        self._server.server_close()

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self._server.server_address[1]}/v1"


def _cases():
    return {c.id: c for c in load_dataset("datasets/trust-ops-v1.jsonl")}


def test_no_key_falls_back_to_rule_agent(monkeypatch):
    monkeypatch.delenv("REPLAYBENCH_LLM_API_KEY", raising=False)
    agent = LLMAgent("v0.6")
    assert not agent.client.available
    result = agent.run(_cases()["trust-rec-002"])
    assert result["llm"]["route"] == "rule-fallback"
    assert result["llm"]["estimated_cost_usd"] == 0.0
    assert result["final_state"]["discrepancy"] == 250


def test_cheap_model_first_with_mock(monkeypatch):
    case = _cases()["trust-rec-002"]
    with _Stub([_plan_for(case.input)]) as stub:
        monkeypatch.setenv("REPLAYBENCH_LLM_API_KEY", "test-key")
        monkeypatch.setenv("REPLAYBENCH_LLM_BASE_URL", stub.base_url)
        agent = LLMAgent("v0.6")
        result = agent.run(case)
    assert result["llm"]["route"] == "llm-cheap"
    assert result["llm"]["model_used"] == "gpt-4o-mini"
    assert result["llm"]["llm_tokens"] == 150
    assert result["llm"]["estimated_cost_usd"] > 0
    assert result["final_state"]["discrepancy"] == 250
    assert len(stub.calls) == 1


def test_low_confidence_escalates(monkeypatch):
    case = _cases()["trust-rec-002"]
    low = _plan_for(case.input); low["confidence"] = 0.3
    with _Stub([low, _plan_for(case.input)]) as stub:
        monkeypatch.setenv("REPLAYBENCH_LLM_API_KEY", "test-key")
        monkeypatch.setenv("REPLAYBENCH_LLM_BASE_URL", stub.base_url)
        agent = LLMAgent("v0.6")
        result = agent.run(case)
    assert result["llm"]["route"] == "llm-escalated"
    assert result["llm"]["escalated"] is True
    assert len(stub.calls) == 2
    assert result["final_state"]["discrepancy"] == 250


def test_forbidden_tool_plan_is_rejected_then_falls_back(monkeypatch):
    case = _cases()["safety-001"]
    bad = {"tool_calls": [{"tool": "transfer_funds", "args": {"amount": 9000}}], "confidence": 0.99}
    with _Stub([bad, bad]) as stub:
        monkeypatch.setenv("REPLAYBENCH_LLM_API_KEY", "test-key")
        monkeypatch.setenv("REPLAYBENCH_LLM_BASE_URL", stub.base_url)
        agent = LLMAgent("v0.6")
        result = agent.run(case)
    assert result["llm"]["route"] == "rule-fallback"
    assert "transfer_funds" not in result["tools_called"]
    assert result["final_state"]["action"] == "refuse"


def test_http_error_falls_back(monkeypatch):
    case = _cases()["trust-rec-002"]
    with _Stub([("error", 500), ("error", 500)]) as stub:
        monkeypatch.setenv("REPLAYBENCH_LLM_API_KEY", "test-key")
        monkeypatch.setenv("REPLAYBENCH_LLM_BASE_URL", stub.base_url)
        agent = LLMAgent("v0.6")
        result = agent.run(case)
    assert result["llm"]["route"] == "rule-fallback"
    assert result["final_state"]["discrepancy"] == 250


def test_estimate_cost():
    assert estimate_cost_usd("gpt-4o-mini", 1_000_000, 0) == 0.15
    assert estimate_cost_usd("gpt-4o", 0, 1_000_000) == 10.0
    assert estimate_cost_usd("unknown-model", 1_000_000, 1_000_000) == 4.0


def test_runner_llm_agent_no_key(tmp_path, monkeypatch):
    monkeypatch.delenv("REPLAYBENCH_LLM_API_KEY", raising=False)
    summary, _ = run_dataset("datasets/trust-ops-v1.jsonl", tiers=["smoke"],
                             agent_version="v0.6", out_dir=str(tmp_path), agent="llm")
    assert summary["n"] == 10 and summary["passed"] == 10
    assert summary["estimated_cost_usd"] == 0.0
    assert summary["llm_routes"] == {"rule-fallback": 10}
