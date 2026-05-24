from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.dependencies import lifespan
from app.api.routes.automation_jobs import router as automation_jobs_router
from app.core.config import get_settings
from app.core.errors import BusinessRuleError
from app.core.logging import configure_logging
from app.schemas.responses import ErrorResponse


@asynccontextmanager
async def app_lifespan(app: FastAPI):
    async for _ in lifespan(app):
        yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        lifespan=app_lifespan,
    )
    app.include_router(automation_jobs_router)

    @app.exception_handler(BusinessRuleError)
    async def business_rule_error_handler(_: Request, error: BusinessRuleError) -> JSONResponse:
        body = ErrorResponse(
            code=error.code,
            message=error.safe_detail,
            safe_detail=error.safe_detail,
        )
        return JSONResponse(status_code=error.http_status, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, error: RequestValidationError) -> JSONResponse:
        body = ErrorResponse(
            code="VALIDATION_ERROR",
            message="Payload inválido",
            safe_detail="El payload no cumple el contrato esperado",
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    return app


app = create_app()
