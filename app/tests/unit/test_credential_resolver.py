import logging

import pytest

from app.adapters.eps.credential_resolver import (
    EnvironmentEpsCredentialResolver,
    build_eps_credential_env_var_names,
    normalize_credencial_ref_for_env,
)
from app.core.errors import BusinessRuleError


@pytest.mark.parametrize(
    ("credencial_ref", "expected"),
    [
        ("cred-999", "CRED_999"),
        ("  cred-999  ", "CRED_999"),
        ("cred.999", "CRED_999"),
        ("eps-sanitas-company-33", "EPS_SANITAS_COMPANY_33"),
        ("cred@999#ref", "CRED_999_REF"),
    ],
)
def test_normalize_credencial_ref_for_env(credencial_ref: str, expected: str):
    assert normalize_credencial_ref_for_env(credencial_ref) == expected


def test_build_eps_credential_env_var_names():
    username_var, password_var = build_eps_credential_env_var_names("cred-999")

    assert username_var == "EPS_CREDENTIAL_CRED_999_USERNAME"
    assert password_var == "EPS_CREDENTIAL_CRED_999_PASSWORD"


def test_environment_resolver_reads_credentials_from_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("EPS_CREDENTIAL_CRED_999_USERNAME", "portal-user")
    monkeypatch.setenv("EPS_CREDENTIAL_CRED_999_PASSWORD", "portal-pass")

    credentials = EnvironmentEpsCredentialResolver().resolve("cred-999", empresa_id=33)

    assert credentials.username == "portal-user"
    assert credentials.password == "portal-pass"


def test_environment_resolver_raises_when_username_missing(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("EPS_CREDENTIAL_CRED_999_USERNAME", raising=False)
    monkeypatch.setenv("EPS_CREDENTIAL_CRED_999_PASSWORD", "portal-pass")

    with pytest.raises(BusinessRuleError) as error_info:
        EnvironmentEpsCredentialResolver().resolve("cred-999", empresa_id=33)

    assert error_info.value.code == "EPS_CREDENTIALS_NOT_CONFIGURED"


def test_environment_resolver_raises_when_password_missing(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("EPS_CREDENTIAL_CRED_999_USERNAME", "portal-user")
    monkeypatch.delenv("EPS_CREDENTIAL_CRED_999_PASSWORD", raising=False)

    with pytest.raises(BusinessRuleError) as error_info:
        EnvironmentEpsCredentialResolver().resolve("cred-999", empresa_id=33)

    assert error_info.value.code == "EPS_CREDENTIALS_NOT_CONFIGURED"


def test_environment_resolver_does_not_log_secrets(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    monkeypatch.setenv("EPS_CREDENTIAL_CRED_999_USERNAME", "portal-user")
    monkeypatch.setenv("EPS_CREDENTIAL_CRED_999_PASSWORD", "super-secret-password")

    caplog.set_level(logging.DEBUG)
    EnvironmentEpsCredentialResolver().resolve("cred-999", empresa_id=33)

    serialized_logs = caplog.text
    assert "portal-user" not in serialized_logs
    assert "super-secret-password" not in serialized_logs
