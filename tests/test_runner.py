import json, pathlib
from replaybench.runner import run_dataset, replay_run
def test_run_and_replay(tmp_path):
    summary, out = run_dataset("datasets/trust-ops-v1.jsonl", tiers=["smoke"], agent_version="v0.3", out_dir=str(tmp_path))
    assert summary["n"] == 10 and (out / "runs.db").exists()
    rep = replay_run(out)
    assert rep["replay_ok"], rep["mismatches"]
