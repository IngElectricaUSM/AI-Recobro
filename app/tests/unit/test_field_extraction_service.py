from datetime import date
from pathlib import Path

import pytest

from app.adapters.ocr.mock import MOCK_SAMPLE_RAW_TEXT
from app.services.field_extraction_service import FieldExtractionService, normalize_eps

SAMPLE_RAW_TEXT = MOCK_SAMPLE_RAW_TEXT
OCR_FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "ocr"


def _load_ocr_fixture(name: str) -> str:
    return (OCR_FIXTURES_DIR / name).read_text(encoding="utf-8")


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


SANITAS_REAL_TEXT = _load_ocr_fixture("sanitas_incapacidad_sample.txt")
SALUD_TOTAL_REAL_TEXT = _load_ocr_fixture("salud_total_incapacidad_sample.txt")
SURA_REAL_TEXT = _load_ocr_fixture("sura_incapacidad_sample.txt")


def test_ocr_fixtures_exist():
    assert (OCR_FIXTURES_DIR / "sanitas_incapacidad_sample.txt").exists()
    assert (OCR_FIXTURES_DIR / "salud_total_incapacidad_sample.txt").exists()
    assert (OCR_FIXTURES_DIR / "sura_incapacidad_sample.txt").exists()


def test_extracts_sanitas_real_case(service: FieldExtractionService):
    fields = service.extract_fields(SANITAS_REAL_TEXT)

    assert fields.trabajador_nombre == "Jose Alejandro Rivera Herrera"
    assert fields.trabajador_documento == "1002210114"
    assert fields.fecha_inicio == date(2026, 5, 1)
    assert fields.fecha_fin == date(2026, 5, 1)
    assert fields.dias_incapacidad == 30
    assert fields.eps_detectada == "SANITAS"
    assert fields.diagnostico == "S821"
    assert fields.medico_nombre == "R. ANDRES FELIPE TIJO"
    assert fields.registro_medico == "1019093117"
    assert fields.ips_emisora == "EPS Sanitas Centro médico soacha"
    assert fields.extraction_warnings == []


def test_extracts_salud_total_real_case(service: FieldExtractionService):
    fields = service.extract_fields(SALUD_TOTAL_REAL_TEXT)

    assert fields.trabajador_nombre == "MELANYS PAOLA JIMENEZ SANCHEZ"
    assert fields.trabajador_documento == "1002022473"
    assert fields.fecha_inicio == date(2026, 4, 21)
    assert fields.fecha_fin == date(2026, 4, 22)
    assert fields.dias_incapacidad == 2
    assert fields.eps_detectada == "SALUD_TOTAL"
    assert fields.diagnostico == "G432"
    assert fields.medico_nombre == "JAVIER DAVID GUZMAN BERNAL"
    assert fields.registro_medico == "1143457721"
    assert fields.ips_emisora == "CLINICA SAN IGNACIO"
    assert fields.tipo_incapacidad == "ENFERMEDAD_GENERAL"
    assert fields.extraction_warnings == []


def test_extracts_sura_real_case(service: FieldExtractionService):
    fields = service.extract_fields(SURA_REAL_TEXT)

    assert fields.trabajador_nombre == "LUIS CARLOS GARCIA URQUIJO"
    assert fields.trabajador_documento == "1065872824"
    assert fields.fecha_inicio == date(2026, 5, 9)
    assert fields.fecha_fin == date(2026, 5, 10)
    assert fields.dias_incapacidad == 2
    assert fields.eps_detectada == "SURA"
    assert fields.diagnostico == "H819"
    assert fields.medico_nombre == "ERAINYS YUSETH CHOLES DELUQUE"
    assert fields.registro_medico == "1118834975"
    assert fields.ips_emisora == "COOPERATIVA ANTIOQUEÑA DE SALUD COOPSANA IPS"
    assert fields.tipo_incapacidad == "ENFERMEDAD_GENERAL"
    assert fields.extraction_warnings == []


def test_parses_spanish_month_dates(service: FieldExtractionService):
    raw_text = (
        "Entidad: EPS002 SALUD TOTAL EPS\n"
        "Días de Incapacidad: 2 Fecha Inicial: 21/abril/2026 Fecha Final: 22/abril/2026"
    )
    fields = service.extract_fields(raw_text)

    assert fields.fecha_inicio == date(2026, 4, 21)
    assert fields.fecha_fin == date(2026, 4, 22)


def test_normalizes_eps_salud_total(service: FieldExtractionService):
    assert normalize_eps("EPS002 SALUD TOTAL EPS") == "SALUD_TOTAL"
    fields = service.extract_fields("Entidad: EPS002 SALUD TOTAL EPS\nDias: 1\nFecha Inicial: 01/05/2026")
    assert fields.eps_detectada == "SALUD_TOTAL"


def test_normalizes_eps_sura(service: FieldExtractionService):
    assert normalize_eps("EPS Y MEDICINA PREPAGADA SURAMERICANA SA") == "SURA"
    fields = service.extract_fields(
        "Administradora EPS010 EPS Y MEDICINA PREPAGADA SURAMERICANA SA\n"
        "Dias: 1\nFecha de Inicio : 01/05/2026"
    )
    assert fields.eps_detectada == "SURA"


def test_extracts_cie10_diagnosis_code(service: FieldExtractionService):
    fields = service.extract_fields("Diagnostico que genera la incapacidad:H819\nDias: 1\nDesde: 01/05/2026")
    assert fields.diagnostico == "H819"


def test_normalizes_tipo_incapacidad_enfermedad_general(service: FieldExtractionService):
    raw_text = "Primera Vez Enfermedad General (EG)\nDias: 1\nFecha de Inicio : 01/05/2026"
    fields = service.extract_fields(raw_text)
    assert fields.tipo_incapacidad == "ENFERMEDAD_GENERAL"


def test_extracts_document_from_identificacion_cc(service: FieldExtractionService):
    raw_text = "Identificación: C.C 1002210114\nDias: 1\nDesde: 01/05/2026\nEPS SANITAS"
    fields = service.extract_fields(raw_text)
    assert fields.trabajador_documento == "1002210114"


def test_extracts_document_from_tipo_documento_numero(service: FieldExtractionService):
    raw_text = (
        "Tipo Documento: Cédula_Ciudadanía Número: 1002022473\n"
        "Entidad: EPS002 SALUD TOTAL EPS\n"
        "Dias: 1\nFecha Inicial: 01/05/2026"
    )
    fields = service.extract_fields(raw_text)
    assert fields.trabajador_documento == "1002022473"


def test_extracts_registro_from_registro_and_t_profesional(service: FieldExtractionService):
    sanitas_fields = service.extract_fields("RM. Registro medico 1019093117\nDias: 1\nDesde: 01/05/2026\nEPS SANITAS")
    salud_total_fields = service.extract_fields(
        "T. Profesional 1143457721\nDias: 1\nFecha Inicial: 01/05/2026\nEntidad: SALUD TOTAL EPS"
    )

    assert sanitas_fields.registro_medico == "1019093117"
    assert salud_total_fields.registro_medico == "1143457721"


def test_missing_eps_warning_only_when_eps_not_present(service: FieldExtractionService):
    with_eps = service.extract_fields("EPS SANITAS\nDias: 1\nDesde: 01/05/2026\nIdentificación: C.C 123")
    without_eps = service.extract_fields("Dias: 1\nDesde: 01/05/2026\nIdentificación: C.C 123")

    assert "MISSING_EPS" not in with_eps.extraction_warnings
    assert "MISSING_EPS" in without_eps.extraction_warnings
