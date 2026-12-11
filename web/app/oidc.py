from authlib.integrations.starlette_client import OAuth

from app.config import settings

oauth = OAuth()
oauth.register(
    name="keycloak",
    client_id=settings.client_id,
    client_secret=settings.finance_web_secret,
    # Адреса входа, обмена кода и ключей Authlib читает из «паспорта» провайдера
    server_metadata_url=f"{settings.oidc_issuer}/.well-known/openid-configuration",
    client_kwargs={
        "scope": "openid accounts:read transactions:read",
        "code_challenge_method": "S256",  # PKCE
    },
)