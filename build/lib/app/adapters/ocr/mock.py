from app.domain.models import OcrTextResult

MOCK_SAMPLE_RAW_TEXT = """INCAPACIDAD MEDICA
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


class MockOcrAdapter:
    async def extract_text(self, file_path: str) -> OcrTextResult:
        return OcrTextResult(
            raw_text=MOCK_SAMPLE_RAW_TEXT,
            confidence=0.90,
            pages_processed=1,
            warnings=[],
        )


class FailingOcrAdapter:
    async def extract_text(self, file_path: str) -> OcrTextResult:
        return OcrTextResult(
            raw_text="",
            confidence=0.0,
            pages_processed=1,
            warnings=["OCR_FAILED"],
        )
