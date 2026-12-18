import os
from functools import lru_cache

import jwt
from jwt import PyJWKClient
from jwt.exceptions import (
    PyJWTError,
    PyJWKClientError,
    PyJWKClientConnectionError,
)

from fastapi import Depends, HTTPException
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)


bearer_scheme = HTTPBearer(auto_error=False)

APPROVED_ROLES = {"aim-user", "aim-admin"}

AIM_ROLES = {
    "aim-user",
    "aim-admin",
    "aim-pending",
}


def unauthorized():
    return HTTPException(
        status_code=401,
        detail="Invalid or missing access token",
        headers={"WWW-Authenticate": "Bearer"},
    )


@lru_cache(maxsize=1)
def get_jwks_client(jwks_url: str):
    return PyJWKClient(
        jwks_url,
        cache_jwk_set=True,
        lifespan=300,
        timeout=5,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
):
    if credentials is None:
        raise unauthorized()

    issuer = os.getenv("KEYCLOAK_ISSUER", "")
    jwks_url = os.getenv("KEYCLOAK_JWKS_URL", "")

    audience = os.getenv(
        "KEYCLOAK_AUDIENCE", "aim-backend"
    )

    frontend_client = os.getenv(
        "KEYCLOAK_FRONTEND_CLIENT_ID", "aim-frontend"
    )

    if not issuer or not jwks_url:
        raise HTTPException(
            status_code=503,
            detail="Authentication service is not configured",
        )

    token = credentials.credentials

    try:
        header = jwt.get_unverified_header(token)

        if header.get("alg") != "RS256":
            raise unauthorized()

        signing_key = (
            get_jwks_client(jwks_url)
            .get_signing_key_from_jwt(token)
        )

        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=issuer,
            audience=audience,
            options={
                "require": [
                    "exp",
                    "iat",
                    "iss",
                    "aud",
                    "sub",
                ]
            },
        )

    except PyJWKClientConnectionError as exc:
        raise HTTPException(
            status_code=503,
            detail="Authentication service unavailable",
        ) from exc

    except (PyJWTError, PyJWKClientError) as exc:
        raise unauthorized() from exc

    if (
        claims.get("azp") != frontend_client
        or claims.get("typ") != "Bearer"
    ):
        raise unauthorized()

    realm_access = claims.get("realm_access", {})

    if not isinstance(realm_access, dict):
        raise unauthorized()

    raw_roles = realm_access.get("roles", [])

    if not isinstance(raw_roles, list) or any(
        not isinstance(role, str) for role in raw_roles
    ):
        raise unauthorized()

    roles = sorted(set(raw_roles) & AIM_ROLES)

    if APPROVED_ROLES.issubset(set(roles)):
        raise HTTPException(
            status_code=403,
            detail="Conflicting account roles",
        )

    return {
        "id": claims["sub"],
        "username": claims.get("preferred_username"),
        "email": claims.get("email"),
        "roles": roles,
    }


def require_approved_user(
    user: dict = Depends(get_current_user),
):
    roles = set(user["roles"])

    if (
        "aim-pending" in roles
        or not roles.intersection(APPROVED_ROLES)
    ):
        raise HTTPException(
            status_code=403,
            detail="Account approval required",
        )

    return user


def require_admin(
    user: dict = Depends(require_approved_user),
):
    if "aim-admin" not in user["roles"]:
        raise HTTPException(
            status_code=403,
            detail="Administrator permission required",
        )

    return user
