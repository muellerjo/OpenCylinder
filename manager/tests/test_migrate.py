"""Schema migrations: fresh database, installation from before migrations, a real ALTER."""

import shutil

from sqlalchemy import inspect, text

from ocmanager.core import migrate
from ocmanager.core.db import Base, Database
from ocmanager.core.modules import load_modules

load_modules("*")


def test_fresh_database_is_stamped_at_head(tmp_path):
    db = Database(f"sqlite:///{tmp_path / 'a.db'}")
    before, after = db.create_all()
    assert before is None and after == migrate.head()
    assert "tenant" in inspect(db.engine).get_table_names()
    assert db.create_all() == (after, after)                       # every later start: nothing to do


def test_installation_from_before_migrations_is_stamped_and_kept(tmp_path):
    db = Database(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(db.engine)                            # how 0.1 created its database
    with db.engine.begin() as c:
        c.execute(text("INSERT INTO tenant (slug, name, active, created_at, updated_at) VALUES ('x', 'X', 1, '2026-01-01', '2026-01-01')"))
    assert migrate.current(db.engine) is None
    before, after = db.create_all()
    assert before is None and after == migrate.head()
    with db.engine.connect() as c:
        assert c.execute(text("SELECT name FROM tenant")).scalar() == "X"


def test_a_revision_alters_an_existing_table(tmp_path, monkeypatch):
    scripts = tmp_path / "migrations"
    shutil.copytree(migrate.SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__"))
    (scripts / "versions" / "0002_test.py").write_text('''
from alembic import op
import sqlalchemy as sa
revision = "0002_test"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None
def upgrade():
    with op.batch_alter_table("tenant") as b:
        b.add_column(sa.Column("test_note", sa.String(40), server_default="hello"))
def downgrade():
    with op.batch_alter_table("tenant") as b:
        b.drop_column("test_note")
''')
    db = Database(f"sqlite:///{tmp_path / 'm.db'}")
    Base.metadata.create_all(db.engine)
    with db.engine.begin() as c:
        c.execute(text("INSERT INTO tenant (slug, name, active, created_at, updated_at) VALUES ('x', 'X', 1, '2026-01-01', '2026-01-01')"))
    monkeypatch.setattr(migrate, "SCRIPTS", scripts)
    assert migrate.head() == "0002_test"
    assert db.create_all() == (None, "0002_test")
    with db.engine.connect() as c:
        assert c.execute(text("SELECT name, test_note FROM tenant")).one() == ("X", "hello")
