from collections.abc import AsyncGenerator

from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm.session import Session

from app.adapters.adres.factory import get_adres_adapter
from app.adapters.rethus.factory import get_rethus_adapter
from app.core.config import Settings, get_settings
from app.data.database import build_session_factory, create_database_engine, init_database
from app.services.adres_service import AdresService
from app.services.callback_service import CallbackService
from app.services.evidence_service import EvidenceService
from app.services.eps_config_service import EpsConfigService
from app.services.job_service import JobService
from app.services.rethus_service import RethusService
from app.workers.deps import build_job_runner_dependencies

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def init_app_state(settings: Settings | None = None) -> None:
    global _engine, _session_factory

    resolved_settings = settings or get_settings()
    _engine = create_database_engine(resolved_settings.local_sqlite_path)
    init_database(_engine)
    _session_factory = build_session_factory(_engine)


def get_session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        init_app_state()
    assert _session_factory is not None
    return _session_factory


def get_callback_service() -> CallbackService:
    return CallbackService(get_settings())


def get_job_service() -> JobService:
    return JobService(get_session_factory(), get_settings())


def get_evidence_service() -> EvidenceService:
    return EvidenceService(get_settings())


def get_adres_service() -> AdresService:
    settings = get_settings()
    return AdresService(get_adres_adapter(settings), settings)


def get_rethus_service() -> RethusService:
    settings = get_settings()
    return RethusService(get_rethus_adapter(settings), settings)


def get_eps_config_service() -> EpsConfigService:
    return EpsConfigService(get_settings().eps_config_path)


__all__ = [
    "build_job_runner_dependencies",
    "get_adres_service",
    "get_callback_service",
    "get_eps_config_service",
    "get_evidence_service",
    "get_job_service",
    "get_rethus_service",
    "init_app_state",
    "lifespan",
]


async def lifespan(_: object) -> AsyncGenerator[None, None]:
    settings = get_settings()
    init_app_state(settings)
    yield
