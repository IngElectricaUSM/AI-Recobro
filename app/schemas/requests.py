from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.domain.enums import JobType


class JobPayload(BaseModel):
    uuid: str = Field(min_length=1)
    type: JobType
    callback_url: HttpUrl


class EmpresaPayload(BaseModel):
    id: int
    tipo_identificacion: str
    numero_identificacion: str
    razon_social: str
    correo_contacto: str | None = None
    telefono_contacto: str | None = None


class TrabajadorPayload(BaseModel):
    id: int
    tipo_documento: str
    numero_documento: str
    nombres: str
    apellidos: str
    eps_actual: str | None = None
    tipo_cotizante: str | None = None
    ibc: float | None = None


class CasoPreliminarPayload(BaseModel):
    id: int
    uuid: str
    estado_actual: str


class IncapacidadPayload(BaseModel):
    id: int
    uuid: str
    numero_incapacidad: str | None = None
    tipo: str | None = None
    origen: str | None = None
    fecha_expedicion: date | None = None
    fecha_atencion: date | None = None
    fecha_inicio: date | None = None
    fecha_fin: date | None = None
    dias: int | None = None
    diagnostico_codigo: str | None = None
    es_prorroga: bool | None = None
    estado_actual: str


class MedicoPayload(BaseModel):
    id: int
    tipo_documento: str | None = None
    numero_documento: str | None = None
    nombre: str
    especialidad: str | None = None
    registro_medico: str | None = None
    rethus: str | None = None
    ips: str | None = None


class RadicacionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eps_code: str = Field(min_length=1)
    portal_url: HttpUrl
    adapter_key: str = Field(min_length=1)
    max_file_size_kb: int = Field(ge=1)
    credencial_ref: str = Field(min_length=1)


class AdjuntoPayload(BaseModel):
    tipo: str
    archivo_id: int
    nombre_original: str
    mime_type: Literal["application/pdf", "image/jpeg", "image/png"]
    size_kb: int = Field(ge=0)
    url_temporal: HttpUrl


class JobOptions(BaseModel):
    force_reprocess: bool = False
    priority: Literal["low", "normal", "high"] = "normal"
    requested_by: str | None = None


RPA_JOB_TYPES = {JobType.EPS_RADICACION, JobType.SOLICITUD_TRANSCRIPCION}


class AutomationJobRequest(BaseModel):
    job: JobPayload
    empresa: EmpresaPayload
    trabajador: TrabajadorPayload
    caso_preliminar: CasoPreliminarPayload | None = None
    incapacidad: IncapacidadPayload | None = None
    medico: MedicoPayload | None = None
    radicacion: RadicacionPayload | None = None
    adjuntos: list[AdjuntoPayload]
    options: JobOptions = Field(default_factory=JobOptions)

    @model_validator(mode="after")
    def validate_job_payload_shape(self) -> "AutomationJobRequest":
        if self.job.type == JobType.OCR_ADRES_RETHUS:
            if self.caso_preliminar is None:
                msg = "caso_preliminar es obligatorio para jobs ocr_adres_rethus"
                raise ValueError(msg)
            return self

        if self.job.type in RPA_JOB_TYPES:
            missing_fields: list[str] = []
            if self.incapacidad is None:
                missing_fields.append("incapacidad")
            if self.radicacion is None:
                missing_fields.append("radicacion")
            if missing_fields:
                msg = f"Campos obligatorios faltantes para job RPA: {', '.join(missing_fields)}"
                raise ValueError(msg)
            return self

        return self

    def resolve_incapacidad_uuid(self) -> str:
        if self.incapacidad is not None:
            return self.incapacidad.uuid
        if self.caso_preliminar is not None:
            return self.caso_preliminar.uuid
        msg = "No fue posible resolver incapacidad_uuid del request"
        raise ValueError(msg)
