"""Shared FastAPI dependencies: database session, current user, role checks, pagination."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import Forbidden, Unauthorized
from app.core.rate_limit import enforce
from app.core.security import TokenClaims, decode_access_token
from app.models import User
from app.models.enums import Role
from app.repositories import users

DbSession = Annotated[Session, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False)
_settings = get_settings()


@dataclass(frozen=True)
class Auth:
    user: User
    claims: TokenClaims


def get_auth(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Auth:
    if credentials is None:
        raise Unauthorized("Sign in to continue.")
    claims = decode_access_token(credentials.credentials)
    user = users.get_active_by_id(db, claims.user_id, claims.jti)
    if user is None:
        raise Unauthorized("Your session is not valid. Please sign in again.")
    return Auth(user=user, claims=claims)


def current_user(auth: Annotated[Auth, Depends(get_auth)]) -> User:
    return auth.user


def require_role(role: Role):
    """Role is read from the database row, never from the token, so it cannot be forged."""

    def dependency(user: Annotated[User, Depends(current_user)]) -> User:
        if user.role != role.value:
            raise Forbidden("Your account type does not have access to this.")
        return user

    return dependency


AnyUser = Annotated[User, Depends(current_user)]
CandidateUser = Annotated[User, Depends(require_role(Role.CANDIDATE))]
EmployerUser = Annotated[User, Depends(require_role(Role.EMPLOYER))]
AuthDep = Annotated[Auth, Depends(get_auth)]


@dataclass(frozen=True)
class PageParams:
    page: int
    page_size: int


def page_params(
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[
        int, Query(ge=1, le=_settings.max_page_size)
    ] = _settings.default_page_size,
) -> PageParams:
    return PageParams(page=page, page_size=page_size)


Paging = Annotated[PageParams, Depends(page_params)]


def limit_search(user: Annotated[User, Depends(current_user)]) -> None:
    """Dependency for the ranking endpoints: limited per signed-in user."""
    enforce("search", str(user.id), get_settings().search_rate_limit)


def limit_messages(user: Annotated[User, Depends(current_user)]) -> None:
    """Dependency for applying and messaging, so one account cannot flood others."""
    enforce("message", str(user.id), get_settings().message_rate_limit)
