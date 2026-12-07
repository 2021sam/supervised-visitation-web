"""Independent administrator database."""

from contextlib import closing
from pathlib import Path

from backend.auth.database import (
    connect as connect_database,
    initialize as initialize_auth,
)
from backend.settings.business import initialize as initialize_settings

ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = ROOT / "data" / "admin.db"


def connect(database_path=None):
    return connect_database(database_path or DATABASE_PATH)


def initialize(database_path=None):
    path = Path(database_path or DATABASE_PATH)
    initialize_auth(path)

    with closing(connect(path)) as db, db:
        initialize_settings(db)

    return path
