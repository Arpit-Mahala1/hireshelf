from datetime import UTC, datetime

from sqlalchemy import and_, delete, exists, select
from sqlalchemy.orm import Session

from app.models import RevokedToken, User


def get_by_email(db: Session, email: str) -> User | None:
    return db.execute(select(User).where(User.email == email)).scalar_one_or_none()


def get_active_by_id(db: Session, user_id: int, jti: str) -> User | None:
    """Fetch the user unless the token id was revoked by a logout. One query for both checks."""
    revoked = exists().where(RevokedToken.jti == jti)
    stmt = select(User).where(and_(User.id == user_id, ~revoked))
    return db.execute(stmt).scalar_one_or_none()


def add(db: Session, email: str, password_hash: str, role: str) -> User:
    user = User(email=email, password_hash=password_hash, role=role)
    db.add(user)
    db.commit()
    return user


def revoke_token(db: Session, jti: str, expires_at: datetime) -> None:
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < datetime.now(UTC)))
    if db.get(RevokedToken, jti) is None:
        db.add(RevokedToken(jti=jti, expires_at=expires_at))
    db.commit()
