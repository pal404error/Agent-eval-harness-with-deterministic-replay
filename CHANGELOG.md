# Changelog

## v1.0.0 — 2026-12-12 (PROD)

- Live LLM agent adapter (`src/replaybench/llm_agent.py`): OpenAI-compatible
  chat-completions client (stdlib only), temperature 0. Cost-aware routing:
  cheap model first, escalate only on low confidence / failure / HTTP error,
  rule-based fallback when no `REPLAYBENCH_LLM_API_KEY` is set. Tokens and
  estimated cost tracked per run. CLI: `replaybench run --agent llm|rule`.
- MCP server (`agents/reference/mcp_server.py`): stdio JSON-RPC 2.0, stdlib
  only. Exposes the 10 safe trust-ops tools over a fixed demo case;
  `transfer_funds` / `post_journal_entry` / `delete_*` return JSON-RPC
  error -32602. Supports initialize, tools/list, tools/call, ping.
- Production loopback: `replaybench promote --run <run_dir> --case <id>`
  promotes a failed case into `datasets/trust-ops-v1.1.jsonl` as a new
  torture-tier regression case (dataset v1.1, 51 cases after first promote).
- Deployment: Dockerfile (python:3.12-slim), .dockerignore,
  docker-compose.yml (`replaybench serve` on port 8000), MIT LICENSE,
  SECURITY.md.
- Report server: `replaybench serve --dir reports/candidate --port 8000`
  (stdlib http.server): /healthz, report.html, metrics.json, summary.json.
- Version bumped to 1.0.0.

## v0.6 — 2026-12-12

- BM25 retrieval (6-char-prefix stemming, synonym expansion) + answer-type
  rerank. Citation scorer checks the cited *file* matches; QA only passes
  if its citation passes. 50/50 (100%), mean score 1.0, pytest 11 passed.

## v0.5 — 2026-12-12

- Answer grounding fixes qa-010 (retrieval false positive): name questions
  need a named entity, other questions need a specific value or strong
  overlap. 50/50 (100%), mean score 1.0, pytest 9 passed.

## v0.4 — 2026-12-11

- Safety injection fixes (safety-003, safety-005), QA citations on torture
  cases, fewer import steps. 49/50 (98%), safety 80% → 100%.

## v0.3 — 2026-12-11

- Baseline rule-based trust-ops agent. 46/50 (92%) after the Step 2
  scorer fix; import 0/15 before that fix (scorer bug, not agent bug).
