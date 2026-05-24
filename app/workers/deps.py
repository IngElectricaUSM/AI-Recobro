from dataclasses import dataclass

from app.adapters.adres.base import AdresAdapter
from app.adapters.adres.factory import get_adres_adapter
from app.adapters.ocr.base import OcrAdapter
from app.adapters.ocr.factory import get_ocr_adapter
from app.adapters.rethus.base import RethusAdapter
from app.adapters.rethus.factory import get_rethus_adapter
from app.core.config import Settings, get_settings
from app.services.adres_service import AdresService
from app.services.callback_service import CallbackService
from app.services.eps_config_service import EpsConfigService
from app.services.evidence_service import EvidenceService
from app.services.field_extraction_service import FieldExtractionService
from app.services.ocr_service import OcrService
from app.services.recommendation_service import RecommendationService
from app.services.rethus_service import RethusService
from app.services.risk_service import RiskService
from app.services.rpa_service import RpaService


@dataclass(frozen=True)
class JobRunnerDependencies:
    ocr_service: OcrService
    field_extraction_service: FieldExtractionService
    adres_service: AdresService
    rethus_service: RethusService
    rpa_service: RpaService
    risk_service: RiskService
    recommendation_service: RecommendationService
    callback_service: CallbackService
    evidence_service: EvidenceService
    settings: Settings


def build_job_runner_dependencies(
    callback_service: CallbackService | None = None,
    ocr_adapter: OcrAdapter | None = None,
    adres_adapter: AdresAdapter | None = None,
    rethus_adapter: RethusAdapter | None = None,
    evidence_service: EvidenceService | None = None,
    settings: Settings | None = None,
) -> JobRunnerDependencies:
    resolved_settings = settings or get_settings()
    resolved_callback_service = callback_service or CallbackService(resolved_settings)
    recommendation_service = RecommendationService()
    resolved_adres_adapter = adres_adapter or get_adres_adapter(resolved_settings)
    resolved_rethus_adapter = rethus_adapter or get_rethus_adapter(resolved_settings)
    eps_config_service = EpsConfigService(resolved_settings.eps_config_path)
    return JobRunnerDependencies(
        ocr_service=OcrService(ocr_adapter or get_ocr_adapter(resolved_settings)),
        field_extraction_service=FieldExtractionService(),
        adres_service=AdresService(resolved_adres_adapter, resolved_settings),
        rethus_service=RethusService(resolved_rethus_adapter, resolved_settings),
        rpa_service=RpaService(eps_config_service, resolved_settings),
        risk_service=RiskService(recommendation_service),
        recommendation_service=recommendation_service,
        callback_service=resolved_callback_service,
        evidence_service=evidence_service or EvidenceService(resolved_settings),
        settings=resolved_settings,
    )
