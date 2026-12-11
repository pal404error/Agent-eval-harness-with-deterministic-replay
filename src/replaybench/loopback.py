"""Production loopback: promote a failed run case into a regression case.

`replaybench promote --run <run_dir> --case <case_id> --note "..."`
reads the case's trace from the run's SQLite DB, copies the original
case from the v1.0 dataset, and appends it to the v1.1 dataset as a
new torture-tier regression case. The v1.0 dataset is never modified
and no existing case or expected answer is changed.

The v1.1 file is a full dataset: on first use it is seeded with the
50 v1.0 cases (dataset_version bumped to "v1.1"), then the promoted
case is appended, so the new size is 51, 52, ...
"""
import json, pathlib, sqlite3

V10 = "datasets/trust-ops-v1.jsonl"
V11 = "datasets/trust-ops-v1.1.jsonl"


def _load_jsonl(path):
    return [json.loads(l) for l in pathlib.Path(path).read_text().splitlines() if l.strip()]


def promote(run_dir, case_id, note="", dataset_v11=None, dataset_v10=None):
    run_dir = pathlib.Path(run_dir)
    con = sqlite3.connect(run_dir / "runs.db")
    con.row_factory = sqlite3.Row
    run = dict(con.execute("SELECT * FROM runs").fetchone())
    row = con.execute(
        "SELECT * FROM case_results WHERE case_id = ? AND trial = 0", (case_id,)).fetchone()
    if row is None:
        raise ValueError(f"case {case_id!r} not found in run {run_dir}")
    row = dict(row)
    traces = [dict(r) for r in con.execute(
        "SELECT step, tool, args, output FROM traces WHERE case_id = ? ORDER BY step",
        (case_id,))]
    con.close()

    v10_path = pathlib.Path(dataset_v10 or V10)
    v11_path = pathlib.Path(dataset_v11 or V11)
    originals = {c["id"]: c for c in _load_jsonl(v10_path)}
    if case_id not in originals:
        raise ValueError(f"case {case_id!r} not in {v10_path}")
    original = dict(originals[case_id])

    if not v11_path.exists():
        seeded = []
        for c in _load_jsonl(v10_path):
            c = dict(c); c["dataset_version"] = "v1.1"
            seeded.append(c)
        v11_path.write_text("\n".join(json.dumps(c) for c in seeded) + "\n")

    existing = _load_jsonl(v11_path)
    n = 1
    while f"{case_id}-regression-{n:03d}" in {c["id"] for c in existing}:
        n += 1
    new_id = f"{case_id}-regression-{n:03d}"
    new_case = dict(original)
    new_case.update({
        "id": new_id,
        "tier": "torture",
        "tags": sorted(set(original.get("tags", [])) | {"regression", "promoted"}),
        "dataset_version": "v1.1",
        "promoted_from": {
            "run_id": run["run_id"], "case_id": case_id,
            "agent_version": run["agent_version"], "score": row["score"],
            "passed": bool(row["passed"]), "note": note,
            "failed_tools": [t["tool"] for t in traces],
        },
    })
    with open(v11_path, "a") as f:
        f.write(json.dumps(new_case) + "\n")
    return {"new_case_id": new_id, "original_case_id": case_id,
            "dataset_path": str(v11_path), "dataset_version": "v1.1",
            "size": len(existing) + 1, "run_id": run["run_id"],
            "original_score": row["score"], "original_passed": bool(row["passed"]),
            "note": note}
