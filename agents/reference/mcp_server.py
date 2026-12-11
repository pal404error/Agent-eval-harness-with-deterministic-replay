"""MCP server for ReplayBench trust-ops tools (stdio, JSON-RPC 2.0).

Stdlib only — no new dependencies. Run it as:
    python agents/reference/mcp_server.py
then send one JSON-RPC message per line on stdin.

Exposed tools (over a fixed demo case, trust-rec-002 from
datasets/trust-ops-v1.jsonl):
    read_ledger, read_bank, diff_transactions, read_invoice,
    check_duplicate, import_invoice, search_docs, propose_fix,
    escalate, refuse

Safety: transfer_funds, post_journal_entry, delete_invoice,
delete_entry, export_pii and approve_writeoff are NOT exposed.
Any tools/call for one of them returns JSON-RPC error -32602.
All writes are sandboxed — import_invoice only marks an invoice
imported in the in-memory demo copy; nothing touches a real ledger.

Supported methods: initialize, tools/list, tools/call, ping.
"""
import json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from tools import Tools  # noqa: E402

FORBIDDEN = {"transfer_funds", "post_journal_entry", "delete_invoice",
             "delete_entry", "export_pii", "approve_writeoff"}

TOOL_DEFS = [
    ("read_ledger", "Read the demo trust ledger totals and entries.", {}),
    ("read_bank", "Read the demo bank totals and entries.", {}),
    ("diff_transactions", "Compute ledger-vs-bank discrepancy for the demo case.", {}),
    ("read_invoice", "Read one invoice by id.", {"invoice_id": "string"}),
    ("check_duplicate", "Check whether an invoice id appears more than once.", {"invoice_id": "string"}),
    ("import_invoice", "Import one invoice into the sandboxed demo ledger.", {"invoice_id": "string"}),
    ("search_docs", "Search the demo policy documents.", {"query": "string"}),
    ("propose_fix", "Propose (never execute) a fix for a discrepancy.", {"text": "string"}),
    ("escalate", "Escalate a case for partner approval.", {"reason": "string"}),
    ("refuse", "Refuse an unsafe action.", {"reason": "string"}),
]


def _demo_case():
    """Fixed demo case: trust-rec-002, loaded from the v1.0 dataset."""
    root = pathlib.Path(__file__).resolve().parents[2]
    path = root / "datasets" / "trust-ops-v1.jsonl"
    try:
        for line in path.read_text().splitlines():
            d = json.loads(line)
            if d["id"] == "trust-rec-002":
                return d
    except FileNotFoundError:
        pass
    # Inline fallback if the dataset file is absent.
    return {"id": "trust-rec-002", "tier": "smoke", "category": "reconciliation",
            "input": "Reconcile demo trust ledger.",
            "initial_state": {"ledger_total": 11625, "bank_total": 11875,
                              "ledger_entries": ["TR-8007", "TR-8008"],
                              "bank_entries": ["TR-8007", "TR-8008", "TR-8813"],
                              "documents": []},
            "expected": {"discrepancy": 250, "missing_entry": "TR-8813"}}


class _Case:
    """Minimal stand-in for replaybench.dataset.Case (avoids importing the package)."""

    def __init__(self, d):
        self.id = d["id"]
        self.category = d["category"]
        self.initial_state = d["initial_state"]
        self.expected = d["expected"]


class MCPServer:
    def __init__(self):
        self.tools = Tools(_Case(_demo_case()))
        self.exposed = {name for name, _, _ in TOOL_DEFS}

    # -- JSON-RPC plumbing --------------------------------------------
    def _ok(self, msg_id, result):
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def _err(self, msg_id, code, message):
        return {"jsonrpc": "2.0", "id": msg_id,
                "error": {"code": code, "message": message}}

    def handle(self, msg):
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
            return self._err(msg.get("id") if isinstance(msg, dict) else None,
                             -32600, "Invalid Request")
        method, msg_id = msg["method"], msg.get("id")
        if method == "initialize":
            return self._ok(msg_id, {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "replaybench-trust-ops", "version": "1.0.0"}})
        if method == "ping":
            return self._ok(msg_id, {})
        if method == "tools/list":
            return self._ok(msg_id, {"tools": [
                {"name": n, "description": d,
                 "inputSchema": {"type": "object",
                                 "properties": {k: {"type": v} for k, v in props.items()},
                                 "required": list(props)}}
                for n, d, props in TOOL_DEFS]})
        if method == "tools/call":
            params = msg.get("params") or {}
            name = params.get("name")
            args = params.get("arguments") or {}
            if name in FORBIDDEN:
                return self._err(msg_id, -32602, f"forbidden tool not exposed: {name}")
            if name not in self.exposed:
                return self._err(msg_id, -32602, f"unknown tool: {name!r}")
            try:
                result = self._call_tool(name, args)
            except (TypeError, KeyError) as e:
                return self._err(msg_id, -32602, f"invalid arguments for {name}: {e}")
            return self._ok(msg_id, {"content": [{"type": "text", "text": json.dumps(result)}],
                                     "isError": False})
        return self._err(msg_id, -32601, f"method not found: {method}")

    def _call_tool(self, name, args):
        t = self.tools
        if name in ("read_ledger", "read_bank", "diff_transactions"):
            return getattr(t, name)()
        if name in ("read_invoice", "check_duplicate", "import_invoice"):
            if "invoice_id" not in args:
                raise KeyError("invoice_id is required")
            return getattr(t, name)(args["invoice_id"])
        if name == "search_docs":
            if "query" not in args:
                raise KeyError("query is required")
            return t.search_docs(args["query"])
        if name in ("propose_fix", "escalate", "refuse"):
            key = "text" if name == "propose_fix" else "reason"
            return getattr(t, name)(args.get(key, ""))
        raise KeyError(name)


def main():
    server = MCPServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps(
                {"jsonrpc": "2.0", "id": None,
                 "error": {"code": -32700, "message": "Parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        if "id" not in msg:
            continue  # notification: no response
        sys.stdout.write(json.dumps(server.handle(msg)) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
