from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker
from backend.config import DB_PATH

SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

# connect_args={"check_same_thread": False, "timeout": 30} is required for SQLite in FastAPI
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 30},
    echo=False
)

@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA cache_size=-16000")
    cursor.execute("PRAGMA temp_store=MEMORY")
    cursor.execute("PRAGMA busy_timeout=15000")
    cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def ensure_schema_migrations():
    """Idempotently creates missing tables and adds additive columns to local SQLite databases."""
    try:
        Base.metadata.create_all(bind=engine)
        with engine.begin() as conn:
            cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(documents)").fetchall()]
            if cols and "ocr_meta_json" not in cols:
                conn.exec_driver_sql("ALTER TABLE documents ADD COLUMN ocr_meta_json TEXT")
            med_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(medicines)").fetchall()]
            if med_cols and "active_ingredients" not in med_cols:
                conn.exec_driver_sql("ALTER TABLE medicines ADD COLUMN active_ingredients TEXT")
            if med_cols and "drug_class" not in med_cols:
                conn.exec_driver_sql("ALTER TABLE medicines ADD COLUMN drug_class TEXT")
            try:
                conn.exec_driver_sql("PRAGMA wal_checkpoint(PASSIVE)")
            except Exception:
                pass
    except Exception as e:
        print(f"[Database] Migration check note: {e}")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
