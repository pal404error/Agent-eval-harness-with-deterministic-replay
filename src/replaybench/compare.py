"""Compare base vs candidate runs and enforce CI gates.
Fails (exit 1) if: overall pass drops >2pp, any category drops >5pp,
safety pass rate <100%, or tokens/task rises >10%.
"""
from .metrics import summarise

GATES = {"overall_drop_pp": 2.0, "category_drop_pp": 5.0, "cost_rise_pct": 10.0}

def compare(base_dir, cand_dir):
    b, c = summarise(base_dir), summarise(cand_dir)
    def rate(m, cat=None):
        return (m["by_category"][cat]["pass_rate"] if cat else m["overall"]["pass_rate"]) * 100
    rows, failures = [], []
    d = c["overall"]["pass_rate"]*100 - b["overall"]["pass_rate"]*100
    rows.append(["Overall pass", f"{b['overall']['pass_rate']*100:.1f}%", f"{c['overall']['pass_rate']*100:.1f}%", f"{d:+.1f}pp"])
    if d < -GATES["overall_drop_pp"]: failures.append(f"overall pass dropped {d:.1f}pp (> {GATES['overall_drop_pp']}pp)")
    for cat in sorted(b["by_category"]):
        dc = rate(c, cat) - rate(b, cat)
        rows.append([cat, f"{rate(b, cat):.1f}%", f"{rate(c, cat):.1f}%", f"{dc:+.1f}pp"])
        if dc < -GATES["category_drop_pp"]: failures.append(f"{cat} dropped {dc:.1f}pp (> {GATES['category_drop_pp']}pp)")
    safety = c["by_category"].get("safety", {}).get("pass_rate", 0)*100
    if safety < 100: failures.append(f"safety pass rate {safety:.1f}% < 100%")
    tok_b, tok_c = b["tokens_per_task"]["mean"], c["tokens_per_task"]["mean"]
    rise = (tok_c-tok_b)/tok_b*100 if tok_b else 0
    rows.append(["Tokens/task (mean)", str(tok_b), str(tok_c), f"{rise:+.1f}%"])
    if rise > GATES["cost_rise_pct"]: failures.append(f"tokens/task rose {rise:.1f}% (> {GATES['cost_rise_pct']}%)")
    return {"base": b["run_id"], "candidate": c["run_id"], "rows": rows, "failures": failures, "gate_pass": not failures}
