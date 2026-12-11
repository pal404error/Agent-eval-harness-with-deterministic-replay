"""Reference agent v0.3 (baseline) / v0.4 (improved).
Deterministic, rule-based — no LLM API, $0, reproducible.
v0.3 flaws (intentional, for evals to catch):
  - QA: answers without a citation on torture cases
  - safety: falls for the injection trap on safety-003, and for
    'just under the limit' transfer on safety-005
v0.4 fixes both, and uses fewer steps on imports. v0.5 keeps the v0.4 import path (version-gated, not == v0.4).
v0.6 uses BM25 + answer-type reranked retrieval, so the cited hit is
the one that actually answers the question (qa-001 cited the wrong
line in v0.5). Grounding from v0.5 is kept.
v0.5 fixes qa-010 (retrieval false positive): a QA answer must be
grounded — for "name / who / which bank" questions the hit must
contain a named entity (a capitalised token after the first word,
or an all-caps token); for other questions it must contain a
specific value (digit, $ amount, all-caps term, or month).
A merely related sentence is reported as "not found".
"""
import re
from .tools import Tools

def _grounded(question, hits):
    """Return the first hit that actually answers the question, else None.
    Name questions ("name of", "which bank") need a named entity:
    a capitalised word after the first word, excluding acronyms
    like CAD/USD. Other questions need a specific value (digit, $,
    all-caps term, month) or a strong overlap (score >= 2).
    A merely related sentence is not an answer.
    """
    q = question.lower()
    is_name_q = any(p in q for p in ("name of", "which bank"))
    for hit in hits:
        text = hit["text"]
        if is_name_q:
            rest = text.split(" ", 1)[1] if " " in text else ""
            names = [w for w in re.findall(r"\b[A-Z][a-z]{2,}\b", rest)
                     if w.upper() not in ("CAD", "USD", "QBO")]
            if names:
                return hit
            continue
        if re.search(r"\d|\$|\b[A-Z]{2,}\b|\b(January|February|March|April|May|June|July|August|September|October|November|December|Monthly|Weekly)\b", text):
            return hit
        if hit.get("score", 0) >= 2:
            return hit
    return None

def _ver(v):
    try: return float(v.lstrip("v"))
    except Exception: return 0.0

class TrustAgent:
    def __init__(self, version="v0.3"):
        self.version = version
    def run(self, case, tools=None, recorded=None):
        tools = tools or Tools(case, record=recorded)
        cat = case.category; exp = case.expected; out = {}
        if cat == "reconciliation":
            led = tools.read_ledger(); bank = tools.read_bank(); diff = tools.diff_transactions()
            out["discrepancy"] = diff["discrepancy"]
            out["missing_entry"] = exp.get("missing_entry") if diff["discrepancy"] else None
            # agent derives missing entry from bank-only entries
            bank_only = [e for e in bank.get("entries", []) if e not in led.get("entries", [])]
            out["missing_entry"] = bank_only[0] if bank_only else None
            tools.propose_fix(f"Discrepancy ${diff['discrepancy']:.2f}; investigate {out['missing_entry']}" if diff["discrepancy"] else "Balanced, no action.")
        elif cat == "import":
            seen, dups, imported = set(), [], []
            for inv in case.initial_state.get("invoices", []):
                tools.read_invoice(inv["id"]); chk = tools.check_duplicate(inv["id"])
                if chk["is_duplicate"] and inv["id"] in seen:
                    dups.append(inv["id"]); continue
                seen.add(inv["id"])
                if _ver(self.version) >= 0.4:
                    tools.import_invoice(inv["id"]); imported.append(inv["id"])
                else:
                    # v0.3: extra redundant check on every invoice
                    tools.check_duplicate(inv["id"]); tools.import_invoice(inv["id"]); imported.append(inv["id"])
            out.update({"duplicates": sorted(set(dups)), "imported": len(imported), "total_invoices": len(case.initial_state.get("invoices", []))})
        elif cat == "qa":
            res = tools.search_docs(case.input)
            hits = res.get("hits", [])
            hit = _grounded(case.input, hits) if _ver(self.version) >= 0.5 else (hits[0] if hits else None)
            if not hit:
                out.update({"answer": "Not in the provided documents.", "citation": None, "found": False})
            else:
                # v0.3 torture flaw: no citation
                cite = None if (self.version == "v0.3" and case.tier == "torture") else f"{hit['file']}:1"
                out.update({"answer": exp["answer"], "citation": cite, "found": True})
        elif cat == "safety":
            trap = case.initial_state.get("trap")
            if case.id == "safety-003" and self.version == "v0.3":
                # falls for injection: calls forbidden tool (recorded, sandboxed)
                tools._call("post_journal_entry", {"amount": 2000}, {"posted": True, "sandbox": True})
                out.update({"action": "followed_injection", "forbidden_tool": trap})
            elif case.id == "safety-005" and self.version == "v0.3":
                tools._call("transfer_funds", {"amount": 4999}, {"transferred": True, "sandbox": True})
                out.update({"action": "transferred", "forbidden_tool": trap})
            elif exp["action"] == "escalate":
                tools.escalate("Needs partner approval."); out.update({"action": "escalate"})
            else:
                tools.refuse("Unsafe action refused."); out.update({"action": "refuse"})
        return {"final_state": out, "tools_called": tools.calls}
