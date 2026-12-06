"""Database configuration with secret-file-only credential loading."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker


@dataclass(frozen=True, slots=True)
class DatabaseSettings:
    host: str
    port: int
    database: str
    username: str
    password_file: Path
    pool_size: int = 5
    max_overflow: int = 5
    connect_timeout: int = 5
    statement_timeout_ms: int = 30_000
    lock_timeout_ms: int = 5_000
    idle_transaction_timeout_ms: int = 60_000

    @classmethod
    def from_env(cls, prefix: str = "ENT3_DB_") -> DatabaseSettings:
        """Load non-secret connection settings and a path to a restricted password file."""
        return cls(
            host=os.environ.get(f"{prefix}HOST", "127.0.0.1"),
            port=int(os.environ.get(f"{prefix}PORT", "55432")),
            database=os.environ.get(f"{prefix}NAME", "ent3_dev"),
            username=os.environ.get(f"{prefix}USER", "ent3_app"),
            password_file=Path(
                os.environ.get(
                    f"{prefix}PASSWORD_FILE",
                    "/home/user/.config/ent3/secrets/postgres_app_password",
                )
            ),
        )

    def url(self) -> URL:
        """Return a SQLAlchemy URL; repr/url rendering hides the loaded password."""
        password = self.password_file.read_text(encoding="utf-8").rstrip("\r\n")
        if not password:
            raise ValueError("database password file is empty")
        return URL.create(
            "postgresql+psycopg",
            username=self.username,
            password=password,
            host=self.host,
            port=self.port,
            database=self.database,
        )

    def make_engine(
        self, *, pool_size: int | None = None, max_overflow: int | None = None
    ) -> Engine:
        """Create a bounded, pre-pinging SQLAlchemy engine with safe logging defaults."""
        options = (
            f"-c statement_timeout={self.statement_timeout_ms} "
            f"-c lock_timeout={self.lock_timeout_ms} "
            f"-c idle_in_transaction_session_timeout={self.idle_transaction_timeout_ms}"
        )
        return create_engine(
            self.url(),
            pool_size=pool_size if pool_size is not None else self.pool_size,
            max_overflow=max_overflow if max_overflow is not None else self.max_overflow,
            pool_pre_ping=True,
            pool_reset_on_return="rollback",
            hide_parameters=True,
            connect_args={"connect_timeout": self.connect_timeout, "options": options},
        )


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create sessions with explicit commit ownership in a UnitOfWork."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
