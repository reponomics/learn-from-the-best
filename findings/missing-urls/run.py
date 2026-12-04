"""Generate only aggregate missing-URL results for public reporting."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from analyze_missing_urls import main as analyze  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(analyze([*sys.argv[1:], "--aggregate-only"]))
