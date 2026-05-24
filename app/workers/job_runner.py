from app.core.errors import BusinessRuleError
from app.core.logging import get_logger
from app.domain.enums import JobEvent, JobStatus, JobType, Severity
from app.schemas.callbacks import ErrorPayload
from app.schemas.requests import AutomationJobRequest, RPA_JOB_TYPES
from app.services.callback_service import CallbackService
from app.workers.deps import JobRunnerDependencies, build_job_runner_dependencies
from app.workers.ocr_pipeline_helpers import (
    append_raw_text_if_allowed,
    build_eps_rules,
    build_ocr_result,
    is_ocr_text_usable,
)
from app.workers.rpa_pipeline_helpers import build_radicacion_result, collect_evidences

logger = get_logger("job_runner")

RPA_JOB_TYPES_SET = RPA_JOB_TYPES


async def process_job(
    request: AutomationJobRequest,
    callback_service: CallbackService,
    dependencies: JobRunnerDependencies | None = None,
) -> None:
    deps = dependencies or build_job_runner_dependencies(callback_service=callback_service)
    job_uuid = request.job.uuid
    incapacidad_uuid = request.resolve_incapacidad_uuid()

    logger.info(
        "job_processing_started",
        extra={
            "event": "job_processing_started",
            "job_uuid": job_uuid,
            "incapacidad_uuid": incapacidad_uuid,
            "component": "job_runner",
        },
    )

    if request.job.type == JobType.OCR_ADRES_RETHUS:
        await _process_ocr_adres_rethus(request, deps)
        return

    if request.job.type in RPA_JOB_TYPES_SET:
        await _process_rpa_job(request, deps)
        return

    await deps.callback_service.send_event(
        callback_url=request.job.callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.JOB_RECEIVED,
        status=JobStatus.RUNNING,
        progress=5,
        message="Job recibido para procesamiento",
    )


async def _process_ocr_adres_rethus(
    request: AutomationJobRequest,
    deps: JobRunnerDependencies,
) -> None:
    job_uuid = request.job.uuid
    incapacidad_uuid = request.resolve_incapacidad_uuid()
    callback_url = request.job.callback_url

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.JOB_RECEIVED,
        status=JobStatus.RUNNING,
        progress=5,
        message="Job recibido para procesamiento",
    )

    primary_attachment = request.adjuntos[0]

    try:
        attachment_path = await deps.evidence_service.download_primary_attachment(
            job_uuid=job_uuid,
            incapacidad_uuid=incapacidad_uuid,
            adjunto=primary_attachment,
        )
    except BusinessRuleError as error:
        logger.error(
            "attachment_download_failed",
            extra={
                "event": "attachment_download_failed",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "job_runner",
                "safe_metadata": {"error_code": error.code},
            },
        )
        await _send_attachment_download_failure(request, deps, error, progress=5)
        return

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.OCR_STARTED,
        status=JobStatus.RUNNING,
        progress=10,
        message="OCR iniciado",
    )

    try:
        ocr_text = await deps.ocr_service.extract_text(attachment_path)
    except Exception:
        logger.error(
            "ocr_failed",
            extra={
                "event": "ocr_failed",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "job_runner",
            },
        )
        await _send_ocr_failure(request, deps, progress=10)
        return

    if not is_ocr_text_usable(ocr_text):
        logger.error(
            "ocr_empty_text",
            extra={
                "event": "ocr_empty_text",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "job_runner",
            },
        )
        await _send_ocr_failure(request, deps, progress=10)
        return

    extracted_fields = deps.field_extraction_service.extract_fields(ocr_text.raw_text)
    ocr_result = build_ocr_result(extracted_fields, ocr_text.confidence)

    ocr_result_partial = append_raw_text_if_allowed(
        {
            "ocr": ocr_result.model_dump(mode="json"),
            "extracted_fields": extracted_fields.model_dump(mode="json"),
        },
        raw_text=ocr_text.raw_text,
        settings=deps.settings,
    )

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.OCR_FINISHED,
        status=JobStatus.RUNNING,
        progress=30,
        message="OCR finalizado",
        result_partial=ocr_result_partial,
    )

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.ADRES_STARTED,
        status=JobStatus.RUNNING,
        progress=40,
        message="Validación ADRES iniciada",
    )

    adres_result = await deps.adres_service.validate_eps(
        tipo_documento=request.trabajador.tipo_documento,
        numero_documento=request.trabajador.numero_documento,
        fecha_inicio=extracted_fields.fecha_inicio,
        eps_detectada=extracted_fields.eps_detectada,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
    )

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.ADRES_FINISHED,
        status=JobStatus.RUNNING,
        progress=55,
        message="Validación ADRES finalizada",
        result_partial={"adres": adres_result.model_dump(mode="json")},
    )

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.RETHUS_STARTED,
        status=JobStatus.RUNNING,
        progress=60,
        message="Validación RETHUS iniciada",
    )

    rethus_result = await deps.rethus_service.validate_doctor(
        medico_nombre=extracted_fields.medico_nombre,
        registro_medico=extracted_fields.registro_medico,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
    )

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.RETHUS_FINISHED,
        status=JobStatus.RUNNING,
        progress=70,
        message="Validación RETHUS finalizada",
        result_partial={"rethus": rethus_result.model_dump(mode="json")},
    )

    eps_rules = build_eps_rules(extracted_fields)
    risk_assessment = deps.risk_service.evaluate_risk_and_recommendations(
        ocr=ocr_result,
        adres=adres_result,
        rethus=rethus_result,
        attachments=request.adjuntos,
        eps_rules=eps_rules,
    )
    extraction_alerts = deps.risk_service.evaluate_extraction_warnings(
        extracted_fields.extraction_warnings
    )
    risk_assessment = deps.risk_service.merge_assessments(risk_assessment, extraction_alerts)

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.VALIDATION_FINISHED,
        status=JobStatus.RUNNING,
        progress=80,
        message="Validación de riesgo finalizada",
        result_partial={
            "adres": adres_result.model_dump(mode="json"),
            "rethus": rethus_result.model_dump(mode="json"),
            "risk": risk_assessment.model_dump(mode="json"),
        },
    )

    job_completed_result = append_raw_text_if_allowed(
        {
            "ocr": ocr_result.model_dump(mode="json"),
            "extracted_fields": extracted_fields.model_dump(mode="json"),
            "adres": adres_result.model_dump(mode="json"),
            "rethus": rethus_result.model_dump(mode="json"),
            "risk": risk_assessment.model_dump(mode="json"),
        },
        raw_text=ocr_text.raw_text,
        settings=deps.settings,
    )

    await deps.callback_service.send_final_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.JOB_COMPLETED,
        status=JobStatus.SUCCESS,
        progress=100,
        message="Job completado exitosamente",
        result=job_completed_result,
    )


async def _send_attachment_download_failure(
    request: AutomationJobRequest,
    deps: JobRunnerDependencies,
    error: BusinessRuleError,
    *,
    progress: int,
) -> None:
    error_payload = ErrorPayload(
        code=error.code,
        severity=Severity.BLOCKING,
        source="evidence_service",
        retryable=error.retryable,
        user_action_required=error.user_action_required,
        safe_detail=error.safe_detail,
    )
    await deps.callback_service.send_final_event(
        callback_url=request.job.callback_url,
        job_uuid=request.job.uuid,
        incapacidad_uuid=request.resolve_incapacidad_uuid(),
        event=JobEvent.JOB_FAILED,
        status=JobStatus.ERROR,
        progress=progress,
        message="No fue posible descargar el adjunto",
        error=error_payload.model_dump(mode="json"),
    )


async def _send_ocr_failure(
    request: AutomationJobRequest,
    deps: JobRunnerDependencies,
    *,
    progress: int,
) -> None:
    error = ErrorPayload(
        code="OCR_FAILED",
        severity=Severity.BLOCKING,
        source="ocr_service",
        retryable=True,
        user_action_required=True,
        safe_detail="No fue posible extraer texto utilizable del documento",
    )
    await deps.callback_service.send_final_event(
        callback_url=request.job.callback_url,
        job_uuid=request.job.uuid,
        incapacidad_uuid=request.resolve_incapacidad_uuid(),
        event=JobEvent.JOB_FAILED,
        status=JobStatus.ERROR,
        progress=progress,
        message="El OCR no pudo procesar el documento",
        error=error.model_dump(mode="json"),
    )


async def _process_rpa_job(
    request: AutomationJobRequest,
    deps: JobRunnerDependencies,
) -> None:
    job_uuid = request.job.uuid
    incapacidad_uuid = request.resolve_incapacidad_uuid()
    callback_url = request.job.callback_url

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.JOB_RECEIVED,
        status=JobStatus.RUNNING,
        progress=5,
        message="Job recibido para procesamiento",
    )

    try:
        attachment_paths = await deps.evidence_service.download_all_attachments(
            job_uuid=job_uuid,
            incapacidad_uuid=incapacidad_uuid,
            adjuntos=request.adjuntos,
        )
    except BusinessRuleError as error:
        logger.error(
            "rpa_attachment_download_failed",
            extra={
                "event": "rpa_attachment_download_failed",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "job_runner",
                "safe_metadata": {"error_code": error.code},
            },
        )
        await _send_rpa_business_error(
            request,
            deps,
            error,
            progress=5,
            evidences=None,
        )
        return

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.RPA_STARTED,
        status=JobStatus.RUNNING,
        progress=85,
        message="RPA iniciado",
    )

    try:
        rpa_result = await deps.rpa_service.process_rpa_job(
            request,
            attachment_paths=attachment_paths,
        )
    except BusinessRuleError as error:
        logger.error(
            "rpa_execution_failed",
            extra={
                "event": "rpa_execution_failed",
                "job_uuid": job_uuid,
                "incapacidad_uuid": incapacidad_uuid,
                "component": "job_runner",
                "safe_metadata": {"error_code": error.code},
            },
        )
        await _send_rpa_business_error(
            request,
            deps,
            error,
            progress=85,
            evidences=None,
        )
        return

    evidences = collect_evidences(rpa_result)
    serialized_evidences = [evidence.model_dump(mode="json") for evidence in evidences]

    if evidences:
        await deps.callback_service.send_event(
            callback_url=callback_url,
            job_uuid=job_uuid,
            incapacidad_uuid=incapacidad_uuid,
            event=JobEvent.EVIDENCE_CAPTURED,
            status=JobStatus.RUNNING,
            progress=90,
            message="Evidencia capturada",
            result_partial={"evidences": serialized_evidences},
        )

    if rpa_result.status == "error":
        error_payload = rpa_result.error or ErrorPayload(
            code="EPS_PORTAL_UNAVAILABLE",
            severity=Severity.BLOCKING,
            source="rpa_service",
            retryable=True,
            user_action_required=False,
            safe_detail="La ejecución RPA falló en el portal EPS",
        )
        await deps.callback_service.send_final_event(
            callback_url=callback_url,
            job_uuid=job_uuid,
            incapacidad_uuid=incapacidad_uuid,
            event=JobEvent.JOB_FAILED,
            status=JobStatus.ERROR,
            progress=90 if evidences else 85,
            message="El job RPA falló",
            error=error_payload.model_dump(mode="json"),
            evidences=serialized_evidences,
        )
        return

    radicacion_result = build_radicacion_result(rpa_result)

    await deps.callback_service.send_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.RPA_FINISHED,
        status=JobStatus.RUNNING,
        progress=95,
        message="RPA finalizado",
        result_partial={
            "radicacion": radicacion_result.model_dump(mode="json"),
            "rpa": rpa_result.model_dump(mode="json"),
        },
    )

    await deps.callback_service.send_final_event(
        callback_url=callback_url,
        job_uuid=job_uuid,
        incapacidad_uuid=incapacidad_uuid,
        event=JobEvent.JOB_COMPLETED,
        status=JobStatus.SUCCESS,
        progress=100,
        message="Job completado exitosamente",
        result={"radicacion": radicacion_result.model_dump(mode="json")},
        evidences=serialized_evidences,
    )


async def _send_rpa_business_error(
    request: AutomationJobRequest,
    deps: JobRunnerDependencies,
    error: BusinessRuleError,
    *,
    progress: int,
    evidences: list[dict] | None,
) -> None:
    error_payload = ErrorPayload(
        code=error.code,
        severity=Severity.BLOCKING,
        source="rpa_service",
        retryable=error.retryable,
        user_action_required=error.user_action_required,
        safe_detail=error.safe_detail,
    )
    await deps.callback_service.send_final_event(
        callback_url=request.job.callback_url,
        job_uuid=request.job.uuid,
        incapacidad_uuid=request.resolve_incapacidad_uuid(),
        event=JobEvent.JOB_FAILED,
        status=JobStatus.ERROR,
        progress=progress,
        message="El job RPA falló",
        error=error_payload.model_dump(mode="json"),
        evidences=evidences or [],
    )
