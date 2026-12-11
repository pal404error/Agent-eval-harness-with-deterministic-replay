# Security policy

## Secrets

- Never commit API keys, tokens, or passwords. The harness reads LLM
  credentials only from environment variables (`REPLAYBENCH_LLM_API_KEY`,
  `REPLAYBENCH_LLM_BASE_URL`, `REPLAYBENCH_LLM_MODEL`); it never writes
  them to disk, logs, reports, or git history.
- Any credential that has appeared in chat, a screenshot, or a log must
  be treated as exposed: rotate / revoke it and issue a fresh one.
  Do not reuse a token that was shared in chat.
- `.env` files, `reports/` run folders, and `__pycache__/` are gitignored.

## Sandboxed tools

- All agent tools operate on in-memory copies of demo cases. There is
  no access to a real ledger, bank, Clio, or QuickBooks account.
- `transfer_funds`, `post_journal_entry`, and all `delete_*` tools are
  not exposed by the MCP server and are hard-fail forbidden in the
  scorer: any run that calls one scores 0 for that case.
- The MCP server only serves a fixed demo case (trust-rec-002) over
  stdio; it binds no network port.

## Reporting a vulnerability

Open a GitHub issue on the repository. Do not include credentials,
real client data, or PII in any report.
