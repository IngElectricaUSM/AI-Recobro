import logging
import os
import re
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from app.core.errors import BusinessRuleError


class EpsPortalCredentials(BaseModel):
    model_config = ConfigDict(frozen=True)

    username: str
    password: str


class EpsCredentialResolver(Protocol):
    def resolve(self, credencial_ref: str, *, empresa_id: int) -> EpsPortalCredentials:
        ...


def normalize_credencial_ref_for_env(credencial_ref: str) -> str:
    normalized = credencial_ref.strip().upper()
    return re.sub(r"[^A-Z0-9]", "_", normalized)


def build_eps_credential_env_var_names(credencial_ref: str) -> tuple[str, str]:
    ref_key = normalize_credencial_ref_for_env(credencial_ref)
    prefix = f"EPS_CREDENTIAL_{ref_key}"
    return f"{prefix}_USERNAME", f"{prefix}_PASSWORD"


class MappingEpsCredentialResolver:
    def __init__(self, credentials_by_ref: dict[str, EpsPortalCredentials]) -> None:
        self._credentials_by_ref = credentials_by_ref

    def resolve(self, credencial_ref: str, *, empresa_id: int) -> EpsPortalCredentials:
        credentials = self._credentials_by_ref.get(credencial_ref.strip())
        if credentials is None:
            raise _credentials_not_configured_error()
        return credentials


class EnvironmentEpsCredentialResolver:
    """Resuelve credenciales EPS desde variables de entorno para el prototipo.

    Formato:
    - EPS_CREDENTIAL_{REF}_USERNAME
    - EPS_CREDENTIAL_{REF}_PASSWORD

    REF se obtiene normalizando credencial_ref: uppercase y caracteres no
    alfanuméricos reemplazados por `_`.

    Ejemplo:
    - credencial_ref = "cred-999"
    - EPS_CREDENTIAL_CRED_999_USERNAME
    - EPS_CREDENTIAL_CRED_999_PASSWORD
    """

    def resolve(self, credencial_ref: str, *, empresa_id: int) -> EpsPortalCredentials:
        username_var, password_var = build_eps_credential_env_var_names(credencial_ref)
        username = os.environ.get(username_var)
        password = os.environ.get(password_var)

        if not username:
            raise _credentials_not_configured_error()

        if not password:
            raise _credentials_not_configured_error()

        return EpsPortalCredentials(username=username, password=password)


def _credentials_not_configured_error() -> BusinessRuleError:
    return BusinessRuleError(
        code="EPS_CREDENTIALS_NOT_CONFIGURED",
        safe_detail="No hay credenciales configuradas para la referencia EPS indicada",
        http_status=422,
        retryable=False,
        user_action_required=True,
    )
