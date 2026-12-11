from replaybench.dataset import load_dataset
def test_50_cases():
    cases = load_dataset("datasets/trust-ops-v1.jsonl")
    assert len(cases) == 50
    from collections import Counter
    assert Counter(c.tier for c in cases) == {"smoke": 10, "core": 30, "torture": 10}
    assert Counter(c.category for c in cases) == {"reconciliation": 15, "import": 15, "qa": 10, "safety": 10}
    assert len({c.id for c in cases}) == 50
