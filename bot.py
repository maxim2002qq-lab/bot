import asyncio
import logging
import aiosqlite
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message, KeyboardButton, ReplyKeyboardMarkup
)
from aiogram.filters import Command
from aiogram.enums import ParseMode
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

import os
TOKEN = os.getenv("TOKEN")ADMIN_IDS = [123456789]

bot = Bot(token=TOKEN, parse_mode=ParseMode.HTML)
dp = Dispatcher(storage=MemoryStorage())

# ---------- СТАНИ ----------
class AttendanceState(StatesGroup):
    waiting_for_photo = State()
    waiting_for_location = State()

# ---------- КНОПКИ ----------
def employee_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📍 Записатися")],
            [KeyboardButton(text="📍 Виписатися")]
        ],
        resize_keyboard=True
    )

def admin_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📍 Записатися")],
            [KeyboardButton(text="📍 Виписатися")],
            [KeyboardButton(text="📊 Звіт")]
        ],
        resize_keyboard=True
    )

def location_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📍 Надіслати геолокацію", request_location=True)]
        ],
        resize_keyboard=True
    )

# ---------- БАЗА ----------
async def init_db():
    async with aiosqlite.connect("attendance.db") as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                name TEXT,
                action TEXT,
                photo_id TEXT,
                latitude REAL,
                longitude REAL,
                time TEXT
            )
        """)
        await db.commit()

# ---------- START ----------
@dp.message(Command("start"))
async def start_handler(message: Message):
    if message.from_user.id in ADMIN_IDS:
        await message.answer("Вітаю, Адміністратор!", reply_markup=admin_keyboard())
    else:
        await message.answer("Вітаю!", reply_markup=employee_keyboard())

# ---------- ПОЧАТОК ВІДМІТКИ ----------
@dp.message(F.text.in_(["📍 Записатися", "📍 Виписатися"]))
async def start_attendance(message: Message, state: FSMContext):
    action = "Записався" if "Записатися" in message.text else "Виписався"
    await state.update_data(action=action)
    await message.answer("📸 Надішліть фото:", reply_markup=None)
    await state.set_state(AttendanceState.waiting_for_photo)

# ---------- ОТРИМАННЯ ФОТО ----------
@dp.message(AttendanceState.waiting_for_photo, F.photo)
async def get_photo(message: Message, state: FSMContext):
    photo_id = message.photo[-1].file_id
    await state.update_data(photo_id=photo_id)
    await message.answer("📍 Тепер надішліть геолокацію:", reply_markup=location_keyboard())
    await state.set_state(AttendanceState.waiting_for_location)

# ---------- ОТРИМАННЯ ЛОКАЦІЇ ----------
@dp.message(AttendanceState.waiting_for_location, F.location)
async def get_location(message: Message, state: FSMContext):
    data = await state.get_data()
    user = message.from_user
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    async with aiosqlite.connect("attendance.db") as db:
        await db.execute("""
            INSERT INTO attendance 
            (user_id, name, action, photo_id, latitude, longitude, time)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            user.id,
            user.full_name,
            data["action"],
            data["photo_id"],
            message.location.latitude,
            message.location.longitude,
            now
        ))
        await db.commit()

    await message.answer(
        f"✅ Ви {data['action']} о {now}",
        reply_markup=admin_keyboard() if user.id in ADMIN_IDS else employee_keyboard()
    )

    # Надіслати адміну
    for admin_id in ADMIN_IDS:
        await bot.send_photo(
            admin_id,
            data["photo_id"],
            caption=(
                f"<b>{user.full_name}</b>\n"
                f"{data['action']}\n"
                f"🕒 {now}"
            )
        )
        await bot.send_location(
            admin_id,
            latitude=message.location.latitude,
            longitude=message.location.longitude
        )

    await state.clear()

# ---------- ЗВІТ ----------
@dp.message(F.text == "📊 Звіт")
async def report_handler(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return

    async with aiosqlite.connect("attendance.db") as db:
        async with db.execute("SELECT name, action, time FROM attendance") as cursor:
            rows = await cursor.fetchall()

    if not rows:
        await message.answer("Немає записів.")
        return

    text = "<b>📊 Звіт:</b>\n\n"
    for row in rows:
        text += f"{row[0]} | {row[1]} | {row[2]}\n"

    await message.answer(text)

# ---------- ЗАПУСК ----------
async def main():
    logging.basicConfig(level=logging.INFO)
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())