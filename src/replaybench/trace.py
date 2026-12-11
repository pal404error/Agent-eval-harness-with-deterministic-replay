"""Trace store: SQLite runs / case_results / traces. Pure stdlib."""
import hashlib, json, sqlite3, pathlib

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
  run_id TEXT PRIMARY KEY, agent_version TEXT, model TEXT, seed INTEGER,
  dataset_version TEXT, dataset_path TEXT, created_at TEXT, mode TEXT);
CREATE TABLE IF NOT EXISTS case_results(
  run_id TEXT, case_id TEXT, trial INTEGER DEFAULT 0, tier TEXT, category TEXT, passed INTEGER,
  score REAL, steps INTEGER, tokens INTEGER, latency_ms INTEGER,
  final_state TEXT, PRIMARY KEY(run_id, case_id, trial));
CREATE TABLE IF NOT EXISTS traces(
  run_id TEXT, case_id TEXT, step INTEGER, tool TEXT, args TEXT,
  output TEXT, output_hash TEXT, tokens INTEGER, latency_ms INTEGER);
"""

def init_db(path):
    path = pathlib.Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path); con.executescript(SCHEMA); con.commit(); return con

def hash_output(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]
