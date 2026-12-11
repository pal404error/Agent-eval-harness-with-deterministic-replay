"""Make `pytest -q` work from a bare checkout (no pip install needed):
put src/ and agents/ on sys.path so `replaybench` and `reference` import."""
import pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT / "agents"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
