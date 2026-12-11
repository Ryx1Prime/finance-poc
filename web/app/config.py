from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    # Секреты берутся из общего .env в корне проекта
    finance_web_secret: str  # секрет клиента finance-web в Keycloak
    web_session_secret: str  # ключ подписи cookie

    oidc_issuer: str = "http://keycloak:8080/realms/bank"
    client_id: str = "finance-web"
    web_base_url: str = "http://localhost:8000"
    bank_api_url: str = "http://localhost:8001"
    redis_url: str = "redis://localhost:6379/0"

    @property
    def redirect_uri(self) -> str:
        return f"{self.web_base_url}/callback"


settings = Settings()