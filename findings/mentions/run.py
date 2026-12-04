"""Analyze references to Metal badge holders across all assessment explanations."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from aggregate_outputs import study_output  # noqa: E402
from analyze_mentions import analyze  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--catalog-dir", type=Path, default=ROOT / "findings/catalog")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "output/research/mentions")
    parser.add_argument("--aggregate-only", action="store_true", help="Write only summary, CSV tables and provenance; discard temporary response evidence")
    args = parser.parse_args(argv)
    with study_output(args, "mentions") as output_dir:
        analyze(args.snapshot, args.catalog_dir, output_dir / "mentions.json.gz", output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
