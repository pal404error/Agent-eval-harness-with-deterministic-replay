# Judge rubric v1
Score only what the rubric says. Faithful: answer matches the expected
facts (keyword overlap is the stub proxy; a real judge reads meaning).
Cited: every factual claim has a source file:line. Concise: no invented
detail. The judge NEVER scores money movement, transfers, or deletions.
Calibration: 20 hand-labelled rows in datasets/judge-calibration.jsonl.
Gate only if agreement >= 0.85 and Cohen kappa >= 0.75.
