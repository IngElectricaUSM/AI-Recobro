from pydantic_settings import BaseSettings, SettingsConfigDict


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
    attachment_download_timeout_seconds: int = 60
    attachment_allowed_hosts: str = ""
    adres_provider: str = "mock"
    adres_timeout_seconds: int = 30
    adres_fallback_to_mock: bool = True
    rethus_provider: str = "mock"
    rethus_timeout_seconds: int = 30
    rethus_fallback_to_mock: bool = True
    eps_config_path: str = "config/eps_config.json"
    eps_use_mock_adapters: bool = True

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
