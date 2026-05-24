from datetime import date

import pytest

from app.adapters.ocr.mock import MOCK_SAMPLE_RAW_TEXT
from app.services.field_extraction_service import FieldExtractionService, normalize_eps

SAMPLE_RAW_TEXT = MOCK_SAMPLE_RAW_TEXT


@pytest.fixture
def service() -> FieldExtractionService:
    return FieldExtractionService()


def test_extracts_trabajador_nombre(service: FieldExtractionService):
    fields = service.extract_fields(SAMPLE_RAW_TEXT)
    assert fields.trabajador_nombre == "JUAN CARLOS PEREZ LOPEZ"


def test_extracts_trabajador_documento(service: FieldExtractionService):
    fields = service.extract_fields(SAMPLE_RAW_TEXT)
    assert fields.trabajador_documento == "123456789"


def test_normalizes_document_removing_dots(service: FieldExtractionService):
    raw_text = "Paciente: TEST USER\nCC: 1.234.567.890\nEPS: SANITAS\nDias: 3"
    fields = service.extract_fields(raw_text)
    assert fields.trabajador_documento == "1234567890"


def test_extracts_fecha_inicio_as_date(service: FieldExtractionService):
    fields = service.extract_fields(SAMPLE_RAW_TEXT)
    assert fields.fecha_inicio == date(2026, 5, 1)


def test_extracts_fecha_fin_as_date(service: FieldExtractionService):
    fields = service.extract_fields(SAMPLE_RAW_TEXT)
    assert fields.fecha_fin == date(2026, 5, 5)


def test_extracts_dias_incapacidad_as_int(service: FieldExtractionService):
    fields = service.extract_fields(SAMPLE_RAW_TEXT)
    assert fields.dias_incapacidad == 5


def test_normalizes_eps_sanitas(service: FieldExtractionService):
    assert normalize_eps("EPS SANITAS") == "SANITAS"
    fields = service.extract_fields(SAMPLE_RAW_TEXT)
    assert fields.eps_detectada == "SANITAS"


def test_normalizes_nueva_eps(service: FieldExtractionService):
    raw_text = "Paciente: TEST\nCC: 123\nEPS: NUEVA E.P.S.\nDias: 1\nFecha inicio: 01/05/2026"
    fields = service.extract_fields(raw_text)
    assert fields.eps_detectada == "NUEVA_EPS"


def test_extracts_medico_nombre(service: FieldExtractionService):
    fields = service.extract_fields(SAMPLE_RAW_TEXT)
    assert fields.medico_nombre == "ANA RODRIGUEZ"


def test_extracts_registro_medico(service: FieldExtractionService):
    fields = service.extract_fields(SAMPLE_RAW_TEXT)
    assert fields.registro_medico == "RM12345"


def test_extracts_diagnostico(service: FieldExtractionService):
    fields = service.extract_fields(SAMPLE_RAW_TEXT)
    assert fields.diagnostico == "LUMBAGO NO ESPECIFICADO"


def test_full_sample_output(service: FieldExtractionService):
    fields = service.extract_fields(SAMPLE_RAW_TEXT)

    assert fields == FieldExtractionService().extract_fields(
        """INCAPACIDAD MEDICA
Paciente: JUAN CARLOS PEREZ LOPEZ
CC: 123456789
EPS: SANITAS
Fecha inicio: 01/05/2026
Fecha fin: 05/05/2026
Dias: 5
Medico: ANA RODRIGUEZ
Registro: RM12345
Diagnostico: LUMBAGO NO ESPECIFICADO
IPS: CLINICA EJEMPLO"""
    )
    assert fields.trabajador_nombre == "JUAN CARLOS PEREZ LOPEZ"
    assert fields.trabajador_documento == "123456789"
    assert fields.fecha_inicio == date(2026, 5, 1)
    assert fields.fecha_fin == date(2026, 5, 5)
    assert fields.dias_incapacidad == 5
    assert fields.eps_detectada == "SANITAS"
    assert fields.diagnostico == "LUMBAGO NO ESPECIFICADO"
    assert fields.medico_nombre == "ANA RODRIGUEZ"
    assert fields.registro_medico == "RM12345"
    assert fields.ips_emisora == "CLINICA EJEMPLO"
    assert fields.tipo_incapacidad is None
    assert fields.extraction_warnings == []


def test_warning_missing_start_date(service: FieldExtractionService):
    raw_text = "Paciente: JUAN\nCC: 123\nEPS: SANITAS\nDias: 5"
    fields = service.extract_fields(raw_text)
    assert "MISSING_START_DATE" in fields.extraction_warnings


def test_warning_missing_worker_document(service: FieldExtractionService):
    raw_text = "Paciente: JUAN\nEPS: SANITAS\nDias: 5\nFecha inicio: 01/05/2026"
    fields = service.extract_fields(raw_text)
    assert "MISSING_WORKER_DOCUMENT" in fields.extraction_warnings


def test_warning_missing_days(service: FieldExtractionService):
    raw_text = "Paciente: JUAN\nCC: 123\nEPS: SANITAS\nFecha inicio: 01/05/2026"
    fields = service.extract_fields(raw_text)
    assert "MISSING_DAYS" in fields.extraction_warnings


def test_warning_missing_eps(service: FieldExtractionService):
    raw_text = "Paciente: JUAN\nCC: 123\nDias: 5\nFecha inicio: 01/05/2026"
    fields = service.extract_fields(raw_text)
    assert "MISSING_EPS" in fields.extraction_warnings
