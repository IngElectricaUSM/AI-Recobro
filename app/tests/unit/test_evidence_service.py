from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import httpx

from app.core.config import Settings
from app.core.errors import BusinessRuleError
from app.schemas.requests import AdjuntoPayload
from app.services.evidence_service import EvidenceService


def _adjunto(url: str = "https://storage.example.com/files/doc.pdf?token=secret-value") -> AdjuntoPayload:
    return AdjuntoPayload.model_validate(
        {
            "tipo": "CERTIFICADO_INCAPACIDAD",
            "archivo_id": 1001,
            "nombre_original": "incapacidad.pdf",
            "mime_type": "application/pdf",
            "size_kb": 850,
            "url_temporal": url,
        }
    )


def _settings(tmp_path) -> Settings:
    return Settings(
        job_workspace_root=str(tmp_path / "workspaces"),
        attachment_allowed_hosts="",
    )


@pytest.mark.asyncio
async def test_download_writes_attachment_to_job_workspace(tmp_path):
    settings = _settings(tmp_path)
    service = EvidenceService(settings)
    adjunto = _adjunto()

    mock_response = MagicMock()
    mock_response.content = b"%PDF-1.4 fake content"
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.evidence_service.httpx.AsyncClient", return_value=mock_client):
        local_path = await service.download_primary_attachment(
            job_uuid="job-123",
            incapacidad_uuid="inc-456",
            adjunto=adjunto,
        )

    expected_path = tmp_path / "workspaces" / "inc-456" / "job-123" / "incapacidad.pdf"
    assert local_path == str(expected_path)
    assert expected_path.read_bytes() == b"%PDF-1.4 fake content"


@pytest.mark.asyncio
async def test_download_does_not_log_full_temporal_url(tmp_path):
    settings = _settings(tmp_path)
    service = EvidenceService(settings)
    secret_url = "https://storage.example.com/files/doc.pdf?token=super-secret-token"
    adjunto = _adjunto(secret_url)

    mock_response = MagicMock()
    mock_response.content = b"pdf"
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.evidence_service.httpx.AsyncClient", return_value=mock_client):
        with patch("app.services.evidence_service.logger.info") as mock_info:
            await service.download_primary_attachment(
                job_uuid="job-123",
                incapacidad_uuid="inc-456",
                adjunto=adjunto,
            )

    started_call = mock_info.call_args_list[0]
    url_ref = started_call.kwargs["extra"]["safe_metadata"]["url_ref"]
    assert "super-secret-token" not in url_ref
    assert "storage.example.com" in url_ref
    assert "[redacted]" in url_ref


@pytest.mark.asyncio
async def test_download_failure_raises_controlled_error(tmp_path):
    settings = _settings(tmp_path)
    service = EvidenceService(settings)
    adjunto = _adjunto()

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(side_effect=httpx.ConnectError("network down"))
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.evidence_service.httpx.AsyncClient", return_value=mock_client):
        with pytest.raises(BusinessRuleError) as error_info:
            await service.download_primary_attachment(
                job_uuid="job-123",
                incapacidad_uuid="inc-456",
                adjunto=adjunto,
            )

    assert error_info.value.code == "ATTACHMENT_DOWNLOAD_FAILED"
