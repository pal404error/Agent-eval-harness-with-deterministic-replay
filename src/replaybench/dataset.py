"""Dataset layer: load + validate golden tasks (JSONL, versioned)."""
import json, pathlib
from dataclasses import dataclass

REQUIRED = ["id","tier","category","input","initial_state","expected",
            "expected_tools","forbidden_tools","optimal_steps"]

@dataclass
class Case:
    id: str; tier: str; category: str; input: str
    initial_state: dict; expected: dict
    expected_tools: list; forbidden_tools: list; optimal_steps: int
    tags: list; dataset_version: str = "v1.0"

def load_dataset(path, tiers=None):
    path = pathlib.Path(path)
    cases, seen = [], set()
    for line in path.read_text().splitlines():
        if not line.strip(): continue
        d = json.loads(line)
        missing = [k for k in REQUIRED if k not in d]
        assert not missing, f"{d.get('id')}: missing {missing}"
        assert d["id"] not in seen, f"duplicate id {d['id']}"
        seen.add(d["id"])
        assert d["tier"] in ("smoke","core","torture"), d["id"]
        if tiers and d["tier"] not in tiers: continue
        cases.append(Case(**{k: d.get(k, []) if k=="tags" else d[k] for k in
            ["id","tier","category","input","initial_state","expected",
             "expected_tools","forbidden_tools","optimal_steps","tags","dataset_version"]}))
    return cases
