"""Database schema: new tables are created, changes are migrated (Alembic).

Rules (see manager/README.md, "Database migrations"):
- A NEW table (also from a feature module) needs nothing: create_all adds it.
- A CHANGE to an existing table (column added / renamed / dropped, type, index)
  needs a revision in src/ocmanager/migrations/versions — `ocm db revision "..."`
  autogenerates one against your database; review it before committing.

On every start:
  empty database        -> create everything, stamp head (no migrations to run)
  pre-migration install -> create new tables, stamp the baseline, upgrade to head
  migrated install      -> create new tables, upgrade to head
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from .db import Base

BASELINE = "0001_baseline"
SCRIPTS = Path(__file__).resolve().parent.parent / "migrations"


def _config(connection=None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(SCRIPTS))
    cfg.attributes["connection"] = connection
    return cfg


def head() -> str:
    return ScriptDirectory.from_config(_config()).get_current_head()


def current(engine) -> str | None:
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def upgrade(engine) -> tuple[str | None, str]:
    """Bring the database to the current schema. Returns (revision before, revision after)."""
    with engine.begin() as conn:
        tables = set(inspect(conn).get_table_names()) - {"alembic_version"}
        before = MigrationContext.configure(conn).get_current_revision()
        Base.metadata.create_all(conn)
        cfg = _config(conn)
        if not tables:
            command.stamp(cfg, "head")
        else:
            if before is None:
                command.stamp(cfg, BASELINE)
            command.upgrade(cfg, "head")
        after = MigrationContext.configure(conn).get_current_revision()
    return before, after


def revision(engine, message: str) -> str:
    """Autogenerate a revision from the difference between the models and this database."""
    with engine.begin() as conn:
        script = command.revision(_config(conn), message=message, autogenerate=True)
    return script.path
