from pydantic_settings import BaseSettings, SettingsConfigDict

_RAW_TEXT_CALLBACK_ALLOWED_ENVS = frozenset({"local", "test"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "local"
    app_name: str = "airecobro-service"
    internal_token: str = "change-me"
    callback_token: str = "change-me"
    callback_allowed_hosts: str = "laravel-app.com,localhost"
    max_concurrent_jobs: int = 3
    job_workspace_root: str = "/tmp/airecobro/jobs"
    storage_backend: str = "local"
    local_sqlite_path: str = "/tmp/airecobro/airecobro_local.db"
    log_level: str = "INFO"
    playwright_headless: bool = True
    rpa_default_timeout_seconds: int = 60
    ocr_provider: str = "mock"
    ocr_fallback_to_mock: bool = True
    ocr_include_raw_text_in_callbacks: bool = False
    attachment_download_timeout_seconds: int = 60
    attachment_allowed_hosts: str = ""
    adres_provider: str = "mock"
    adres_source_url: str = "https://www.adres.gov.co/consulte-su-eps"
    adres_timeout_seconds: int = 30
    adres_fallback_to_mock: bool = True
    rethus_provider: str = "mock"
    rethus_timeout_seconds: int = 30
    rethus_fallback_to_mock: bool = True
    verification_challenge_enabled: bool = False
    verification_challenge_provider: str = "disabled"
    eps_config_path: str = "config/eps_config.json"
    eps_use_mock_adapters: bool = True

    @property
    def allow_raw_text_in_callbacks(self) -> bool:
        if not self.ocr_include_raw_text_in_callbacks:
            return False
        return self.app_env.strip().lower() in _RAW_TEXT_CALLBACK_ALLOWED_ENVS

    @property
    def callback_allowed_hosts_list(self) -> list[str]:
        return [host.strip() for host in self.callback_allowed_hosts.split(",") if host.strip()]

    @property
    def attachment_allowed_hosts_list(self) -> list[str]:
        return [
            host.strip() for host in self.attachment_allowed_hosts.split(",") if host.strip()
        ]


def get_settings() -> Settings:
    return Settings()
