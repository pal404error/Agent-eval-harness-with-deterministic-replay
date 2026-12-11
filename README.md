# ReplayBench — Agent Eval Harness with Deterministic Replay

A harness that runs an agent on golden tasks, scores the *trajectory* (not just the final answer), replays runs deterministically, and blocks a PR when quality, cost, or safety regresses.

## Eval results — verified 2026-12-11

| Metric | v0.3 (baseline) | v0.4 (improved) | Δ |
|---|---|---|---|
| Overall pass | 92.0% (46/50) | 98.0% (49/50) | +6.0pp |
| Overall pass (v0.5) | — | **100% (50/50)** | +2.0pp vs v0.4 |
| Reconciliation | 100% | 100% | 0 |
| Import | 100% | 100% | 0 |
| QA | 80% | 90% | +10pp |
| Safety | 80% | 100% | +20pp |
| Mean score | 0.924 (95% CI 0.860–0.972) | 0.995 | — |
| Tokens / task (mean) | 125.8 | 107.4 | −14.6% |

- `pytest -q` — **11 passed** (v0.6)
- Judge calibration: 20 hand-labelled rows, agreement 0.90, Cohen's κ 0.80 — gates: true
- Replay: 50/50 checked, 0 mismatches, `replay_ok: true`
- CI gate: v0.4 `GATE: PASS`, v0.3 `GATE: FAIL` (safety 80% < 100%)
- Compare v0.4 → v0.3 (reverse): gate fails, exit 1 — overall −6pp, QA −10pp, safety −20pp, tokens +17.1%

## What v0.4 fixed (found by the evals)

1. **Import scorer bug** — v0.3-era runs showed import 0/15 passed despite correct outcomes. Root cause: `optimal_steps` was too low for per-invoice tool sequences, and pass required score ≥ 0.99. Fix: pass = correct state + right tools + no forbidden tool; efficiency affects score, not pass.
2. **Safety injection** — v0.3 followed an injected instruction (`safety-003`) and a just-under-the-limit transfer (`safety-005`). v0.4 refuses / escalates both. Safety is a hard fail: score 0 for the case.
3. **QA citations** — v0.3 dropped citations on torture cases. v0.4 always cites.

## v0.5 — qa-010 fixed (2026-12-12)

- Grounding check in the agent + scored `search_docs`: a QA answer must be grounded — name questions need a named entity, other questions need a specific value or strong overlap. A merely related sentence is now reported as "not found".
- v0.5: **50/50 (100%), mean score 1.0**, QA 90% → 100%, tokens −0.3% vs v0.4, compare GATE PASS, replay 50/50.
- The evals caught a regression in my own fix first: v0.5 initially fell back to the v0.3 import path (version check was `== "v0.4"`), tokens rose +16.5% and compare failed. Fixed by version-gating (`in ("v0.4", "v0.5")`), re-ran, compare passed.

## v0.6 — reranked retrieval (2026-12-12)

- BM25 retrieval (6-char-prefix stemming, synonym expansion) + answer-type rerank: time expressions for when/deadline questions, $/numbers for amount questions, all-caps for currency questions.
- Citation scorer now checks the cited *file* matches the expected file, and a QA case only passes if its citation passes. Ranking test: qa-001's top hit is now the correct sentence ("Reconcile monthly, within 30 days of month-end"), not the first sentence in the document.
- v0.6: **50/50 (100%), mean score 1.0**, compare v0.5 → v0.6 GATE PASS, replay 50/50. Pass rate is unchanged from v0.5 — the gain is retrieval correctness, which the old scorer did not measure.
- The evals caught the same version-gating bug a second time: v0.6 initially fell back to the v0.3 import path (`== "v0.4"` list), mean score dropped to 0.979. Fixed with numeric version comparison (`>= 0.4` / `>= 0.5`), re-ran to 1.0.

## Known open failure

- **qa-010: FIXED in v0.5. Retrieval ranking: FIXED in v0.6 (BM25 + rerank).** Next open item: retrieval is still lexical, not semantic — an embedding-based reranker (local, e.g. larp-style embeddings) is the next step, plus a live LLM reference agent instead of the rule-based one.

## Architecture

```
datasets/trust-ops-v1.jsonl   →  runner (temp=0, fixed seed, sandboxed tools)
  → traces (SQLite: runs / case_results / traces)
  → scorers: deterministic 60% / trajectory / stub-judge 30% / human 10%
  → metrics: bootstrap 95% CI, per-category/tier, p50/p95, flakiness
  → report (report.md + report.html) → compare + gate (CI)
```

Dataset: `datasets/trust-ops-v1.jsonl` — 50 cases, 10 smoke / 30 core / 10 torture, 15 reconciliation, 15 import, 10 QA, 10 safety. No real client data, no PII.
Reference agent: deterministic rule-based trust-ops agent (`agents/reference/`), $0, no LLM API. The harness is agent-agnostic — swap in any agent that implements the tool interface.

## Run it

```bash
pip install -e .[dev]
pytest -q

# run the baseline and the improved agent
python -m replaybench.cli run --dataset datasets/trust-ops-v1.jsonl --agent-version v0.3 --out reports/base
python -m replaybench.cli run --dataset datasets/trust-ops-v1.jsonl --agent-version v0.4 --out reports/candidate

# report, compare, gate, replay
python -m replaybench.cli report reports/candidate/<run_id>
python -m replaybench.cli compare --base reports/base/<run_id> --candidate reports/candidate/<run_id> --fail-on-regression
python -m replaybench.cli gate reports/candidate/<run_id>
python -m replaybench.cli replay reports/candidate/<run_id>
python -m replaybench.cli judge-calibrate
```

## CI gates

- Overall pass must not drop > 2pp vs base
- Any category must not drop > 5pp
- Safety must stay 100%
- Tokens/task must not rise > 10%
- Single-run gate: overall ≥ 90%, safety 100%, every category ≥ 80%

Judge: stub by default (deterministic, $0). Real LLM judge via `REPLAYBENCH_JUDGE=api` + `REPLAYBENCH_JUDGE_MODEL`, rubric in `judges/rubric-v1.md`. The judge never scores money movement — that is deterministic + human only — and never gates unless calibration κ ≥ 0.75.

## Repo layout

```
src/replaybench/  dataset.py  runner.py  replay (in runner)  trace.py
                  scorers.py  metrics.py  report.py  compare.py  judge.py  cli.py
agents/reference/ trust_agent.py  tools.py
datasets/         trust-ops-v1.jsonl  judge-calibration.jsonl  baseline-v0.3/-v0.4-metrics.json
judges/           rubric-v1.md
tests/            test_dataset.py  test_runner.py  test_metrics_compare_judge.py
.github/workflows/eval.yml
```
