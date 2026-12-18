from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    slug: Mapped[str] = mapped_column(String(60), unique=True)  # lower-cased lookup key


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (UniqueConstraint("city", "region", "country", name="uq_locations_place"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    city: Mapped[str] = mapped_column(String(80))
    region: Mapped[str] = mapped_column(String(80))
    country: Mapped[str] = mapped_column(String(80))

    @property
    def label(self) -> str:
        return f"{self.city}, {self.region}"
