"""Read the companion Baseline remaining-criteria study."""

from pathlib import Path

from findings import Findings
from findings import validate_artifact as validate_requirements

BASELINE_LEVELS = ("baseline-1", "baseline-2", "baseline-3")
BASELINE_FINDINGS_PATH = Path(__file__).resolve().parents[1] / "analysis/published/baseline-hurdles.json"


def validate_artifact(data):
    validate_requirements(data, BASELINE_LEVELS)


class BaselineFindings(Findings):
    """Use the same cohort and evidence contract for Baseline levels."""

    levels = set(BASELINE_LEVELS)
    default_level = "baseline-3"

    def __init__(self, path=BASELINE_FINDINGS_PATH):
        super().__init__(path)
