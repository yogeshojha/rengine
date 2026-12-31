"""Sync database session for Celery workers."""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from shared.config import APP_NAME

CONNECT_TIMEOUT_SECONDS = 10


def connect_args() -> dict:
    """psycopg2 arguments that bound the connect and dead sockets, and row-lock waits when configured."""
    args: dict = {
        "application_name": f"{APP_NAME}-worker",
        "connect_timeout": CONNECT_TIMEOUT_SECONDS,
        "keepalives": 1,
        "keepalives_idle": 30,
        "keepalives_interval": 10,
        "keepalives_count": 3,
    }
    if settings.WORKER_DB_LOCK_TIMEOUT > 0:
        args["options"] = f"-c lock_timeout={settings.WORKER_DB_LOCK_TIMEOUT * 1000}"
    return args


engine = create_engine(
    settings.database_url,
    echo=settings.SQL_ECHO,
    pool_pre_ping=True,
    pool_size=settings.WORKER_DB_POOL_SIZE,
    max_overflow=settings.WORKER_DB_MAX_OVERFLOW,
    pool_timeout=settings.WORKER_DB_POOL_TIMEOUT,
    pool_recycle=settings.DB_POOL_RECYCLE,
    connect_args=connect_args(),
)

SyncSessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    expire_on_commit=False,
)


def get_sync_session() -> Session:
    return SyncSessionLocal()
