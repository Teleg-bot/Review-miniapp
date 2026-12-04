import logging
import hashlib
import hmac
import json
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import config
from .db import Base, engine, get_db
from .models import Provider, Review, Trip, User, Vehicle
from contextlib import asynccontextmanager

from aiogram import Bot
from aiogram.types import Update

from bot.admin import router as admin_router
from bot.bot import dp
Base.metadata.create_all(engine)
bot = Bot(config.BOT_TOKEN)


@asynccontextmanager
async def lifespan(_):
    dp.include_router(admin_router)
    if config.PUBLIC_URL and config.WEBHOOK_SECRET:
        await bot.set_webhook(f"{config.PUBLIC_URL}/webhook/{config.WEBHOOK_SECRET}")
    yield
    await bot.session.close()


app = FastAPI(title="Review Mini App API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS,
                   allow_methods=["*"], allow_headers=["*"])
CRIT = config.CRITERIA["bus"]


# ---------- احراز هویت: اعتبارسنجی initData تلگرام ----------
def verify_init_data(init_data: str) -> dict:
    data = dict(parse_qsl(init_data, keep_blank_values=True))
    received = data.pop("hash", None)
    if not received:
        raise HTTPException(401, "initData نامعتبر")
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", config.BOT_TOKEN.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    fresh = time.time() - int(data.get("auth_date", 0)) < 86400
    if not (hmac.compare_digest(calc, received) and fresh):
        raise HTTPException(401, "initData نامعتبر یا منقضی")
    return json.loads(data["user"])


def current_user(x_telegram_init_data: str = Header(""), db: Session = Depends(get_db)) -> User:
    tg = verify_init_data(x_telegram_init_data)
    user = db.scalar(select(User).where(User.telegram_id == tg["id"]))
    if not user:
        user = User(telegram_id=tg["id"])
        db.add(user)
        db.commit()
    return user


# ---------- اعتبارسنجی پلاک ----------
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_plate(p: str) -> str:
    p = re.sub(r"[\s\-–]", "", p.translate(DIGITS))
    m = re.fullmatch(r"(\d{2})([آ-ی])(\d{3})(\d{2})", p)
    if not m:
        raise ValueError("پلاک نامعتبر است (نمونه: 12ب345-67)")
    return f"{m[1]}{m[2]}{m[3]}-{m[4]}"


class ReviewIn(BaseModel):
    provider: str = Field(min_length=2, max_length=80)
    plate: str
    origin: str = Field(min_length=2, max_length=60)
    destination: str = Field(min_length=2, max_length=60)
    departs_at: datetime
    seat_number: int = Field(ge=1, le=60)
    ticket_number: str = Field(min_length=4, max_length=30)
    ratings: dict[str, int]
    recommend: bool
    comment: str = Field("", max_length=1000)

    @field_validator("plate")
    @classmethod
    def _plate(cls, v):
        return normalize_plate(v)


# ---------- ثبت نظر ----------
@app.post("/api/reviews", status_code=201)
def create_review(body: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.phone:
        raise HTTPException(403, "ابتدا در ربات شماره تلفن خود را تأیید کنید")
    if set(body.ratings) != set(CRIT) or not all(1 <= v <= 5 for v in body.ratings.values()):
        raise HTTPException(422, "امتیازها ناقص یا خارج از بازه ۱ تا ۵ است")

    dep = body.departs_at
    if dep.tzinfo:
        dep = dep.astimezone(timezone.utc).replace(tzinfo=None)
    now = datetime.utcnow()
    if not (dep < now <= dep + timedelta(hours=config.REVIEW_WINDOW_HOURS)):
        raise HTTPException(422, "نظر فقط پس از حرکت و تا %d ساعت بعد پذیرفته می‌شود" % config.REVIEW_WINDOW_HOURS)

    provider = db.scalar(select(Provider).where(Provider.name == body.provider.strip()))
    if not provider:
        provider = Provider(name=body.provider.strip())
        db.add(provider)
        db.flush()
    vehicle = db.scalar(select(Vehicle).where(Vehicle.plate == body.plate))
    if not vehicle:
        vehicle = Vehicle(plate=body.plate, provider_id=provider.id)
        db.add(vehicle)
        db.flush()
    elif vehicle.provider_id != provider.id:
        raise HTTPException(409, "این پلاک متعلق به شرکت دیگری ثبت شده است")
    trip = db.scalar(select(Trip).where(Trip.vehicle_id == vehicle.id, Trip.departs_at == dep))
    if not trip:
        trip = Trip(vehicle_id=vehicle.id, origin=body.origin.strip(),
                    destination=body.destination.strip(), departs_at=dep)
        db.add(trip)
        db.flush()
    elif (trip.origin, trip.destination) != (body.origin.strip(), body.destination.strip()):
        raise HTTPException(409, "مسیر با سایر مسافران این سفر هم‌خوانی ندارد")

    db.add(Review(user_id=user.id, trip_id=trip.id, seat_number=body.seat_number,
                  ticket_number=body.ticket_number.strip(), ratings=body.ratings,
                  recommend=body.recommend, comment=body.comment.strip(),
                  status="approved" if config.AUTO_APPROVE else "pending"))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "برای این صندلی/بلیط/کاربر قبلاً نظر ثبت شده است")
    return {"ok": True, "status": "approved" if config.AUTO_APPROVE else "pending"}


# ---------- نمایش نتایج ----------
def summarize(reviews: list[Review]) -> dict:
    n = len(reviews)
    if not n:
        return {"count": 0}
    avg = {k: round(sum(r.ratings[k] for r in reviews) / n, 2) for k in CRIT}
    return {"count": n, "average": avg, "overall": round(sum(avg.values()) / len(avg), 2),
            "recommend_pct": round(100 * sum(r.recommend for r in reviews) / n)}


@app.get("/api/vehicles/{plate}")
def vehicle_stats(plate: str, db: Session = Depends(get_db)):
    try:
        plate = normalize_plate(plate)
    except ValueError as e:
        raise HTTPException(422, str(e))
    rows = db.scalars(select(Review).join(Trip).join(Vehicle).where(
        Vehicle.plate == plate, Review.status == "approved")).all()
    return {"plate": plate, **summarize(list(rows))}


@app.get("/api/providers")
def providers(db: Session = Depends(get_db)):
    out = []
    for p in db.scalars(select(Provider)):
        rows = db.scalars(select(Review).join(Trip).join(Vehicle).where(
            Vehicle.provider_id == p.id, Review.status == "approved")).all()
        out.append({"id": p.id, "name": p.name, **summarize(list(rows))})
    return sorted(out, key=lambda x: x.get("overall", 0), reverse=True)
@app.post("/webhook/{secret}")
async def webhook(secret: str, request: Request):
    if not config.WEBHOOK_SECRET or not hmac.compare_digest(secret, config.WEBHOOK_SECRET):
        raise HTTPException(404)
    try:
        update = Update.model_validate(await request.json(), context={"bot": bot})
        await dp.feed_update(bot, update)
    except Exception:
        logging.exception("webhook error")
    return {"ok": True}
