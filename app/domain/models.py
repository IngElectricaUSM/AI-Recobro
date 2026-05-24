from datetime import date

from pydantic import BaseModel, Field


class EpsRules(BaseModel):
    eps_code: str = Field(min_length=1)
    max_file_size_kb: int = Field(ge=1)
    required_attachment_types: list[str] = Field(default_factory=list)
    active: bool = True


class OcrTextResult(BaseModel):
    raw_text: str
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    pages_processed: int = Field(ge=1)
    warnings: list[str] = Field(default_factory=list)


class ExtractedIncapacityFields(BaseModel):
    trabajador_nombre: str | None = None
    trabajador_documento: str | None = None
    fecha_inicio: date | None = None
    fecha_fin: date | None = None
    dias_incapacidad: int | None = None
    eps_detectada: str | None = None
    diagnostico: str | None = None
    medico_nombre: str | None = None
    registro_medico: str | None = None
    ips_emisora: str | None = None
    tipo_incapacidad: str | None = None
    extraction_warnings: list[str] = Field(default_factory=list)
