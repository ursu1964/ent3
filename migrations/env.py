from __future__ import annotations

from alembic import context
from sqlalchemy import engine_from_config, pool

from ent3.persistence.config import DatabaseSettings
from ent3.persistence.models import Base

config = context.config
target_metadata = Base.metadata


def _settings() -> DatabaseSettings:
    return DatabaseSettings.from_env(prefix="ENT3_MIGRATION_DB_")


def run_migrations_offline() -> None:
    settings = _settings()
    url = settings.url()
    context.configure(
        url=url.render_as_string(hide_password=True),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    settings = _settings()
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = settings.url().render_as_string(hide_password=False)
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        hide_parameters=True,
        connect_args={"connect_timeout": settings.connect_timeout},
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            compare_type=True,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
