"""Connection settings for the local warehouse.

The default is the Docker Compose database. Override with CX_DATABASE_URL
or the CX_DB_* pieces. dbt reads the same CX_DB_* variables.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = ROOT / "dbt"


def database_url() -> str:
    configured = os.environ.get("CX_DATABASE_URL")
    if configured:
        return configured
    user = os.environ.get("CX_DB_USER", "cx")
    password = os.environ.get("CX_DB_PASSWORD", "cx")
    host = os.environ.get("CX_DB_HOST", "localhost")
    port = os.environ.get("CX_DB_PORT", "5435")
    name = os.environ.get("CX_DB_NAME", "cx_insights")
    return f"postgresql+psycopg://{user}:{password}@{host}:{port}/{name}"


def admin_url() -> str:
    """URL of the maintenance database used to create the test database."""
    base = database_url().rsplit("/", 1)[0]
    return f"{base}/cx_insights"
