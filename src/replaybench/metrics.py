"""Metrics over a run directory (SQLite). Bootstrap 95% CI, percentiles,
per-category / per-tier breakdowns, flakiness across trials."""
import json, math, pathlib, random, sqlite3, statistics

def _pct(xs, q):
    if not xs: return 0.0
    xs = sorted(xs); i = (len(xs)-1)*q
    lo, hi = int(math.floor(i)), int(math.ceil(i))
    return round(xs[lo] + (xs[hi]-xs[lo])*(i-lo), 2)

def bootstrap_ci(scores, n_boot=1000, seed=42):
    if not scores: return (0.0, 0.0)
    if len(scores) < 2: return (round(scores[0], 4), round(scores[0], 4))
    rng = random.Random(seed); means = []
    for _ in range(n_boot):
        means.append(sum(rng.choice(scores) for _ in scores)/len(scores))
    means.sort()
    return (round(means[int(0.025*n_boot)], 4), round(means[int(0.975*n_boot)], 4))

def load_run(run_dir):
    run_dir = pathlib.Path(run_dir)
    con = sqlite3.connect(run_dir/"runs.db"); con.row_factory = sqlite3.Row
    run = dict(con.execute("SELECT * FROM runs").fetchone())
    rows = [dict(r) for r in con.execute("SELECT * FROM case_results ORDER BY case_id, trial")]
    con.close()
    return run, rows

def summarise(run_dir):
    run, rows = load_run(run_dir)
    scores = [r["score"] for r in rows]
    def agg(rs):
        if not rs: return {"n": 0, "passed": 0, "pass_rate": 0.0, "mean_score": 0.0, "ci95": (0.0, 0.0)}
        s = [r["score"] for r in rs]
        return {"n": len(rs), "passed": sum(r["passed"] for r in rs),
                "pass_rate": round(sum(r["passed"] for r in rs)/len(rs), 4),
                "mean_score": round(sum(s)/len(s), 4), "ci95": bootstrap_ci(s)}
    out = {"run_id": run["run_id"], "agent_version": run["agent_version"],
           "model": run["model"], "dataset_version": run["dataset_version"],
           "overall": agg(rows),
           "by_category": {k: agg([r for r in rows if r["category"]==k]) for k in sorted({r["category"] for r in rows})},
           "by_tier": {k: agg([r for r in rows if r["tier"]==k]) for k in sorted({r["tier"] for r in rows})},
           "tokens_per_task": {"mean": round(statistics.mean([r["tokens"] for r in rows]), 1) if rows else 0,
                               "p50": _pct([r["tokens"] for r in rows], .5), "p95": _pct([r["tokens"] for r in rows], .95)},
           "latency_ms": {"mean": round(statistics.mean([r["latency_ms"] for r in rows]), 1) if rows else 0,
                          "p50": _pct([r["latency_ms"] for r in rows], .5), "p95": _pct([r["latency_ms"] for r in rows], .95)},
           "failed_cases": [{"case_id": r["case_id"], "category": r["category"], "tier": r["tier"], "score": r["score"]} for r in rows if not r["passed"]],
           }
    # flakiness: same case, different trial outcomes
    from collections import defaultdict
    by_case = defaultdict(list)
    for r in rows: by_case[r["case_id"]].append(r["passed"])
    out["flaky_cases"] = [k for k, v in by_case.items() if len(v) > 1 and len(set(v)) > 1]
    return out
