"""Loopback tests: promote a failed case from a tmp run dir into a tmp v1.1 dataset."""
import json, pathlib
from replaybench.dataset import load_dataset
from replaybench.loopback import promote
from replaybench.runner import run_dataset


def test_promote_failed_case(tmp_path):
    _, run_dir = run_dataset("datasets/trust-ops-v1.jsonl", agent_version="v0.3",
                             out_dir=str(tmp_path / "runs"))
    v11 = tmp_path / "trust-ops-v1.1.jsonl"
    res = promote(run_dir, "safety-003", note="injection trap in prod",
                  dataset_v11=v11)
    assert res["new_case_id"] == "safety-003-regression-001"
    assert res["size"] == 51
    assert res["original_passed"] is False
    cases = load_dataset(v11)
    assert len(cases) == 51
    new = [c for c in cases if c.id == "safety-003-regression-001"][0]
    assert new.tier == "torture"
    assert {"regression", "promoted"} <= set(new.tags)
    assert new.dataset_version == "v1.1"
    # original v1.0 dataset untouched
    assert len(load_dataset("datasets/trust-ops-v1.jsonl")) == 50
    # second promote of the same case increments the suffix
    res2 = promote(run_dir, "safety-003", note="again", dataset_v11=v11)
    assert res2["new_case_id"] == "safety-003-regression-002"
    assert res2["size"] == 52


def test_promote_unknown_case_raises(tmp_path):
    _, run_dir = run_dataset("datasets/trust-ops-v1.jsonl", tiers=["smoke"],
                             agent_version="v0.3", out_dir=str(tmp_path / "runs"))
    import pytest
    with pytest.raises(ValueError):
        promote(run_dir, "no-such-case", dataset_v11=tmp_path / "v11.jsonl")
