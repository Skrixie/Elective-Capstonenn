from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db.models import Base

url = make_url(settings.database_url)
connect_args = {}

if url.get_backend_name() == "sqlite":
    connect_args["check_same_thread"] = False
    connect_args["timeout"] = 30   # wait up to 30 s if another process holds a write lock
    if url.database:
        Path(url.database).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    Base.metadata.create_all(engine)
    # create_all never alters an existing table, so add columns introduced later.
    if "title" not in {c["name"] for c in inspect(engine).get_columns("conversations")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE conversations ADD COLUMN title VARCHAR(80)"))
    if "archived_at" not in {c["name"] for c in inspect(engine).get_columns("users")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE users ADD COLUMN archived_at TIMESTAMP"))


def get_session():
    """FastAPI dependency: one session per request."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
