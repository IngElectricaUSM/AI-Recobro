from app.schemas.callbacks import RpaResult
from app.workers.rpa_pipeline_helpers import build_radicacion_result


def test_build_radicacion_result_sets_radicada_for_successful_eps_radicacion():
    rpa_result = RpaResult(
        eps="SANITAS",
        flow_type="eps_radicacion",
        status="success",
        numero_radicado="RAD-SANITAS-789",
    )

    radicacion = build_radicacion_result(rpa_result)

    assert radicacion.estado_sugerido == "radicada"
    assert radicacion.numero_radicado == "RAD-SANITAS-789"


def test_build_radicacion_result_does_not_set_radicada_on_error():
    rpa_result = RpaResult(
        eps="SANITAS",
        flow_type="eps_radicacion",
        status="error",
    )

    radicacion = build_radicacion_result(rpa_result)

    assert radicacion.estado_sugerido is None
