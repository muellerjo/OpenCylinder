"""Alembic environment — always run programmatically (ocmanager.core.migrate), never via alembic.ini."""

from alembic import context

from ocmanager.core.db import Base



def include_object(obj, name, type_, reflected, compare_to):
    """Autogenerate never drops a table it doesn't know: old installations keep tables of
    earlier versions or of feature modules that are switched off (data, not garbage)."""
    return not (type_ == "table" and reflected and compare_to is None)


config = context.config
connection = config.attributes["connection"]
context.configure(connection=connection, target_metadata=Base.metadata,
                  render_as_batch=True,            # SQLite can't ALTER most things: copy-and-move
                  compare_type=True, include_object=include_object)
with context.begin_transaction():
    context.run_migrations()
