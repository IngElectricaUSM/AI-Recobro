import json
import re
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.adapters.adres.portal_consultation import (
    FormFillError,
    NumeroFillOutcome,
    build_safe_document_metadata,
    consultation_result_is_interpretable,
    fill_consultation_form,
    parse_consultation_result,
    _fill_numero_documento,
)
from app.adapters.adres.web import AdresWebAdapter
from app.core.config import Settings
from app.core.errors import AdresProviderError
from app.services.adres_service import AdresService


FORM_BODY = "Consulte su EPS\nTipo de documento\nNúmero de documento\nConsultar"
CONSULTATION_FRAME_URL = (
    "https://aplicaciones.adres.gov.co/BDUA_Internet/Pages/ConsultarAfiliadoWeb_2.aspx"
)


def _playwright_timeout_error():
    try:
        from playwright.async_api import TimeoutError as PlaywrightTimeoutError
    except ImportError:
        return TimeoutError("popup timeout")
    return PlaywrightTimeoutError("popup timeout")


class _AwaitablePopupValue:
    def __init__(self, popup_page: MagicMock | None) -> None:
        self._popup_page = popup_page

    def __await__(self):
        async def _resolve():
            return self._popup_page

        return _resolve().__await__()


class _PopupExpectContext:
    def __init__(
        self,
        *,
        popup_page: MagicMock | None = None,
        popup_wait_raises: Exception | None = None,
    ) -> None:
        self._popup_page = popup_page
        self._popup_wait_raises = popup_wait_raises
        self._popup_info = MagicMock()
        self._popup_info.value = _AwaitablePopupValue(popup_page)

    async def __aenter__(self) -> MagicMock:
        return self._popup_info

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        if self._popup_wait_raises is not None:
            raise self._popup_wait_raises
        if self._popup_page is None:
            raise _playwright_timeout_error()
        return False


def _build_consultation_portal_page(
    *,
    form_body: str = FORM_BODY,
    result_body: str,
    iframe_urls: list[str] | None = None,
    disabled_controls: int = 0,
    fill_raises: Exception | None = None,
    submit_raises: Exception | None = None,
    popup_result_body: str | None = None,
    popup_load_raises: Exception | None = None,
    fill_sticks: bool = True,
    clear_numero_on_tipo_select: bool = False,
    numero_via_label_only: bool = False,
    click_triggers_submit: bool = True,
    enter_triggers_submit: bool = True,
    form_submit_triggers_submit: bool = True,
) -> MagicMock:
    mock_page = MagicMock()
    mock_main_frame = MagicMock()
    mock_main_frame.url = "https://www.adres.gov.co/consulte-su-eps"
    mock_consultation_frame = MagicMock()
    mock_consultation_frame.url = CONSULTATION_FRAME_URL
    mock_consultation_frame.wait_for_timeout = AsyncMock()

    extra_frames = [MagicMock(url=url) for url in (iframe_urls or [])]
    mock_page.frames = [mock_main_frame, mock_consultation_frame, *extra_frames]
    mock_page.main_frame = mock_main_frame
    mock_page.wait_for_timeout = AsyncMock()

    submitted = {"value": False}
    numero_state = {"value": ""}

    body_locator = MagicMock()
    body_locator.inner_text = AsyncMock(return_value=form_body)
    mock_page.locator = MagicMock(return_value=body_locator)

    select_locator = MagicMock()
    select_locator.count = AsyncMock(return_value=1)
    select_locator.first = select_locator

    async def select_option_side_effect(*_args, **_kwargs) -> None:
        if clear_numero_on_tipo_select:
            numero_state["value"] = ""

    select_locator.select_option = AsyncMock(side_effect=select_option_side_effect)

    input_locator = MagicMock()
    input_locator.count = AsyncMock(return_value=1)
    input_locator.first = input_locator
    input_locator.nth = MagicMock(return_value=input_locator)
    input_locator.click = AsyncMock()
    input_locator.wait_for = AsyncMock()

    async def fill_side_effect(value: str, timeout: int = 3_000) -> None:
        if fill_raises is not None:
            raise fill_raises
        if value == "":
            numero_state["value"] = ""
            return
        if fill_sticks:
            numero_state["value"] = value

    async def type_side_effect(value: str, delay: int = 30, timeout: int = 10_000) -> None:
        numero_state["value"] = value

    input_locator.fill = AsyncMock(side_effect=fill_side_effect)
    input_locator.type = AsyncMock(side_effect=type_side_effect)
    input_locator.input_value = AsyncMock(side_effect=lambda: numero_state["value"])

    def _mark_submitted() -> None:
        submitted["value"] = True
        body_locator.inner_text = AsyncMock(return_value=result_body)

    async def press_side_effect(key: str) -> None:
        if key == "Enter" and enter_triggers_submit:
            _mark_submitted()

    input_locator.press = AsyncMock(side_effect=press_side_effect)

    submit_locator = MagicMock()
    submit_locator.count = AsyncMock(return_value=1)
    submit_locator.first = submit_locator
    submit_locator.wait_for = AsyncMock()
    submit_locator.is_disabled = AsyncMock(return_value=False)

    async def click_side_effect(timeout: int = 3_000) -> None:
        if submit_raises is not None:
            raise submit_raises
        if click_triggers_submit:
            _mark_submitted()

    submit_locator.click = AsyncMock(side_effect=click_side_effect)

    visible_form_locator = MagicMock()
    visible_form_locator.count = AsyncMock(return_value=1 if form_submit_triggers_submit else 0)
    visible_form_locator.first = visible_form_locator
    visible_form_locator.wait_for = AsyncMock()

    async def form_submit_side_effect(script: str) -> None:
        if form_submit_triggers_submit:
            _mark_submitted()

    visible_form_locator.evaluate = AsyncMock(side_effect=form_submit_side_effect)

    role_button_locator = MagicMock()
    role_button_locator.count = AsyncMock(return_value=0)
    role_button_locator.first = submit_locator

    form_locator = MagicMock()
    form_locator.count = AsyncMock(return_value=1)
    field_locator = MagicMock()
    field_locator.get_attribute = AsyncMock(
        side_effect=lambda attr: {"name": "tipoDoc", "id": "tipoDoc", "placeholder": None}.get(attr)
    )
    form_locator.nth = MagicMock(return_value=field_locator)

    disabled_locator = MagicMock()
    disabled_locator.count = AsyncMock(return_value=disabled_controls)

    visible_inputs_locator = MagicMock()
    visible_inputs_locator.count = AsyncMock(return_value=2)
    visible_inputs_locator.nth = MagicMock(side_effect=lambda index: select_locator if index == 0 else input_locator)

    def get_by_label_side_effect(label: object):
        label_text = getattr(label, "pattern", str(label))
        matches = False
        if isinstance(label_text, re.Pattern):
            matches = label_text.search("Número") is not None
        else:
            matches = "mero" in str(label_text).lower()
        if matches:
            label_locator = MagicMock()
            label_locator.count = AsyncMock(return_value=1)
            label_locator.first = input_locator
            return label_locator
        empty = MagicMock()
        empty.count = AsyncMock(return_value=0)
        empty.first = empty
        return empty

    def frame_locator_side_effect(selector: str):
        if selector == "body":
            return body_locator
        if selector == "input, select, textarea":
            return form_locator
        if selector == "form:visible":
            return visible_form_locator
        if (
            "submit" in selector.lower()
            or "Consultar" in selector
            or "Buscar" in selector
            or "consultar" in selector.lower()
        ):
            return submit_locator
        if selector.startswith("select"):
            return select_locator
        if "label:has-text" in selector or "Número" in selector:
            if numero_via_label_only:
                return input_locator
            return input_locator
        if ":visible" in selector and "input" in selector:
            return visible_inputs_locator
        if selector.startswith("input"):
            if "fecha" in selector.lower() or selector == "input[type='date']":
                empty = MagicMock()
                empty.count = AsyncMock(return_value=0)
                return empty
            if numero_via_label_only:
                empty = MagicMock()
                empty.count = AsyncMock(return_value=0)
                return empty
            return input_locator
        if "disabled" in selector:
            return disabled_locator
        fallback = MagicMock()
        fallback.count = AsyncMock(return_value=0)
        return fallback

    mock_consultation_frame.locator = MagicMock(side_effect=frame_locator_side_effect)
    mock_consultation_frame.get_by_label = MagicMock(side_effect=get_by_label_side_effect)
    mock_consultation_frame.get_by_role = MagicMock(return_value=role_button_locator)
    mock_main_frame.locator = MagicMock(side_effect=frame_locator_side_effect)
    mock_main_frame.get_by_label = MagicMock(side_effect=lambda _label: MagicMock(count=AsyncMock(return_value=0)))
    mock_page.locator = MagicMock(side_effect=frame_locator_side_effect)
    mock_page.get_by_label = MagicMock(side_effect=lambda _label: MagicMock(count=AsyncMock(return_value=0)))

    popup_page = None
    if popup_result_body is not None:
        popup_body_locator = MagicMock()
        popup_body_locator.inner_text = AsyncMock(return_value=popup_result_body)
        popup_page = MagicMock()
        popup_page.wait_for_load_state = AsyncMock()
        popup_page.close = AsyncMock()
        popup_page.locator = MagicMock(return_value=popup_body_locator)
        if popup_load_raises is not None:
            popup_page.wait_for_load_state = AsyncMock(side_effect=popup_load_raises)

    def expect_popup_side_effect(**kwargs):
        return _PopupExpectContext(popup_page=popup_page)

    mock_page.expect_popup = MagicMock(side_effect=expect_popup_side_effect)

    async def portal_page_factory():
        return mock_page, None

    portal_page_factory.popup_page = popup_page
    portal_page_factory.consultation_frame = mock_consultation_frame
    portal_page_factory.main_frame = mock_main_frame
    portal_page_factory.numero_state = numero_state
    portal_page_factory.submit_locator = submit_locator
    portal_page_factory.input_locator = input_locator
    portal_page_factory.visible_form_locator = visible_form_locator
    return portal_page_factory


def _build_adapter(portal_page_factory) -> AdresWebAdapter:
    return AdresWebAdapter(
        Settings(adres_provider="web"),
        portal_page_factory=portal_page_factory,
    )


def test_parse_consultation_result_extracts_eps_estado_regimen_and_fecha():
    body_text = """
    Entidad: EPS SANITAS
    Estado de afiliación: ACTIVO
    Régimen: CONTRIBUTIVO
    Fecha de consulta: 15/01/2026
    """

    parsed = parse_consultation_result(body_text)

    assert parsed.eps_encontrada == "SANITAS"
    assert parsed.estado_afiliacion == "ACTIVO"
    assert parsed.regimen == "CONTRIBUTIVO"
    assert parsed.fecha_consulta == date(2026, 1, 15)
    assert consultation_result_is_interpretable(parsed) is True


def test_parse_consultation_result_rejects_institutional_eps_text():
    body_text = """
    Entidad: DE LOS RECURSOS DEL SISTEMA GENERAL
    Régimen: FECHA DE AFILIACIÓN EFECTIVA
    """

    parsed = parse_consultation_result(body_text)

    assert parsed.eps_encontrada is None
    assert parsed.regimen is None
    assert consultation_result_is_interpretable(parsed) is False


def test_parse_consultation_result_headers_only_is_not_interpretable():
    body_text = "Entidad EPS\tRégimen\tEstado\tFecha de afiliación efectiva"

    parsed = parse_consultation_result(body_text)

    assert parsed.eps_encontrada is None
    assert parsed.regimen is None
    assert parsed.estado_afiliacion is None
    assert parsed.parse_metadata is not None
    assert parsed.parse_metadata["table_detected"] is True
    assert consultation_result_is_interpretable(parsed) is False


def test_parse_consultation_result_from_table_row():
    body_text = (
        "Entidad EPS\tRégimen\tEstado\tFecha de afiliación efectiva\n"
        "EPS SANITAS\tContributivo\tActivo\t15/01/2026"
    )

    parsed = parse_consultation_result(body_text)

    assert parsed.eps_encontrada == "SANITAS"
    assert parsed.regimen == "CONTRIBUTIVO"
    assert parsed.estado_afiliacion == "ACTIVO"
    assert parsed.fecha_consulta == date(2026, 1, 15)
    assert parsed.parse_metadata is not None
    assert parsed.parse_metadata["table_detected"] is True
    assert "REGIMEN" in parsed.parse_metadata["headers_detected"]


def test_parse_consultation_result_normalizes_known_eps_and_regimen():
    parsed = parse_consultation_result(
        "Entidad: EPS MUTUAL SER\nRégimen: Subsidiado\nEstado: ACTIVO"
    )

    assert parsed.eps_encontrada == "MUTUAL_SER"
    assert parsed.regimen == "SUBSIDIADO"


def test_parse_consultation_result_metadata_does_not_include_document_number():
    body_text = "Entidad: EPS SANITAS\nDocumento: 9876543210\nEstado: ACTIVO"
    parsed = parse_consultation_result(body_text)

    serialized = json.dumps(parsed.parse_metadata or {}, ensure_ascii=False)
    assert "9876543210" not in serialized


def test_parse_consultation_result_detects_sin_afiliacion():
    parsed = parse_consultation_result("No se encuentra afiliado en la base de datos")

    assert parsed.sin_afiliacion is True
    assert parsed.estado_afiliacion == "NO AFILIADO"
    assert consultation_result_is_interpretable(parsed) is True


@pytest.mark.asyncio
async def test_validate_eps_success_with_eps_encontrada():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO\nRégimen: CONTRIBUTIVO",
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    assert result.eps_encontrada == "SANITAS"
    assert result.estado_afiliacion == "ACTIVO"
    assert result.regimen == "CONTRIBUTIVO"


@pytest.mark.asyncio
async def test_validate_eps_eps_matches_document_via_service():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
    )
    service = AdresService(_build_adapter(portal_page_factory), Settings())

    result = await service.validate_eps(
        tipo_documento="CC",
        numero_documento="1234567890",
        fecha_inicio=date(2026, 5, 1),
        eps_detectada="SANITAS",
    )

    assert result.status == "success"
    assert result.eps_encontrada == "SANITAS"
    assert result.matches_document_eps is True


@pytest.mark.asyncio
async def test_validate_eps_eps_differs_from_document_via_service():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SURA\nEstado de afiliación: ACTIVO",
    )
    service = AdresService(_build_adapter(portal_page_factory), Settings())

    result = await service.validate_eps(
        tipo_documento="CC",
        numero_documento="1234567890",
        fecha_inicio=date(2026, 5, 1),
        eps_detectada="SANITAS",
    )

    assert result.status == "success"
    assert result.eps_encontrada == "SURA"
    assert result.matches_document_eps is False


@pytest.mark.asyncio
async def test_validate_eps_sin_afiliacion():
    portal_page_factory = _build_consultation_portal_page(
        result_body="No se encuentra afiliado en la base de datos",
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    assert result.eps_encontrada is None
    assert result.estado_afiliacion == "NO AFILIADO"
    assert "sin afiliación" in (result.message or "").lower()


@pytest.mark.asyncio
async def test_validate_eps_unsupported_result_format():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Respuesta del portal sin campos reconocibles",
    )
    adapter = _build_adapter(portal_page_factory)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_UNSUPPORTED_RESULT_FORMAT"


@pytest.mark.asyncio
async def test_validate_eps_portal_timeout_on_submit():
    try:
        from playwright.async_api import TimeoutError as PlaywrightTimeoutError
    except ImportError:
        pytest.skip("playwright not installed")

    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS",
        submit_raises=PlaywrightTimeoutError("timeout"),
    )
    adapter = _build_adapter(portal_page_factory)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_PORTAL_TIMEOUT"


@pytest.mark.asyncio
async def test_validate_eps_captcha_required_blocks_consultation():
    mock_page = MagicMock()
    mock_main = MagicMock(url="https://www.adres.gov.co/consulte-su-eps")
    mock_page.frames = [mock_main]
    mock_page.main_frame = mock_main
    mock_page.wait_for_timeout = AsyncMock()

    body_locator = MagicMock()
    body_locator.inner_text = AsyncMock(
        return_value="Debe completar el captcha para continuar\nTipo de documento"
    )
    form_locator = MagicMock()
    form_locator.count = AsyncMock(return_value=1)
    field_locator = MagicMock()
    field_locator.get_attribute = AsyncMock(side_effect=lambda attr: {"name": "tipoDoc"}.get(attr))
    form_locator.nth = MagicMock(return_value=field_locator)
    disabled_locator = MagicMock()
    disabled_locator.count = AsyncMock(return_value=1)

    def locator_side_effect(selector: str):
        if selector == "body":
            return body_locator
        if selector == "input, select, textarea":
            return form_locator
        if "disabled" in selector:
            return disabled_locator
        fallback = MagicMock()
        fallback.count = AsyncMock(return_value=0)
        return fallback

    mock_main.locator = MagicMock(side_effect=locator_side_effect)
    mock_page.locator = MagicMock(side_effect=locator_side_effect)

    async def portal_page_factory():
        return mock_page, None

    adapter = _build_adapter(portal_page_factory)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_CAPTCHA_REQUIRED"


@pytest.mark.asyncio
async def test_validate_eps_recaptcha_iframe_does_not_block_when_form_available():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
        iframe_urls=["https://www.google.com/recaptcha/enterprise/anchor"],
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    assert result.eps_encontrada == "SANITAS"


@pytest.mark.asyncio
async def test_validate_eps_does_not_log_document_number(caplog: pytest.LogCaptureFixture):
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
        iframe_urls=["https://www.google.com/recaptcha/enterprise/anchor"],
    )
    adapter = _build_adapter(portal_page_factory)

    with caplog.at_level("INFO"):
        await adapter.validate_eps("CC", "9876543210", date(2026, 5, 1))

    serialized_logs = json.dumps([record.message for record in caplog.records], ensure_ascii=False)
    assert "9876543210" not in serialized_logs
    assert "<html" not in serialized_logs.lower()


@pytest.mark.asyncio
async def test_validate_eps_success_with_result_in_popup():
    portal_page_factory = _build_consultation_portal_page(
        result_body=FORM_BODY,
        popup_result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO\nRégimen: CONTRIBUTIVO",
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    assert result.eps_encontrada == "SANITAS"
    assert result.estado_afiliacion == "ACTIVO"
    assert result.regimen == "CONTRIBUTIVO"


@pytest.mark.asyncio
async def test_validate_eps_same_page_result_still_works_without_popup():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SURA\nEstado de afiliación: ACTIVO",
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    assert result.eps_encontrada == "SURA"


@pytest.mark.asyncio
async def test_validate_eps_popup_uninterpretable_raises_unsupported_format():
    portal_page_factory = _build_consultation_portal_page(
        result_body=FORM_BODY,
        popup_result_body="Respuesta del popup sin campos reconocibles",
    )
    adapter = _build_adapter(portal_page_factory)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_UNSUPPORTED_RESULT_FORMAT"


@pytest.mark.asyncio
async def test_validate_eps_popup_load_timeout_raises_portal_timeout():
    portal_page_factory = _build_consultation_portal_page(
        result_body=FORM_BODY,
        popup_result_body="Entidad: EPS SANITAS",
        popup_load_raises=_playwright_timeout_error(),
    )
    adapter = _build_adapter(portal_page_factory)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_PORTAL_TIMEOUT"


@pytest.mark.asyncio
async def test_validate_eps_popup_wait_timeout_falls_back_to_same_page_result():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS NUEVA EPS\nEstado de afiliación: ACTIVO",
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    assert result.eps_encontrada == "NUEVA_EPS"


@pytest.mark.asyncio
async def test_validate_eps_popup_closes_after_success():
    portal_page_factory = _build_consultation_portal_page(
        result_body=FORM_BODY,
        popup_result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
    )
    adapter = _build_adapter(portal_page_factory)

    await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    popup_page = portal_page_factory.popup_page
    assert popup_page is not None
    popup_page.close.assert_awaited_once()


def _build_numero_field_frame(*, fill_sticks: bool = True) -> MagicMock:
    frame = MagicMock()
    frame.wait_for_timeout = AsyncMock()
    state = {"value": ""}

    field = MagicMock()
    field.wait_for = AsyncMock()
    field.click = AsyncMock()

    async def fill_side_effect(value: str, timeout: int = 3_000) -> None:
        if value == "":
            state["value"] = ""
            return
        if fill_sticks:
            state["value"] = value

    async def type_side_effect(value: str, delay: int = 30, timeout: int = 10_000) -> None:
        state["value"] = value

    field.fill = AsyncMock(side_effect=fill_side_effect)
    field.type = AsyncMock(side_effect=type_side_effect)
    field.input_value = AsyncMock(side_effect=lambda: state["value"])

    label_locator = MagicMock()
    label_locator.count = AsyncMock(return_value=1)
    label_locator.first = field

    empty_locator = MagicMock()
    empty_locator.count = AsyncMock(return_value=0)
    empty_locator.first = empty_locator

    select_locator = MagicMock()
    select_locator.count = AsyncMock(return_value=1)
    select_locator.first = select_locator
    select_locator.select_option = AsyncMock()

    def locator_side_effect(selector: str):
        if selector.startswith("select"):
            return select_locator
        if "fecha" in selector.lower():
            empty = MagicMock()
            empty.count = AsyncMock(return_value=0)
            return empty
        return empty_locator

    frame.get_by_label = MagicMock(return_value=label_locator)
    frame.locator = MagicMock(side_effect=locator_side_effect)
    frame.state = state
    frame.numero_field = field
    return frame


@pytest.mark.asyncio
async def test_validate_eps_fills_numero_inside_consultation_iframe():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    assert portal_page_factory.numero_state["value"] == "1234567890"
    portal_page_factory.consultation_frame.get_by_label.assert_called()
    portal_page_factory.main_frame.get_by_label.assert_not_called()


@pytest.mark.asyncio
async def test_fill_numero_documento_using_label_numero():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
        numero_via_label_only=True,
    )
    frame = portal_page_factory.consultation_frame

    filled = await fill_consultation_form(
        frame,
        tipo_documento="CC",
        numero_documento="1234567890",
        fecha_inicio=date(2026, 5, 1),
    )

    assert filled is True
    assert portal_page_factory.numero_state["value"] == "1234567890"
    frame.get_by_label.assert_called()


@pytest.mark.asyncio
async def test_fill_numero_documento_uses_type_when_fill_does_not_stick():
    frame = _build_numero_field_frame(fill_sticks=False)

    outcome = await _fill_numero_documento(frame, "1234567890")

    assert outcome.success is True
    assert outcome.write_method == "type"
    assert frame.state["value"] == "1234567890"
    frame.numero_field.type.assert_awaited()


@pytest.mark.asyncio
async def test_fill_consultation_form_retries_numero_after_first_failure():
    frame = _build_numero_field_frame()
    outcomes = [
        NumeroFillOutcome(success=False, strategy_name="input_id_num", field_visible=True),
        NumeroFillOutcome(
            success=True,
            strategy_name="label_get_by_label",
            field_visible=True,
            value_written=True,
            write_method="fill",
        ),
    ]

    with patch(
        "app.adapters.adres.portal_consultation._fill_numero_documento",
        side_effect=outcomes,
    ) as mocked_fill:
        filled = await fill_consultation_form(
            frame,
            tipo_documento="CC",
            numero_documento="1234567890",
            fecha_inicio=date(2026, 5, 1),
        )

    assert filled is True
    assert mocked_fill.await_count == 2


@pytest.mark.asyncio
async def test_fill_numero_documento_raises_form_fill_failed_when_empty():
    frame = MagicMock()
    frame.wait_for_timeout = AsyncMock()
    empty = MagicMock()
    empty.count = AsyncMock(return_value=0)
    empty.first = empty

    select_locator = MagicMock()
    select_locator.count = AsyncMock(return_value=1)
    select_locator.first = select_locator
    select_locator.select_option = AsyncMock()

    def locator_side_effect(selector: str):
        if selector.startswith("select"):
            return select_locator
        return empty

    frame.get_by_label = MagicMock(return_value=empty)
    frame.locator = MagicMock(side_effect=locator_side_effect)

    with pytest.raises(FormFillError) as error_info:
        await fill_consultation_form(
            frame,
            tipo_documento="CC",
            numero_documento="1234567890",
            fecha_inicio=date(2026, 5, 1),
        )

    assert error_info.value.code == "ADRES_FORM_FILL_FAILED"
    assert error_info.value.safe_metadata["value_written"] is False
    assert "1234567890" not in json.dumps(error_info.value.safe_metadata, ensure_ascii=False)


@pytest.mark.asyncio
async def test_validate_eps_form_fill_failed_error_code():
    frame = MagicMock()
    frame.wait_for_timeout = AsyncMock()
    empty = MagicMock()
    empty.count = AsyncMock(return_value=0)
    empty.first = empty
    frame.get_by_label = MagicMock(return_value=empty)
    frame.locator = MagicMock(return_value=empty)

    mock_page = MagicMock()
    mock_main = MagicMock(url="https://www.adres.gov.co/consulte-su-eps")
    mock_consultation = frame
    mock_consultation.url = CONSULTATION_FRAME_URL
    mock_page.frames = [mock_main, mock_consultation]
    mock_page.main_frame = mock_main
    mock_page.wait_for_timeout = AsyncMock()
    mock_page.expect_popup = MagicMock()

    body_locator = MagicMock()
    body_locator.inner_text = AsyncMock(return_value=FORM_BODY)
    form_locator = MagicMock()
    form_locator.count = AsyncMock(return_value=1)
    field_locator = MagicMock()
    field_locator.get_attribute = AsyncMock(side_effect=lambda attr: {"name": "tipoDoc"}.get(attr))
    form_locator.nth = MagicMock(return_value=field_locator)

    select_locator = MagicMock()
    select_locator.count = AsyncMock(return_value=1)
    select_locator.first = select_locator
    select_locator.select_option = AsyncMock()

    def locator_side_effect(selector: str):
        if selector == "body":
            return body_locator
        if selector == "input, select, textarea":
            return form_locator
        if selector.startswith("select"):
            return select_locator
        return empty

    mock_main.locator = MagicMock(side_effect=locator_side_effect)
    mock_page.locator = MagicMock(side_effect=locator_side_effect)
    frame.locator = MagicMock(side_effect=locator_side_effect)

    async def portal_page_factory():
        return mock_page, None

    adapter = _build_adapter(portal_page_factory)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_FORM_FILL_FAILED"


@pytest.mark.asyncio
async def test_validate_eps_form_fill_failed_does_not_log_document_number(
    caplog: pytest.LogCaptureFixture,
):
    frame = MagicMock()
    frame.wait_for_timeout = AsyncMock()
    empty = MagicMock()
    empty.count = AsyncMock(return_value=0)
    empty.first = empty
    frame.get_by_label = MagicMock(return_value=empty)
    frame.locator = MagicMock(return_value=empty)
    frame.url = CONSULTATION_FRAME_URL

    mock_page = MagicMock()
    mock_main = MagicMock(url="https://www.adres.gov.co/consulte-su-eps")
    mock_page.frames = [mock_main, frame]
    mock_page.main_frame = mock_main
    mock_page.wait_for_timeout = AsyncMock()

    body_locator = MagicMock()
    body_locator.inner_text = AsyncMock(return_value=FORM_BODY)
    form_locator = MagicMock()
    form_locator.count = AsyncMock(return_value=1)
    field_locator = MagicMock()
    field_locator.get_attribute = AsyncMock(side_effect=lambda attr: {"name": "tipoDoc"}.get(attr))
    form_locator.nth = MagicMock(return_value=field_locator)
    select_locator = MagicMock()
    select_locator.count = AsyncMock(return_value=1)
    select_locator.first = select_locator
    select_locator.select_option = AsyncMock()

    def locator_side_effect(selector: str):
        if selector == "body":
            return body_locator
        if selector == "input, select, textarea":
            return form_locator
        if selector.startswith("select"):
            return select_locator
        return empty

    mock_main.locator = MagicMock(side_effect=locator_side_effect)
    mock_page.locator = MagicMock(side_effect=locator_side_effect)
    frame.locator = MagicMock(side_effect=locator_side_effect)

    async def portal_page_factory():
        return mock_page, None

    adapter = _build_adapter(portal_page_factory)

    with caplog.at_level("WARNING"):
        with pytest.raises(AdresProviderError):
            await adapter.validate_eps("CC", "9876543210", date(2026, 5, 1))

    serialized_logs = json.dumps([record.message for record in caplog.records], ensure_ascii=False)
    assert "9876543210" not in serialized_logs


def test_build_safe_document_metadata_masks_suffix_only():
    metadata = build_safe_document_metadata("1002210114")

    assert metadata["document_length"] == 10
    assert metadata["document_suffix_masked"] == "**14"
    assert "1002210114" not in json.dumps(metadata, ensure_ascii=False)


@pytest.mark.asyncio
async def test_validate_eps_submit_via_consultar_button_click():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
        click_triggers_submit=True,
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    portal_page_factory.submit_locator.click.assert_awaited()


@pytest.mark.asyncio
async def test_validate_eps_submit_falls_back_to_enter_when_click_has_no_effect():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
        click_triggers_submit=False,
        enter_triggers_submit=True,
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    portal_page_factory.submit_locator.click.assert_awaited()
    portal_page_factory.input_locator.press.assert_awaited_with("Enter")


@pytest.mark.asyncio
async def test_validate_eps_submit_falls_back_to_form_submit():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
        click_triggers_submit=False,
        enter_triggers_submit=False,
        form_submit_triggers_submit=True,
    )
    adapter = _build_adapter(portal_page_factory)

    result = await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert result.status == "success"
    portal_page_factory.visible_form_locator.evaluate.assert_awaited()


@pytest.mark.asyncio
async def test_validate_eps_form_submit_failed_when_no_strategy_advances():
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
        click_triggers_submit=False,
        enter_triggers_submit=False,
        form_submit_triggers_submit=False,
    )
    adapter = _build_adapter(portal_page_factory)

    with pytest.raises(AdresProviderError) as error_info:
        await adapter.validate_eps("CC", "1234567890", date(2026, 5, 1))

    assert error_info.value.code == "ADRES_FORM_SUBMIT_FAILED"


@pytest.mark.asyncio
async def test_validate_eps_form_submit_failed_does_not_log_document_number(
    caplog: pytest.LogCaptureFixture,
):
    portal_page_factory = _build_consultation_portal_page(
        result_body="Entidad: EPS SANITAS\nEstado de afiliación: ACTIVO",
        click_triggers_submit=False,
        enter_triggers_submit=False,
        form_submit_triggers_submit=False,
    )
    adapter = _build_adapter(portal_page_factory)

    with caplog.at_level("WARNING"):
        with pytest.raises(AdresProviderError):
            await adapter.validate_eps("CC", "9876543210", date(2026, 5, 1))

    serialized_logs = json.dumps([record.message for record in caplog.records], ensure_ascii=False)
    assert "9876543210" not in serialized_logs
