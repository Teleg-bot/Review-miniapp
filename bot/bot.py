import asyncio

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import (InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
                           Message, ReplyKeyboardMarkup, ReplyKeyboardRemove, WebAppInfo)
from sqlalchemy import select

from app import config
from app.db import Base, SessionLocal, engine
from app.models import User
from bot.admin import router as admin_router
Base.metadata.create_all(engine)
dp = Dispatcher()


def open_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text="ثبت و مشاهده نظرات", web_app=WebAppInfo(url=config.WEBAPP_URL))]])


@dp.message(CommandStart())
async def start(m: Message):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.telegram_id == m.from_user.id))
    if u and u.phone:
        return await m.answer("خوش آمدید. برای ثبت یا مشاهده نظرات دکمه‌ی زیر را بزنید.", reply_markup=open_kb())
    kb = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True, keyboard=[[
        KeyboardButton(text="اشتراک‌گذاری شماره تلفن", request_contact=True)]])
    await m.answer("برای ثبت نظر معتبر، ابتدا شماره تلفن خود را با دکمه‌ی زیر تأیید کنید.", reply_markup=kb)


@dp.message(F.contact)
async def contact(m: Message):
    if m.contact.user_id != m.from_user.id:  # جلوگیری از ارسال شماره‌ی دیگران
        return await m.answer("لطفاً فقط شماره‌ی خودتان را با دکمه‌ی مخصوص ارسال کنید.")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.telegram_id == m.from_user.id))
        if not u:
            u = User(telegram_id=m.from_user.id)
            db.add(u)
        u.phone = m.contact.phone_number
        db.commit()
    await m.answer("شماره‌ی شما تأیید شد.", reply_markup=ReplyKeyboardRemove())
    await m.answer("اکنون می‌توانید نظر ثبت کنید:", reply_markup=open_kb())


async def main():
    dp.include_router(admin_router)
    await dp.start_polling(Bot(config.BOT_TOKEN))


if __name__ == "__main__":
    asyncio.run(main())
