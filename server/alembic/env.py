from alembic import context
from sqlalchemy import create_engine

from continuity.config import settings
from continuity.models import Base

target_metadata = Base.metadata


def run_migrations_online() -> None:
    # Migrations always run as the owner role (admin url).
    engine = create_engine(settings().admin_database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
