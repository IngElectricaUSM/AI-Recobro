from fastapi import APIRouter, BackgroundTasks, Depends, status

from app.api.dependencies import build_job_runner_dependencies, get_callback_service, get_job_service
from app.core.security import verify_internal_token
from app.schemas.requests import AutomationJobRequest
from app.schemas.responses import AcceptedJobResponse
from app.services.callback_service import CallbackService
from app.services.job_service import JobService
from app.workers.job_runner import process_job

router = APIRouter()


@router.post(
    "/automation/jobs",
    response_model=AcceptedJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_automation_job(
    payload: AutomationJobRequest,
    background_tasks: BackgroundTasks,
    _: None = Depends(verify_internal_token),
    job_service: JobService = Depends(get_job_service),
    callback_service: CallbackService = Depends(get_callback_service),
) -> AcceptedJobResponse:
    accepted_job = await job_service.accept_job(payload)
    dependencies = build_job_runner_dependencies(callback_service=callback_service)
    background_tasks.add_task(process_job, payload, callback_service, dependencies)
    return accepted_job
