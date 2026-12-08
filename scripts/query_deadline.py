"""Shared SQLite query deadline for development and service requests."""

import sqlite3
from time import monotonic

QUERY_TIMEOUT_SECONDS = 10


def set_query_deadline(connection: sqlite3.Connection) -> None:
    """Interrupt work on this connection after the shared request budget."""
    deadline = monotonic() + QUERY_TIMEOUT_SECONDS
    connection.set_progress_handler(lambda: monotonic() > deadline, 10_000)
