from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def now() -> datetime:
    return datetime.utcnow()  # همه زمان‌ها UTC و بدون tzinfo ذخیره می‌شوند


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(unique=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(default=now)


class Provider(Base):  # شرکت مسافربری، شرکت تاکسی و ...
    __tablename__ = "providers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    service_type: Mapped[str] = mapped_column(String(20), default="bus")


class Vehicle(Base):
    __tablename__ = "vehicles"
    id: Mapped[int] = mapped_column(primary_key=True)
    plate: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id"))


class Trip(Base):
    __tablename__ = "trips"
    __table_args__ = (UniqueConstraint("vehicle_id", "departs_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"))
    origin: Mapped[str] = mapped_column(String(60))
    destination: Mapped[str] = mapped_column(String(60))
    departs_at: Mapped[datetime]


class Review(Base):
    __tablename__ = "reviews"
    # هر صندلی در هر سفر، هر بلیط و هر کاربر فقط یک نظر
    __table_args__ = (
        UniqueConstraint("trip_id", "seat_number"),
        UniqueConstraint("trip_id", "ticket_number"),
        UniqueConstraint("trip_id", "user_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id"), index=True)
    seat_number: Mapped[int]
    ticket_number: Mapped[str] = mapped_column(String(30))
    ratings: Mapped[dict] = mapped_column(JSON)
    recommend: Mapped[bool]
    comment: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending/approved/rejected
    created_at: Mapped[datetime] = mapped_column(default=now)
