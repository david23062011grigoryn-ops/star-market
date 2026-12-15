
import os
import sqlite3
import asyncio
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton
)

TOKEN = os.getenv("9203948733:AAGP9PweysRSrC9mItY3RPMMuZrT7AUP0U0")
ADMIN_ID = int(os.getenv("5593098659", "0"))

if not TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()

DB = "starmarket.db"
PACKAGES = [50, 100, 250, 500]


def connect():
    return sqlite3.connect(DB)


def init_db():
    with connect() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS stock (
            amount INTEGER PRIMARY KEY,
            quantity INTEGER NOT NULL DEFAULT 0
        )
        """)
        db.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
        )
        """)
        for amount in PACKAGES:
            db.execute(
                "INSERT OR IGNORE INTO stock VALUES (?, 0)",
                (amount,)
            )


def is_admin(user_id):
    return ADMIN_ID != 0 and user_id == ADMIN_ID


def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="⭐ Каталог Stars",
            callback_data="catalog"
        )],
        [InlineKeyboardButton(
            text="📦 Остатки",
            callback_data="stock"
        )],
        [InlineKeyboardButton(
            text="📋 Мои заявки",
            callback_data="orders"
        )]
    ])


def catalog_menu():
    buttons = []
    with connect() as db:
        for amount in PACKAGES:
            row = db.execute(
                "SELECT quantity FROM stock WHERE amount=?",
                (amount,)
            ).fetchone()
            quantity = row[0] if row else 0
            buttons.append([
                InlineKeyboardButton(
                    text=f"{amount} Stars — доступно: {quantity}",
                    callback_data=f"buy:{amount}"
                )
            ])

    buttons.append([
        InlineKeyboardButton(
            text="⬅️ Назад",
            callback_data="home"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "⭐ STAR MARKET\n\n"
        "Демонстрационный каталог и учёт заявок.\n"
        "Здесь нет реальной оплаты или передачи Stars.",
        reply_markup=main_menu()
    )


@dp.message(Command("myid"))
async def myid(message: Message):
    await message.answer(f"Твой Telegram ID: {message.from_user.id}")


@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.message.edit_text(
        "⭐ STAR MARKET — главное меню",
        reply_markup=main_menu()
    )
    await call.answer()


@dp.callback_query(F.data == "catalog")
async def catalog(call: CallbackQuery):
    await call.message.edit_text(
        "⭐ Выбери демонстрационный пакет:",
        reply_markup=catalog_menu()
    )
    await call.answer()


@dp.callback_query(F.data == "stock")
async def stock(call: CallbackQuery):
    text = "📦 Виртуальный склад:\n\n"
    with connect() as db:
        for amount in PACKAGES:
            row = db.execute(
                "SELECT quantity FROM stock WHERE amount=?",
                (amount,)
            ).fetchone()
            text += f"⭐ {amount}: {row[0]} шт.\n"

    await call.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data="home"
            )]
        ])
    )
    await call.answer()


@dp.callback_query(F.data.startswith("buy:"))
async def buy(call: CallbackQuery):
    amount = int(call.data.split(":")[1])

    if amount not in PACKAGES:
        await call.answer("Неизвестный пакет", show_alert=True)
        return

    with connect() as db:
        row = db.execute(
            "SELECT quantity FROM stock WHERE amount=?",
            (amount,)
        ).fetchone()

        if not row or row[0] <= 0:
            await call.answer(
                "Сейчас нет доступных единиц",
                show_alert=True
            )
            return

        db.execute(
            "UPDATE stock SET quantity=quantity-1 WHERE amount=?",
            (amount,)
        )

        cursor = db.execute(
            "INSERT INTO orders (user_id, amount) VALUES (?, ?)",
            (call.from_user.id, amount)
        )
        order_id = cursor.lastrowid

    await call.message.answer(
        f"✅ Демонстрационная заявка №{order_id} создана.\n"
        f"Пакет: {amount} Stars.\n"
        "Это не оплата и не заказ на реальную передачу Stars."
    )

    if ADMIN_ID:
        await bot.send_message(
            ADMIN_ID,
            f"Новая тестовая заявка №{order_id}\n"
            f"Пользователь: {call.from_user.id}\n"
            f"Пакет: {amount} Stars"
        )

    await call.answer("Заявка создана")


@dp.callback_query(F.data == "orders")
async def orders(call: CallbackQuery):
    with connect() as db:
        rows = db.execute(
            "SELECT id, amount, status FROM orders "
            "WHERE user_id=? ORDER BY id DESC LIMIT 10",
            (call.from_user.id,)
        ).fetchall()

    if not rows:
        text = "У тебя пока нет заявок."
    else:
        text = "📋 Твои последние заявки:\n\n"
        for order_id, amount, status in rows:
            text += (
                f"№{order_id} — {amount} Stars — {status}\n"
            )

    await call.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data="home"
            )]
        ])
    )
    await call.answer()


@dp.message(Command("stockadd"))
async def stockadd(message: Message):
    if not is_admin(message.from_user.id):
        return

    parts = message.text.split()
    if len(parts) != 3:
        await message.answer(
            "Формат: /stockadd 100 5"
        )
        return

    try:
        amount, quantity = map(int, parts[1:])
    except ValueError:
        await message.answer("Нужны целые числа.")
        return

    if amount not in PACKAGES or quantity <= 0:
        await message.answer("Проверь пакет и количество.")
        return

    with connect() as db:
        db.execute(
            "UPDATE stock SET quantity=quantity+? WHERE amount=?",
            (quantity, amount)
        )

    await message.answer(
        f"Добавлено {quantity} виртуальных единиц пакета {amount}."
    )


@dp.message(Command("stockremove"))
async def stockremove(message: Message):
    if not is_admin(message.from_user.id):
        return

    parts = message.text.split()
    if len(parts) != 3:
        await message.answer(
            "Формат: /stockremove 100 2"
        )
        return

    try:
        amount, quantity = map(int, parts[1:])
    except ValueError:
        await message.answer("Нужны целые числа.")
        return

    if amount not in PACKAGES or quantity <= 0:
        await message.answer("Проверь пакет и количество.")
        return

    with connect() as db:
        row = db.execute(
            "SELECT quantity FROM stock WHERE amount=?",
            (amount,)
        ).fetchone()

        if not row or row[0] < quantity:
            await message.answer("Недостаточно единиц на складе.")
            return

        db.execute(
            "UPDATE stock SET quantity=quantity-? WHERE amount=?",
            (quantity, amount)
        )

    await message.answer("Виртуальный остаток обновлён.")


@dp.message(Command("orders"))
async def admin_orders(message: Message):
    if not is_admin(message.from_user.id):
        return

    with connect() as db:
        rows = db.execute(
            "SELECT id, user_id, amount, status "
            "FROM orders ORDER BY id DESC LIMIT 20"
        ).fetchall()

    if not rows:
        await message.answer("Заявок пока нет.")
        return

    text = "📋 Последние заявки:\n\n"
    for order_id, user_id, amount, status in rows:
        text += (
            f"№{order_id} | {user_id} | "
            f"{amount} Stars | {status}\n"
        )

    await message.answer(text)


@dp.message(Command("closeorder"))
async def close_order(message: Message):
    if not is_admin(message.from_user.id):
        return

    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Формат: /closeorder 12")
        return

    order_id = int(parts[1])

    with connect() as db:
        row = db.execute(
            "SELECT status FROM orders WHERE id=?",
            (order_id,)
        ).fetchone()

        if not row or row[0] != "pending":
            await message.answer("Заявка не найдена или уже закрыта.")
            return

        db.execute(
            "UPDATE orders SET status='closed' WHERE id=?",
            (order_id,)
        )

    await message.answer(
        f"Тестовая заявка №{order_id} закрыта. "
        "Реальная передача Stars не выполнялась."
    )


@dp.message(Command("stats"))
async def stats(message: Message):
    if not is_admin(message.from_user.id):
        return

    with connect() as db:
        total = db.execute(
            "SELECT COUNT(*) FROM orders"
        ).fetchone()[0]

        pending = db.execute(
            "SELECT COUNT(*) FROM orders WHERE status='pending'"
        ).fetchone()[0]

    await message.answer(
        f"📊 Статистика\n"
        f"Всего заявок: {total}\n"
        f"Открытых заявок: {pending}"
    )


async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
