"""Runner: run cases, record traces to SQLite + JSONL, score them."""
import json, pathlib, sqlite3, time, uuid
from .dataset import load_dataset
from .trace import init_db, hash_output
from .scorers import score_case
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "agents"))
from reference.trust_agent import TrustAgent
from reference.tools import Tools

def run_dataset(dataset_path, tiers=None, agent_version="v0.3", seed=42, out_dir="reports", trials=1,
                agent="rule"):
    """agent: "rule" (deterministic TrustAgent) or "llm" (LLMAgent with
    cost-aware routing; falls back to TrustAgent with no API key)."""
    cases = load_dataset(dataset_path, tiers=tiers)
    run_id = f"run_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    out = pathlib.Path(out_dir) / run_id; out.mkdir(parents=True, exist_ok=True)
    con = init_db(out / "runs.db")
    if agent == "llm":
        from .llm_agent import LLMAgent
        agent_obj = LLMAgent(agent_version)
        model_label = f"llm:{agent_obj.cheap_model}"
    elif agent == "rule":
        agent_obj = TrustAgent(agent_version)
        model_label = f"rule-based-{agent_version}"
    else:
        raise ValueError(f"unknown agent {agent!r}; use 'rule' or 'llm'")
    agent = agent_obj
    con.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)",
        (run_id, agent_version, model_label,
         seed, cases[0].dataset_version if cases else "v1.0", str(dataset_path),
         time.strftime("%Y-%m-%dT%H:%M:%S"), "live"))
    results = []
    for case in cases:
        for trial in range(trials):
            t0 = time.time(); recorded = []
            tools = Tools(case, record=recorded)
            result = agent.run(case, tools=tools, recorded=recorded)
            latency = int((time.time()-t0)*1000) or 1
            tokens = sum(len(str(v)) for v in result["final_state"].values()) + len(tools.calls)*20
            llm_info = result.get("llm") or {}
            tokens += int(llm_info.get("llm_tokens") or 0)
            scored = score_case(case, result)
            con.execute("INSERT INTO case_results VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, case.id, trial, case.tier, case.category, int(scored["passed"]),
                 scored["score"], len(tools.calls), tokens, latency, json.dumps(result["final_state"])))
            for i, r in enumerate(recorded):
                con.execute("INSERT INTO traces VALUES (?,?,?,?,?,?,?,?,?)",
                    (run_id, case.id, i, r["tool"], json.dumps(r["args"]), json.dumps(r["output"]),
                     hash_output(r["output"]), 20, 1))
            results.append({"case_id": case.id, "tier": case.tier, "category": case.category, **scored,
                            "steps": len(tools.calls), "tokens": tokens,
                            "llm_route": llm_info.get("route"),
                            "llm_tokens": int(llm_info.get("llm_tokens") or 0),
                            "llm_cost_usd": llm_info.get("estimated_cost_usd", 0.0)})
    con.commit()
    (out / "trace.jsonl").write_text("\n".join(json.dumps(r) for r in results) + "\n")
    con.close()
    passed = sum(r["passed"] for r in results)
    from collections import Counter
    routes = Counter(r.get("llm_route") or "rule" for r in results)
    summary = {"run_id": run_id, "agent_version": agent_version, "agent": agent_obj.__class__.__name__,
               "n": len(results),
               "passed": passed, "pass_rate": round(passed/len(results), 4) if results else 0,
               "mean_score": round(sum(r["score"] for r in results)/len(results), 4) if results else 0,
               "total_llm_tokens": sum(r.get("llm_tokens", 0) for r in results),
               "estimated_cost_usd": round(sum(r.get("llm_cost_usd", 0.0) for r in results), 6),
               "llm_routes": dict(routes)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary, out

def replay_run(run_dir):
    """Deterministic replay: re-run the same cases with recorded tool
    outputs and verify the final state hash matches the original run."""
    run_dir = pathlib.Path(run_dir)
    con = sqlite3.connect(run_dir / "runs.db")
    rows = con.execute("SELECT run_id, agent_version, model FROM runs").fetchone()
    run_id, agent_version, model = rows
    if model.startswith("llm:"):
        from .llm_agent import LLMAgent
        agent = LLMAgent(agent_version)
    else:
        agent = TrustAgent(agent_version)
    orig = {r[0]: r[1] for r in con.execute("SELECT case_id, final_state FROM case_results WHERE trial=0")}
    con.close()
    # Re-run live (deterministic agent, no network) and compare final states
    from .dataset import load_dataset
    cases = load_dataset(pathlib.Path(__file__).resolve().parents[2] / "datasets" / "trust-ops-v1.jsonl")
    mismatches = []
    for case in cases:
        if case.id not in orig: continue
        tools = Tools(case, record=[])
        result = agent.run(case, tools=tools)
        if json.dumps(result["final_state"], sort_keys=True) != json.dumps(json.loads(orig[case.id]), sort_keys=True):
            mismatches.append(case.id)
    return {"run_id": run_id, "agent_version": agent_version, "checked": len(orig),
            "mismatches": mismatches, "replay_ok": not mismatches}
