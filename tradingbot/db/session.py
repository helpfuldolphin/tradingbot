from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Generator, Optional

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


def _load_dotenv(env_path: Optional[Path] = None) -> None:
    """
    Lightweight .env loader that only sets missing environment variables.
    Avoids requiring python-dotenv while still supporting local configuration.
    """
    if env_path is None:
        env_path = Path(__file__).resolve().parents[1] / ".env"

    if not env_path.exists():
        return

    for raw_line in env_path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def get_database_url() -> str:
    """
    Resolve the SQLAlchemy database URL from environment variables,
    defaulting to a local SQLite database for development and testing.
    """
    return os.environ.get("DATABASE_URL", "sqlite:///tradingbot.db")


def get_engine(database_url: Optional[str] = None, **kwargs) -> Engine:
    """
    Create (or reuse) a SQLAlchemy Engine. Uses sensible defaults for both
    PostgreSQL and SQLite targets.
    """
    if database_url is None:
        database_url = get_database_url()
    engine_kwargs = {
        "future": True,
        "pool_pre_ping": True,
    }
    engine_kwargs.update(kwargs)

    if database_url.startswith("sqlite"):
        # SQLite needs special arguments for multithreaded testing setups.
        engine_kwargs.setdefault("connect_args", {"check_same_thread": False})

    return create_engine(database_url, **engine_kwargs)


ENGINE: Engine = get_engine()
SessionLocal = sessionmaker(
    bind=ENGINE,
    autocommit=False,
    autoflush=False,
    future=True,
    expire_on_commit=False,
)


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """
    Context manager to provide a database session with automatic cleanup,
    suitable for application use and integration tests.
    """
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_alembic_config(overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """
    Construct a minimal Alembic configuration mapping.
    Intended to be used by the Alembic env.py or migration runners.
    """
    base_config: Dict[str, str] = {
        "sqlalchemy.url": get_database_url(),
        "script_location": str(Path(__file__).resolve().parents[1] / "migrations"),
        "version_locations": str(
            Path(__file__).resolve().parents[1] / "migrations" / "versions"
        ),
    }
    if overrides:
        base_config.update(overrides)
    return base_config


__all__ = [
    "ENGINE",
    "SessionLocal",
    "get_engine",
    "get_session",
    "get_alembic_config",
    "get_database_url",
]

