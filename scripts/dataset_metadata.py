"""Read public provenance from an immutable, automatically refreshed dataset."""

import json
from contextlib import closing
from pathlib import Path

from search_core import connect_database

PUBLIC_FIELDS = (
    "snapshot_sha256", "builder_fingerprint", "acquired_at", "checked_at", "source", "projects",
    "acquisition_started_at", "acquisition_completed_at",
)


def read_dataset_metadata(database: str | Path) -> dict[str, object]:
    """Return the stored dataset identity; older local indexes have no metadata."""
    with closing(connect_database(Path(database))) as connection:
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='dataset_metadata'"
        ).fetchone()
        if exists is None:
            return {}
        row = connection.execute(
            "SELECT value FROM dataset_metadata WHERE key = 'dataset'"
        ).fetchone()
    if row is None:
        return {}
    metadata = json.loads(row[0])
    if not isinstance(metadata, dict):
        raise ValueError("Dataset metadata must be an object.")
    return {key: metadata[key] for key in PUBLIC_FIELDS if key in metadata}
