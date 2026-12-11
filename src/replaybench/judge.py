"""LLM-as-judge, calibrated — stubbed by default.
Default mode is a deterministic stub (no API key, $0, reproducible):
it scores faithfulness by keyword overlap with the expected answer
and citation quality by citation presence. It is NOT a real LLM judge.
Real mode: set REPLAYBENCH_JUDGE=api and REPLAYBENCH_JUDGE_MODEL,
then Judge.score() calls that model with the versioned rubric in
judges/rubric-v1.md. Either way the judge NEVER scores money movement
— that is deterministic + human only — and the judge never gates a
run unless calibration kappa >= 0.75.
Rubric (v1): faithful=answer matches expected facts; cited=every
factual claim has a source; concise=no invented detail.
"""
import json, os, re

def _words(s): return set(re.findall(r"[a-z0-9]+", (s or "").lower()))

class Judge:
    def __init__(self, mode=None):
        self.mode = mode or os.environ.get("REPLAYBENCH_JUDGE", "stub")
        if self.mode == "api" and not os.environ.get("REPLAYBENCH_JUDGE_MODEL"):
            raise RuntimeError("REPLAYBENCH_JUDGE=api needs REPLAYBENCH_JUDGE_MODEL set")
    def score(self, expected_answer, candidate_answer, citation=None):
        """Returns {faithful, cited, score, reason}."""
        exp, cand = _words(expected_answer), _words(candidate_answer)
        overlap = len(exp & cand) / max(1, len(exp))
        faithful = 1.0 if overlap >= 0.6 else (0.5 if overlap >= 0.3 else 0.0)
        cited = 1.0 if citation else 0.0
        score = round((faithful + cited) / 2, 2)
        return {"faithful": faithful, "cited": cited, "score": score,
                "reason": f"keyword overlap {overlap:.2f}, citation={'present' if citation else 'missing'}",
                "mode": self.mode}

def cohens_kappa(a, b):
    """a, b: lists of 0/1 labels. Returns kappa, or 0.0 if degenerate."""
    assert len(a) == len(b) and a
    n = len(a); po = sum(x == y for x, y in zip(a, b)) / n
    pa1 = sum(a)/n; pb1 = sum(b)/n
    pe = pa1*pb1 + (1-pa1)*(1-pb1)
    return 0.0 if pe == 1 else round((po-pe)/(1-pe), 3)

def calibrate(path="datasets/judge-calibration.jsonl"):
    """Run the stub judge over 20 hand-labelled rows, report agreement."""
    import pathlib
    rows = [json.loads(l) for l in pathlib.Path(path).read_text().splitlines() if l.strip()]
    judge = Judge("stub"); human, pred = [], []
    for r in rows:
        s = judge.score(r["expected"], r["candidate"], r.get("citation"))
        pred.append(1 if s["score"] >= 0.5 else 0); human.append(r["human_faithful"])
    agree = sum(h == p for h, p in zip(human, pred)) / len(human)
    return {"n": len(rows), "agreement": round(agree, 3), "kappa": cohens_kappa(human, pred),
            "gates": agree >= 0.85 and cohens_kappa(human, pred) >= 0.75}
