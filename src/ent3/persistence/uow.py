"""A single owner for each persistence transaction."""

from types import TracebackType
from typing import Literal, Self

from sqlalchemy.orm import Session, sessionmaker

from ent3.persistence.context import TenantProjectContext, set_transaction_context


class UnitOfWork:
    """Context-managed transaction; repositories never commit independently."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        context: TenantProjectContext | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._context = context
        self._session: Session | None = None

    @property
    def session(self) -> Session:
        if self._session is None:
            raise RuntimeError("unit of work is not active")
        return self._session

    def __enter__(self) -> Self:
        self._session = self._session_factory()
        self._session.begin()
        if self._context is not None:
            set_transaction_context(self._session, self._context)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> Literal[False]:
        session = self.session
        try:
            if exc_type is None:
                session.commit()
            else:
                session.rollback()
        finally:
            session.close()
            self._session = None
        return False
