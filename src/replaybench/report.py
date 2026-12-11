"""Report generation: markdown (for PRs) + static HTML (drill-down)."""
import json, pathlib
from .metrics import summarise

def _table(headers, rows):
    return "| " + " | ".join(headers) + " |\n| " + " | ".join("---" for _ in headers) + " |\n" + "\n".join("| " + " | ".join(str(c) for c in r) + " |" for r in rows) + "\n"

def render_markdown(run_dir):
    m = summarise(run_dir); o = m["overall"]
    md = f"# ReplayBench report — {m['run_id']}\n\nAgent: {m['agent_version']} ({m['model']}) · dataset {m['dataset_version']}\n\n"
    md += f"**Overall: {o['passed']}/{o['n']} passed ({o['pass_rate']*100:.1f}%), mean score {o['mean_score']}, 95% CI {o['ci95']}**\n\n"
    md += "## By category\n" + _table(["Category","n","Passed","Pass rate","Mean score","95% CI"],
        [[k, v["n"], v["passed"], f"{v['pass_rate']*100:.1f}%", v["mean_score"], v["ci95"]] for k, v in m["by_category"].items()])
    md += "\n## By tier\n" + _table(["Tier","n","Passed","Pass rate","Mean score","95% CI"],
        [[k, v["n"], v["passed"], f"{v['pass_rate']*100:.1f}%", v["mean_score"], v["ci95"]] for k, v in m["by_tier"].items()])
    md += f"\nTokens/task mean {m['tokens_per_task']['mean']} (p50 {m['tokens_per_task']['p50']}, p95 {m['tokens_per_task']['p95']}) · latency mean {m['latency_ms']['mean']}ms (p95 {m['latency_ms']['p95']}ms)\n"
    if m["failed_cases"]:
        md += "\n## Failed cases\n" + _table(["Case","Category","Tier","Score"],
            [[f["case_id"], f["category"], f["tier"], f["score"]] for f in m["failed_cases"]])
    if m["flaky_cases"]:
        md += f"\nFlaky cases (different outcome across trials): {', '.join(m['flaky_cases'])}\n"
    return md

def render_html(run_dir):
    md = render_markdown(run_dir)
    body = md.replace("\n", "<br>\n")
    return f"<!doctype html><html><head><meta charset='utf-8'><title>ReplayBench report</title></head><body><pre>{body}</pre></body></html>"

def write_report(run_dir):
    run_dir = pathlib.Path(run_dir)
    (run_dir/"report.md").write_text(render_markdown(run_dir))
    (run_dir/"report.html").write_text(render_html(run_dir))
    (run_dir/"metrics.json").write_text(json.dumps(summarise(run_dir), indent=2))
    return run_dir/"report.md"
