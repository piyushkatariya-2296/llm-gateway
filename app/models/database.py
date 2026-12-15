"""Database models using SQLAlchemy."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Index, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from typing import Iterator, Optional


class Base(DeclarativeBase):
    """Base SQLAlchemy declarative class."""

    pass


class RequestLog(Base):
    """Log table for all gateway requests."""

    __tablename__ = "request_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    hashed_api_key = Column(String(64), nullable=False, index=True)  # SHA256 hash
    provider = Column(String(50), nullable=False, index=True)
    model = Column(String(100), nullable=False, index=True)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    latency_ms = Column(Float, nullable=False)
    estimated_cost_usd = Column(Float, nullable=False, default=0.0)
    status = Column(String(20), nullable=False)  # "success" or "error"
    error_message = Column(String(500), nullable=True)
    fallback_used = Column(Boolean, nullable=False, default=False)

    __table_args__ = (
        Index("idx_timestamp_provider", "timestamp", "provider"),
        Index("idx_timestamp_model", "timestamp", "model"),
        Index("idx_status", "status"),
    )

    def __repr__(self) -> str:
        return f"<RequestLog(id={self.id}, provider={self.provider}, model={self.model}, status={self.status})>"


class DatabaseManager:
    """Manages database connections and sessions."""

    def __init__(self, database_url: str):
        """Initialize database manager.

        Args:
            database_url: SQLAlchemy database URL
        """
        self.engine = create_engine(
            database_url,
            echo=False,
            connect_args={"check_same_thread": False} if "sqlite" in database_url else {},
        )
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

    def init_db(self) -> None:
        """Create all tables if they don't exist."""
        Base.metadata.create_all(bind=self.engine)

    def get_session(self) -> Iterator[Session]:
        """Get a database session.

        Yields:
            Session: SQLAlchemy session
        """
        session = self.SessionLocal()
        try:
            yield session
        finally:
            session.close()


# Global database manager instance (initialized in main.py)
db_manager: Optional[DatabaseManager] = None


def get_db_manager() -> DatabaseManager:
    """Get the global database manager instance.

    Returns:
        DatabaseManager: The global database manager

    Raises:
        RuntimeError: If database manager not initialized
    """
    if db_manager is None:
        raise RuntimeError("Database manager not initialized")
    return db_manager


def init_database(database_url: str) -> DatabaseManager:
    """Initialize the global database manager.

    Args:
        database_url: SQLAlchemy database URL

    Returns:
        DatabaseManager: Initialized database manager
    """
    global db_manager
    db_manager = DatabaseManager(database_url)
    db_manager.init_db()
    return db_manager
