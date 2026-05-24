import json
from pathlib import Path

from app.core.errors import BusinessRuleError
from app.schemas.requests import AdjuntoPayload, AutomationJobRequest, RadicacionPayload, RPA_JOB_TYPES
from app.schemas.rpa import EpsConfigDocument, EpsConfigEntry


class EpsConfigService:
    def __init__(self, config_path: str | Path) -> None:
        self._config_path = Path(config_path)
        self._entries_by_code = self._load_entries()

    @property
    def entries(self) -> list[EpsConfigEntry]:
        return list(self._entries_by_code.values())

    def get_eps_config(self, eps_code: str) -> EpsConfigEntry:
        normalized = eps_code.strip().upper().replace(" ", "_")
        entry = self._entries_by_code.get(normalized)
        if entry is None:
            raise BusinessRuleError(
                code="EPS_CONFIG_NOT_FOUND",
                safe_detail="La EPS indicada no existe en la configuración",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )
        return entry

    def get_max_file_size_kb(self, eps_code: str) -> int:
        return self.get_eps_config(eps_code).max_file_size_kb

    def validate_radicacion_payload(self, radicacion: RadicacionPayload) -> EpsConfigEntry:
        entry = self.get_eps_config(radicacion.eps_code)

        if radicacion.adapter_key != entry.adapter_key:
            raise BusinessRuleError(
                code="EPS_ADAPTER_KEY_MISMATCH",
                safe_detail="El adapter_key no coincide con la configuración de la EPS",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        if radicacion.max_file_size_kb != entry.max_file_size_kb:
            raise BusinessRuleError(
                code="EPS_MAX_FILE_SIZE_MISMATCH",
                safe_detail="El tamaño máximo informado no coincide con la configuración de la EPS",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        if entry.status != "active":
            raise BusinessRuleError(
                code="EPS_INACTIVE",
                safe_detail="La EPS indicada no está activa para radicación",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        return entry

    def validate_attachments_size(
        self,
        eps_code: str,
        adjuntos: list[AdjuntoPayload],
    ) -> None:
        max_file_size_kb = self.get_max_file_size_kb(eps_code)
        for adjunto in adjuntos:
            if adjunto.size_kb > max_file_size_kb:
                raise BusinessRuleError(
                    code="FILE_SIZE_EXCEEDED",
                    safe_detail="El archivo supera el tamaño máximo permitido por la EPS",
                    http_status=422,
                    retryable=False,
                    user_action_required=True,
                )

    def validate_rpa_job(self, request: AutomationJobRequest) -> None:
        if request.job.type not in RPA_JOB_TYPES:
            return

        if request.radicacion is None:
            raise BusinessRuleError(
                code="MISSING_RADICACION_PAYLOAD",
                safe_detail="El job RPA requiere datos de radicación",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        if not request.radicacion.credencial_ref.strip():
            raise BusinessRuleError(
                code="MISSING_CREDENTIAL_REF",
                safe_detail="El job RPA requiere una referencia de credencial EPS",
                http_status=422,
                retryable=False,
                user_action_required=True,
            )

        entry = self.validate_radicacion_payload(request.radicacion)
        self.validate_attachments_size(entry.eps_code, request.adjuntos)

    def _load_entries(self) -> dict[str, EpsConfigEntry]:
        raw_content = self._config_path.read_text(encoding="utf-8")
        raw_entries = json.loads(raw_content)
        document = EpsConfigDocument.from_list(raw_entries)
        return {entry.eps_code.upper(): entry for entry in document.entries}
