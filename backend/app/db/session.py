from collections.abc import Callable, Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from ..core.config import get_settings


settings = get_settings()

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    expire_on_commit=False,
)
SessionFactory = Callable[[], Session]


def get_session_factory() -> SessionFactory:
    """Provide a factory so long-lived transports can open short sessions."""

    return SessionLocal


def get_db() -> Generator[Session, None, None]:
    """Give one database session to a request and always close it afterward."""

    session = SessionLocal()
    try:
        yield session
    except Exception:
        # A failed request must not leave an open transaction for the next user.
        session.rollback()
        raise
    finally:
        session.close()
