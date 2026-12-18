from fastapi import APIRouter, Depends, status

from app.core.rate_limit import limit_auth
from app.routers.deps import AnyUser, AuthDep, DbSession
from app.schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut
from app.schemas.common import ErrorOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    dependencies=[Depends(limit_auth)],
    response_model=TokenOut,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorOut}, 422: {"model": ErrorOut}},
)
def register(data: RegisterIn, db: DbSession) -> TokenOut:
    """Create an account as a candidate or an employer and sign in."""
    return auth_service.register(db, data)


@router.post(
    "/login",
    response_model=TokenOut,
    dependencies=[Depends(limit_auth)],
    responses={401: {"model": ErrorOut}, 429: {"model": ErrorOut}},
)
def login(data: LoginIn, db: DbSession) -> TokenOut:
    return auth_service.login(db, data)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(auth: AuthDep, db: DbSession) -> None:
    """Revoke the current token so it cannot be used again before it expires."""
    auth_service.logout(db, auth.claims)


@router.get("/me", response_model=UserOut)
def me(user: AnyUser) -> UserOut:
    return UserOut.model_validate(user, from_attributes=True)
