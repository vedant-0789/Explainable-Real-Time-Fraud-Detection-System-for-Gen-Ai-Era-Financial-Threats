from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

_s = settings()
_is_sqlite = _s.database_url.startswith("sqlite")
# timeout: how long SQLite waits for a write lock before raising rather than
# failing instantly. Without it, concurrent authorisations returned 500
# "database is locked" -- measured at concurrency 16 by scripts/14_load_test.py.
_connect_args = {"check_same_thread": False, "timeout": 30.0} if _is_sqlite else {}
engine = create_engine(_s.database_url, connect_args=_connect_args, pool_pre_ping=True,
                       future=True)


if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record) -> None:  # pragma: no cover - driver level
        """WAL plus a busy timeout, set per connection.

        SQLite's default rollback journal takes an exclusive lock for every
        write, so one authorisation in flight blocks every reader. The analyst
        console polls every 6 seconds while payments are being scored, which is
        exactly that pattern. WAL lets readers continue during a write.

        This does not make SQLite concurrent for WRITES -- there is still one
        writer at a time, and the load test shows throughput staying flat as
        concurrency rises. It stops the demo returning 500s under load. The
        real fix for write throughput is Postgres, which is out of scope here
        and recorded as a limitation rather than implied away.
        """
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=30000")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from . import models  # noqa: F401  (register mappers)
    Base.metadata.create_all(bind=engine)
