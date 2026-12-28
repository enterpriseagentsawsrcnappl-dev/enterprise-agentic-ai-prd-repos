"""Import every module of one repo's agentic/ package. Run it in the repo's own environment.
Usage: python tools/import_all.py <repo-dir>"""
import importlib, sys
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
bad = []
for f in sorted((repo / "agentic").rglob("*.py")):
    mod = ".".join(f.relative_to(repo).with_suffix("").parts)
    if mod.endswith(".__init__"):
        mod = mod[: -len(".__init__")]
    try:
        importlib.import_module(mod)
    except Exception as e:
        bad.append(f"{repo.name}: {mod}: {type(e).__name__}: {e}")
print("\n".join(bad) or f"{repo.name}: all modules import")
sys.exit(1 if bad else 0)
