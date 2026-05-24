from app.domain.enums import JobType
from app.schemas.callbacks import EvidenceRef, RadicacionResult, RpaResult


def build_radicacion_result(rpa_result: RpaResult) -> RadicacionResult:
    estado_sugerido = None
    if rpa_result.flow_type == JobType.SOLICITUD_TRANSCRIPCION.value:
        estado_sugerido = "transcripcion_solicitada"
    elif (
        rpa_result.flow_type == JobType.EPS_RADICACION.value
        and rpa_result.status == "success"
    ):
        estado_sugerido = "radicada"

    return RadicacionResult(
        flow_type=rpa_result.flow_type,
        eps=rpa_result.eps,
        numero_radicado=rpa_result.numero_radicado,
        estado_sugerido=estado_sugerido,
    )


def collect_evidences(rpa_result: RpaResult) -> list[EvidenceRef]:
    evidences: list[EvidenceRef] = []
    if rpa_result.screenshot_final is not None:
        evidences.append(rpa_result.screenshot_final)
    if rpa_result.comprobante_ref is not None:
        evidences.append(rpa_result.comprobante_ref)
    return evidences
