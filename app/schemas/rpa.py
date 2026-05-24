from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ContractEvidenceRef(BaseModel):
    tipo: str
    url: HttpUrl


class RpaRadicacionSuccessResult(BaseModel):
    status: Literal["success"]
    numero_radicado: str
    mensaje: str | None = None
    evidencias: list[ContractEvidenceRef] = Field(default_factory=list)


class RpaCallbackSuccessResult(BaseModel):
    radicacion: RpaRadicacionSuccessResult


class RpaCallbackSuccessPayload(BaseModel):
    job_uuid: str = Field(min_length=1)
    incapacidad_uuid: str = Field(min_length=1)
    event: Literal["job_completed"]
    status: Literal["success"]
    result: RpaCallbackSuccessResult


class RpaErrorPayload(BaseModel):
    code: str
    message: str
    step: str | None = None


class RpaCallbackErrorPayload(BaseModel):
    job_uuid: str = Field(min_length=1)
    incapacidad_uuid: str = Field(min_length=1)
    event: Literal["job_failed"]
    status: Literal["failed"]
    error: RpaErrorPayload
    evidencias: list[ContractEvidenceRef] = Field(default_factory=list)


class OcrExtractedDataContract(BaseModel):
    numero_incapacidad: str | None = None
    tipo: str | None = None
    origen: str | None = None
    fecha_expedicion: date | None = None
    fecha_atencion: date | None = None
    fecha_inicio: date | None = None
    fecha_fin: date | None = None
    dias: int | None = None
    diagnostico_codigo: str | None = None
    eps_detectada: str | None = None
    medico_nombre: str | None = None
    registro_medico: str | None = None
    ips: str | None = None
    es_prorroga: bool | None = None


class OcrConfidenceContract(BaseModel):
    eps_detectada: float | None = None
    diagnostico_codigo: float | None = None
    medico_nombre: float | None = None


class OcrResultContract(BaseModel):
    status: Literal["processed", "error"]
    extracted_data: OcrExtractedDataContract
    confidence: OcrConfidenceContract | dict[str, float] | None = None


class AdresResultContract(BaseModel):
    status: Literal["success", "error", "skipped"]
    fecha_validacion: date | None = None
    eps_encontrada: str | None = None
    estado_afiliacion: str | None = None
    coincide_con_eps_laravel: bool | None = None


class RethusMedicoContract(BaseModel):
    nombre: str | None = None
    registro_medico: str | None = None
    especialidad: str | None = None
    rethus: str | None = None


class RethusResultContract(BaseModel):
    status: Literal["success", "error", "skipped"]
    medico: RethusMedicoContract | None = None


class OcrAdresRethusResultContract(BaseModel):
    ocr: OcrResultContract
    adres: AdresResultContract
    rethus: RethusResultContract


class OcrAdresRethusCallbackSuccessPayload(BaseModel):
    job_uuid: str = Field(min_length=1)
    incapacidad_uuid: str = Field(min_length=1)
    event: Literal["job_completed"]
    status: Literal["success"]
    result: OcrAdresRethusResultContract


class EpsConfigEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eps_code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    portal_url: str = Field(min_length=1)
    max_file_size_kb: int = Field(ge=1)
    adapter_key: str = Field(min_length=1)
    status: Literal["active", "inactive"]
    notes: str | None = None


class EpsConfigDocument(BaseModel):
    entries: list[EpsConfigEntry]

    @classmethod
    def from_list(cls, raw_entries: list[dict]) -> "EpsConfigDocument":
        return cls(entries=[EpsConfigEntry.model_validate(entry) for entry in raw_entries])
