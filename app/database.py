from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from .settings import get_settings

settings = get_settings()
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, future=True, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
Base = declarative_base()


def init_db() -> None:
    from . import models  # noqa: F401

    settings.archive_root.mkdir(parents=True, exist_ok=True)
    settings.obsidian_root.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    # Keep the local-first MVP upgradeable after adding translated projections.
    inspector = inspect(engine)
    upgrades = {"events": {"title_zh": "TEXT", "summary_zh": "TEXT"}}
    with engine.begin() as connection:
        for table, columns in upgrades.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, sql_type in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))
