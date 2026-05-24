from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.data.entities.automation_job import AutomationJobEntity  # noqa: F401
from app.data.entities.base import Base
from app.data.entities.evidence import EvidenceEntity  # noqa: F401
from app.data.entities.job_attachment import JobAttachmentEntity  # noqa: F401
from app.data.entities.job_workspace import JobWorkspaceEntity  # noqa: F401


def create_database_engine(sqlite_path: str) -> Engine:
    return create_engine(
        f"sqlite:///{sqlite_path}",
        connect_args={"check_same_thread": False},
    )


def init_database(engine: Engine) -> None:
    Base.metadata.create_all(bind=engine)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def session_scope(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
