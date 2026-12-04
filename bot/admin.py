from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select

from app import config
from app.db import SessionLocal
from app.models import Provider, Review, Trip, Vehicle

router = Router()


def is_admin(uid: int) -> bool:
    return uid in config.ADMIN_IDS


def card(r: Review, db) -> str:
    t = db.get(Trip, r.trip_id)
    v = db.get(Vehicle, t.vehicle_id)
    p = db.get(Provider, v.provider_id)
    avg = round(sum(r.ratings.values()) / len(r.ratings), 1)
    return (f"نظر #{r.id}\nشرکت: {p.name}\nپلاک: {v.plate}\n"
            f"مسیر: {t.origin} به {t.destination}\n"
            f"صندلی: {r.seat_number} | بلیط: {r.ticket_number}\n"
            f"میانگین امتیاز: {avg} | پیشنهاد: {'بله' if r.recommend else 'خیر'}\n"
            f"توضیح: {r.comment or '-'}")


def buttons(rid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="تأیید", callback_data=f"ok:{rid}"),
        InlineKeyboardButton(text="رد", callback_data=f"no:{rid}")]])


@router.message(Command("pending"))
async def pending(m: Message):
    if not is_admin(m.from_user.id):
        return
    with SessionLocal() as db:
        rows = db.scalars(select(Review).where(Review.status == "pending")
                          .order_by(Review.id).limit(5)).all()
        if not rows:
            return await m.answer("نظر در انتظاری وجود ندارد.")
        for r in rows:
            await m.answer(card(r, db), reply_markup=buttons(r.id))


@router.callback_query(F.data.regexp(r"^(ok|no):\d+$"))
async def decide(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await c.answer("دسترسی ندارید", show_alert=True)
    act, rid = c.data.split(":")
    with SessionLocal() as db:
        r = db.get(Review, int(rid))
        if r and r.status == "pending":
            r.status = "approved" if act == "ok" else "rejected"
            db.commit()
    await c.message.edit_text(c.message.text + ("\n\nتأیید شد" if act == "ok" else "\n\nرد شد"))
    await c.answer()
