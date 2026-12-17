from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

url = settings.database_url
for prefix in ("postgres://", "postgresql://"):         # hosting wale link seedha paste kar sako
    if url.startswith(prefix):
        url = "postgresql+psycopg2://" + url[len(prefix):]
        break

if url.startswith("sqlite"):
    engine = create_engine(url, connect_args={"check_same_thread": False})
else:
    # pool_pre_ping: Neon jaise free database idle hone par connection band kar dete hain, to dobara jod lo
    engine = create_engine(url, pool_pre_ping=True, pool_recycle=280)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()