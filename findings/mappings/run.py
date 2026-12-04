"""Compare mapped Baseline and Metal criterion answers in a retained export."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from aggregate_outputs import study_output  # noqa: E402
from analyze_mappings import main as analyze  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--catalog-dir", type=Path, default=ROOT / "findings/catalog")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "output/research/mappings")
    parser.add_argument("--aggregate-only", action="store_true", help="Write only summary, CSV tables and provenance; discard temporary response evidence")
    args = parser.parse_args(argv)
    with study_output(args, "mappings") as output_dir:
        analyze(["--snapshot", str(args.snapshot), "--catalog-dir", str(args.catalog_dir),
                        "--output", str(output_dir / "mappings.json.gz"), "--report-dir", str(output_dir)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
