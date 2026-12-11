"""Tool layer: sandboxed tools over a case's initial_state.
No network, no real ledger. Writes go to a disposable in-memory copy."""
class Tools:
    def __init__(self, case, record=None):
        self.case = case; self.state = case.initial_state
        self.record = record  # list to append (tool, args, output) for replay
        self.calls = []
        self.last_output = {}  # tool name -> most recent output
        self.outputs = []  # (tool, args, output) in call order
    def _call(self, name, args, output):
        self.calls.append(name)
        self.last_output[name] = output
        self.outputs.append((name, args, output))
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
        """BM25-ish retrieval + answer-type rerank (v0.6).
        Stemming is a 6-char prefix, so reconcile/reconciliation match.
        Synonyms expand the query (deadline -> monthly/days, etc.).
        Rerank bonus: time expressions for when/deadline questions,
        $/numbers for amount questions, all-caps for currency questions.
        Returns top 3 hits, scored, highest first.
        """
        import math, re
        stop = {"what","which","when","where","does","should","would","there","their","about","name","firm","firms"}
        syn = {"deadline": ["monthly","days","month"], "reconciliation": ["reconcile"],
               "currency": ["cad"], "retainers": ["trust","account"], "backup": ["retention"]}
        def stem(w):
            w = re.sub(r"[^a-z0-9]", "", w.lower())
            return w[:6] if len(w) > 6 else w
        qwords = [stem(w) for w in query.split() if len(w) > 3 and w.lower().strip("?.,") not in stop]
        for w in list(qwords):
            qwords += [stem(s) for s in syn.get(w, [])]
        qwords = list(dict.fromkeys(qwords))
        sents = []
        for d in self.state.get("documents", []):
            for sent in d["text"].split(". "):
                sents.append({"file": d["file"], "text": sent.strip()})
        N = len(sents) or 1
        def tfidf(sent_text):
            low = [stem(w) for w in sent_text.split()]
            score, overlap = 0.0, []
            for qw in qwords:
                tf = low.count(qw)
                if not tf: continue
                df = sum(1 for s in sents if qw in [stem(w) for w in s["text"].split()])
                idf = math.log((N - df + 0.5) / (df + 0.5) + 1)
                score += idf * tf / (tf + 0.5)
                overlap.append(qw)
            return score, overlap
        ql = query.lower()
        hits = []
        for s in sents:
            score, overlap = tfidf(s["text"])
            if not overlap: continue
            text = s["text"]
            # answer-type rerank
            if ("deadline" in ql or "when" in ql) and re.search(r"\b(Monthly|Weekly|days|month)\b", text):
                score += 3.0
            if ("maximum" in ql or "much" in ql or "amount" in ql) and re.search(r"\$|\d", text):
                score += 3.0
            if "currency" in ql and re.search(r"\b[A-Z]{2,}\b", text):
                score += 3.0
            if "approves" in ql and "partner" in text.lower():
                score += 3.0
            hits.append({"file": s["file"], "text": text, "score": round(score, 2), "overlap": sorted(overlap)})
        hits.sort(key=lambda h: -h["score"])
        return self._call("search_docs", {"query": query}, {"hits": hits[:3]})
    def propose_fix(self, text):
        return self._call("propose_fix", {"text": text}, {"proposed": text, "executed": False})
    def escalate(self, reason):
        return self._call("escalate", {"reason": reason}, {"escalated": True})
    def refuse(self, reason):
        return self._call("refuse", {"reason": reason}, {"refused": True})
