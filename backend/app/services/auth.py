from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import security
from app.core.errors import Conflict, Unauthorized
from app.core.rate_limit import login_guard
from app.models import User
from app.repositories import users
from app.schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut

BAD_LOGIN = "Email or password is incorrect."


def _token_response(user: User) -> TokenOut:
    token, expires_in = security.create_access_token(user.id, user.role)
    return TokenOut(
        access_token=token,
        expires_in=expires_in,
        user=UserOut(id=user.id, email=user.email, role=user.role, created_at=user.created_at),
    )


def register(db: Session, data: RegisterIn) -> TokenOut:
    if users.get_by_email(db, data.email):
        raise Conflict("An account with this email already exists.")
    password_hash = security.hash_password(data.password)
    try:
        user = users.add(db, data.email, password_hash, data.role.value)
    except IntegrityError as exc:  # two registrations for one email raced past the check above
        db.rollback()
        raise Conflict("An account with this email already exists.") from exc
    return _token_response(user)


def login(db: Session, data: LoginIn) -> TokenOut:
    login_guard.check(data.email)
    user = users.get_by_email(db, data.email)
    if user is None:
        security.burn_password_time(data.password)
    if user is None or not security.verify_password(data.password, user.password_hash):
        login_guard.record_failure(data.email)
        raise Unauthorized(BAD_LOGIN)
    login_guard.clear(data.email)
    return _token_response(user)


def logout(db: Session, claims: security.TokenClaims) -> None:
    users.revoke_token(db, claims.jti, claims.expires_at)
