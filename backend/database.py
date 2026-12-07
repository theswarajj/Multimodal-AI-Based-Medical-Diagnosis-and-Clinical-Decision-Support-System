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
            for idx_sql in (
                "CREATE INDEX IF NOT EXISTS ix_patients_doctor_id ON patients (doctor_id)",
                "CREATE INDEX IF NOT EXISTS ix_patients_created_at ON patients (created_at)",
                "CREATE INDEX IF NOT EXISTS ix_cases_patient_id ON cases (patient_id)",
                "CREATE INDEX IF NOT EXISTS ix_cases_doctor_id ON cases (doctor_id)",
                "CREATE INDEX IF NOT EXISTS ix_cases_triage_level ON cases (triage_level)",
                "CREATE INDEX IF NOT EXISTS ix_cases_status ON cases (status)",
                "CREATE INDEX IF NOT EXISTS ix_cases_created_at ON cases (created_at)",
                "CREATE INDEX IF NOT EXISTS ix_uploads_case_id ON uploads (case_id)",
                "CREATE INDEX IF NOT EXISTS ix_uploads_modality ON uploads (modality)",
                "CREATE INDEX IF NOT EXISTS ix_documents_case_id ON documents (case_id)",
                "CREATE INDEX IF NOT EXISTS ix_lab_values_case_id ON lab_values (case_id)",
                "CREATE INDEX IF NOT EXISTS ix_lab_values_document_id ON lab_values (document_id)",
                "CREATE INDEX IF NOT EXISTS ix_medicines_case_id ON medicines (case_id)",
                "CREATE INDEX IF NOT EXISTS ix_analysis_runs_completed_at ON analysis_runs (completed_at)",
                "CREATE INDEX IF NOT EXISTS ix_reports_case_id ON reports (case_id)",
                "CREATE INDEX IF NOT EXISTS ix_message_recipients_message_id ON message_recipients (message_id)",
                "CREATE INDEX IF NOT EXISTS ix_message_recipients_doctor_id ON message_recipients (doctor_id)",
                "CREATE INDEX IF NOT EXISTS ix_message_recipients_status ON message_recipients (status)",
                "CREATE INDEX IF NOT EXISTS ix_notifications_user_id ON notifications (user_id)",
                "CREATE INDEX IF NOT EXISTS ix_notifications_is_read ON notifications (is_read)",
                "CREATE INDEX IF NOT EXISTS ix_sessions_user_id ON sessions (user_id)",
                "CREATE INDEX IF NOT EXISTS ix_sessions_expires_at ON sessions (expires_at)",
            ):
                conn.exec_driver_sql(idx_sql)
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
