from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Keycloak: издатель токенов и адрес, откуда берём публичные ключи
    oidc_issuer: str = "http://keycloak:8080/realms/bank"
    oidc_jwks_url: str = "http://keycloak:8080/realms/bank/protocol/openid-connect/certs"
    oidc_audience: str = "bank-api"

    # Искусственная задержка, имитирующая «внешний сервис» (для демонстрации кеша)
    simulated_latency_ms: int = 300

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()