from pydantic import BaseModel, Field

from app.domain.enums import JobType
from app.schemas.requests import (
    AdjuntoPayload,
    EmpresaPayload,
    IncapacidadPayload,
    MedicoPayload,
    RadicacionPayload,
    TrabajadorPayload,
)


class RpaContext(BaseModel):
    job_uuid: str = Field(min_length=1)
    incapacidad_uuid: str = Field(min_length=1)
    flow_type: JobType
    empresa: EmpresaPayload
    trabajador: TrabajadorPayload
    incapacidad: IncapacidadPayload
    medico: MedicoPayload | None = None
    radicacion: RadicacionPayload
    adjuntos: list[AdjuntoPayload]
    workspace_path: str = Field(min_length=1)
    attachment_paths: list[str] = Field(default_factory=list)
