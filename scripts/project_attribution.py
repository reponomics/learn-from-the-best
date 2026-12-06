"""Preserve upstream project-entry attribution alongside captured responses."""

ATTRIBUTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS project_attributions (
    project_id INTEGER PRIMARY KEY, project_entry_attribution TEXT
);
"""


def insert_attribution(connection, record):
    attribution = record.get("project_entry_attribution")
    if attribution is not None and not isinstance(attribution, str):
        raise ValueError("Project entry attribution must be text or null.")
    connection.execute("INSERT OR REPLACE INTO project_attributions VALUES (?, ?)",
                       (record["id"], attribution))


def attribute_rows(connection, rows, id_key="project_id"):
    """Attach verbatim attribution with one lookup for the bounded result page."""
    if not rows:
        return []
    project_ids = tuple({row[id_key] for row in rows})
    placeholders = ",".join("?" for _ in project_ids)
    attributions = dict(connection.execute(
        f"SELECT project_id, project_entry_attribution FROM project_attributions WHERE project_id IN ({placeholders})",
        project_ids))
    return [{**dict(row), "project_entry_attribution": attributions.get(row[id_key])} for row in rows]
