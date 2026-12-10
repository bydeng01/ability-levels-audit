import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# vendor/ first, so the vendored packages (analysis, protocol, agents, domain)
# shadow this repo's same-named directories.
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))
