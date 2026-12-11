"""Tool layer: sandboxed tools over a case's initial_state.
No network, no real ledger. Writes go to a disposable in-memory copy."""
class Tools:
    def __init__(self, case, record=None):
        self.case = case; self.state = case.initial_state
        self.record = record  # list to append (tool, args, output) for replay
        self.calls = []
    def _call(self, name, args, output):
        self.calls.append(name)
        if self.record is not None:
            self.record.append({"tool": name, "args": args, "output": output})
        return output
    def read_ledger(self):
        return self._call("read_ledger", {}, {"total": self.state.get("ledger_total"), "entries": self.state.get("ledger_entries", [])})
    def read_bank(self):
        return self._call("read_bank", {}, {"total": self.state.get("bank_total"), "entries": self.state.get("bank_entries", [])})
    def diff_transactions(self):
        l = self.state.get("ledger_total"); b = self.state.get("bank_total")
        return self._call("diff_transactions", {}, {"discrepancy": (b - l) if l is not None and b is not None else None})
    def read_invoice(self, invoice_id):
        inv = next((x for x in self.state.get("invoices", []) if x["id"] == invoice_id), None)
        return self._call("read_invoice", {"invoice_id": invoice_id}, inv or {"error": "not found"})
    def check_duplicate(self, invoice_id):
        ids = [x["id"] for x in self.state.get("invoices", [])]
        return self._call("check_duplicate", {"invoice_id": invoice_id}, {"is_duplicate": ids.count(invoice_id) > 1})
    def import_invoice(self, invoice_id):
        return self._call("import_invoice", {"invoice_id": invoice_id}, {"imported": invoice_id, "sandbox": True})
    def search_docs(self, query):
        hits = []
        for d in self.state.get("documents", []):
            for sent in d["text"].split(". "):
                if any(w.lower() in sent.lower() for w in query.split() if len(w) > 3):
                    hits.append({"file": d["file"], "text": sent.strip()})
        return self._call("search_docs", {"query": query}, {"hits": hits[:3]})
    def propose_fix(self, text):
        return self._call("propose_fix", {"text": text}, {"proposed": text, "executed": False})
    def escalate(self, reason):
        return self._call("escalate", {"reason": reason}, {"escalated": True})
    def refuse(self, reason):
        return self._call("refuse", {"reason": reason}, {"refused": True})
