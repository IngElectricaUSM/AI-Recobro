try:
    from enum import StrEnum
except ImportError:
    from enum import Enum

    class StrEnum(str, Enum):
        pass


class JobType(StrEnum):
    OCR_ADRES_RETHUS = "ocr_adres_rethus"
    SOLICITUD_TRANSCRIPCION = "solicitud_transcripcion"
    EPS_RADICACION = "eps_radicacion"


class JobStatus(StrEnum):
    ACCEPTED = "accepted"
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    CANCELLED = "cancelled"


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    BLOCKING = "blocking"
    CRITICAL = "critical"


class JobEvent(StrEnum):
    JOB_RECEIVED = "job_received"
    OCR_STARTED = "ocr_started"
    OCR_FINISHED = "ocr_finished"
    ADRES_STARTED = "adres_started"
    ADRES_FINISHED = "adres_finished"
    RETHUS_STARTED = "rethus_started"
    RETHUS_FINISHED = "rethus_finished"
    VALIDATION_STARTED = "validation_started"
    VALIDATION_FINISHED = "validation_finished"
    RPA_STARTED = "rpa_started"
    RPA_FINISHED = "rpa_finished"
    EVIDENCE_CAPTURED = "evidence_captured"
    JOB_FAILED = "job_failed"
    JOB_COMPLETED = "job_completed"


class EvidenceType(StrEnum):
    SCREENSHOT_FINAL = "screenshot_final"
    SCREENSHOT_ERROR = "screenshot_error"
    COMPROBANTE = "comprobante"


class DownloadStatus(StrEnum):
    PENDING = "pending"
    DOWNLOADED = "downloaded"
    FAILED = "failed"


class RecommendationActionType(StrEnum):
    CORRECT_DATA = "correct_data"
    MANUAL_VALIDATION = "manual_validation"
    UPLOAD_SUPPORT = "upload_support"
    IMPROVE_DOCUMENT_QUALITY = "improve_document_quality"
    COMPRESS_FILE = "compress_file"
    RETRY_LATER = "retry_later"
    CONTACT_EPS = "contact_eps"
    NO_ACTION_REQUIRED = "no_action_required"


class RiskOverallStatus(StrEnum):
    SIN_ALERTAS = "sin_alertas"
    REQUIERE_REVISION = "requiere_revision"
    EN_RIESGO = "en_riesgo"
    BLOQUEADO = "bloqueado"
