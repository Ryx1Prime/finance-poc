import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

bearer = HTTPBearer(auto_error=False)

# Клиент сам скачивает публичные ключи Keycloak и кеширует их
jwks_client = jwt.PyJWKClient(settings.oidc_jwks_url, cache_keys=True)


@dataclass(frozen=True)
class Principal:
    """Проверенная личность из токена: кто пришёл и что ему разрешено."""

    user_id: uuid.UUID
    scopes: frozenset[str]


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


def get_principal(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Principal:
    if creds is None:
        raise _unauthorized("Токен не передан")
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(creds.credentials)
        claims = jwt.decode(
            creds.credentials,
            signing_key.key,
            algorithms=["RS256"],  # алгоритм зафиксирован, чтобы его нельзя было подменить в заголовке токена
            audience=settings.oidc_audience,
            issuer=settings.oidc_issuer,
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
        user_id = uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError):
        raise _unauthorized("Недействительный токен") from None
    return Principal(user_id=user_id, scopes=frozenset(claims.get("scope", "").split()))


def require_scope(scope: str):
    """Зависимость: пускает только если в токене есть нужный scope."""

    def checker(principal: Principal = Depends(get_principal)) -> Principal:
        if scope not in principal.scopes:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Недостаточно прав: нужен scope {scope}")
        return principal

    return checker