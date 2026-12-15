
import os
import sqlite3
import asyncio
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton
)

# =================================
# CONFIG
# =================================

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

DB = "starmarket.db"
dp = Dispatcher()

# =================================
# DATABASE
# =================================

db = sqlite3.connect(DB)
db.row_factory = sqlite3.Row

db.executescript("""
CREATE TABLE IF NOT EXISTS users (
    uid INTEGER PRIMARY KEY,
    created TEXT
);

CREATE TABLE IF NOT EXISTS stock (
    id INTEGER PRIMARY KEY,
    total INTEGER DEFAULT 0,
    reserved INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid INTEGER,
    amount INTEGER,
    status TEXT,
    created TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

INSERT OR IGNORE INTO stock(id,total,reserved)
VALUES (1,0,0);

INSERT OR IGNORE INTO settings(key,value)
VALUES ('price','0');
""")
db.commit()


def is_admin(uid):
    return ADMIN_ID != 0 and uid == ADMIN_ID


def get_user(uid):
    db.execute(
        "INSERT OR IGNORE INTO users(uid,created) VALUES (?,?)",
        (uid, datetime.now().isoformat())
    )
    db.commit()


def get_stock():
    row = db.execute(
        "SELECT * FROM stock WHERE id=1"
    ).fetchone()

    available = row["total"] - row["reserved"]

    return row["total"], row["reserved"], available


def get_price():
    row = db.execute(
        "SELECT value FROM settings WHERE key='price'"
    ).fetchone()
    return float(row["value"])


def main_menu(uid):
    buttons = [
        [InlineKeyboardButton(
            text="⭐ Каталог",
            callback_data="catalog"
        )],
        [InlineKeyboardButton(
            text="📦 Мои заявки",
            callback_data="history"
        )],
        [InlineKeyboardButton(
            text="🏪 Склад магазина",
            callback_data="stock"
        )],
        [InlineKeyboardButton(
            text="💬 Поддержка",
            callback_data="support"
        )]
    ]

    if is_admin(uid):
        buttons.append([
            InlineKeyboardButton(
                text="👑 Админ-панель",
                callback_data="admin"
            )
        ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def back():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="⬅️ Главное меню",
            callback_data="home"
        )]
    ])


# =================================
# START
# =================================

@dp.message(Command("start"))
async def start(message: Message):
    get_user(message.from_user.id)

    await message.answer(
        "⭐ STAR MARKET\n\n"
        "Добро пожаловать!\n\n"
        "Здесь можно посмотреть каталог "
        "и оформить заявку.\n\n"
        "Выбери раздел:",
        reply_markup=main_menu(message.from_user.id)
    )


@dp.message(Command("myid"))
async def myid(message: Message):
    await message.answer(
        f"Твой Telegram ID: {message.from_user.id}"
    )


# =================================
# HOME
# =================================

@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.message.edit_text(
        "⭐ STAR MARKET\n\nГлавное меню:",
        reply_markup=main_menu(call.from_user.id)
    )
    await call.answer()


# =================================
# STOCK DISPLAY
# =================================

@dp.callback_query(F.data == "stock")
async def stock_page(call: CallbackQuery):
    total, reserved, available = get_stock()

    await call.message.edit_text(
        "🏪 СКЛАД STAR MARKET\n\n"
        f"Всего на учёте: {total} ⭐\n"
        f"Зарезервировано: {reserved} ⭐\n"
        f"Доступно для заявок: {available} ⭐\n\n"
        "Это учётный остаток магазина, "
        "а не баланс Telegram.",
        reply_markup=back()
    )
    await call.answer()


# =================================
# CATALOG
# =================================

@dp.callback_query(F.data == "catalog")
async def catalog(call: CallbackQuery):
    total, reserved, available = get_stock()
    price = get_price()

    buttons = []

    for amount in [50, 100, 250, 500]:
        if available >= amount:
            buttons.append([
                InlineKeyboardButton(
                    text=f"⭐ {amount}",
                    callback_data=f"order:{amount}"
                )
            ])

    buttons.append([
        InlineKeyboardButton(
            text="⬅️ Назад",
            callback_data="home"
        )
    ])

    if available == 0:
        text = (
            "⭐ КАТАЛОГ\n\n"
            "Сейчас товара нет в наличии.\n"
            "Попробуй зайти позже."
        )
    else:
        text = (
            "⭐ КАТАЛОГ\n\n"
            f"Доступный учётный остаток: {available} ⭐\n"
            f"Информационная цена: {price} ₽ за Star\n\n"
            "Выбери количество для заявки.\n"
            "Оплата и передача Stars здесь не выполняются."
        )

    await call.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=buttons
        )
    )
    await call.answer()


# =================================
# CREATE ORDER / RESERVE STOCK
# =================================

@dp.callback_query(F.data.startswith("order:"))
async def create_order(call: CallbackQuery, bot: Bot):
    try:
        amount = int(call.data.split(":")[1])
    except ValueError:
        await call.answer("Некорректное количество.")
        return

    if amount not in [50, 100, 250, 500]:
        await call.answer("Недопустимый пакет.")
        return

    uid = call.from_user.id
    get_user(uid)

    db.execute("BEGIN IMMEDIATE")

    row = db.execute(
        "SELECT * FROM stock WHERE id=1"
    ).fetchone()

    available = row["total"] - row["reserved"]

    if available < amount:
        db.rollback()
        await call.answer(
            "Недостаточно остатка!",
            show_alert=True
        )
        return

    cur = db.execute("""
        INSERT INTO orders(uid,amount,status,created)
        VALUES(?,?,?,?)
    """, (
        uid,
        amount,
        "reserved",
        datetime.now().strftime("%d.%m.%Y %H:%M")
    ))

    order_id = cur.lastrowid

    db.execute("""
        UPDATE stock
        SET reserved=reserved+?
        WHERE id=1
    """, (amount,))

    db.commit()

    await call.message.edit_text(
        f"📦 ЗАЯВКА №{order_id}\n\n"
        f"Количество: {amount} ⭐\n"
        "Статус: ожидает администратора.\n\n"
        "Количество зарезервировано "
        "в учётном складе.\n"
        "Это ещё не означает оплату "
        "или передачу Telegram Stars.",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(
                    text="Отменить заявку",
                    callback_data=f"cancel:{order_id}"
                )],
                [InlineKeyboardButton(
                    text="⬅️ Главное меню",
                    callback_data="home"
                )]
            ]
        )
    )

    if ADMIN_ID:
        try:
            await bot.send_message(
                ADMIN_ID,
                f"📦 НОВАЯ ЗАЯВКА №{order_id}\n\n"
                f"Пользователь: {uid}\n"
                f"Количество: {amount} ⭐\n"
                "Статус: резерв",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="✅ Завершить учёт",
                                callback_data=f"done:{order_id}"
                            ),
                            InlineKeyboardButton(
                                text="❌ Отклонить",
                                callback_data=f"reject:{order_id}"
                            )
                        ]
                    ]
                )
            )
        except Exception:
            pass

    await call.answer("Заявка создана!")


# =================================
# CANCEL ORDER
# =================================

@dp.callback_query(F.data.startswith("cancel:"))
async def cancel_order(call: CallbackQuery):
    order_id = int(call.data.split(":")[1])

    db.execute("BEGIN IMMEDIATE")

    order = db.execute(
        "SELECT * FROM orders WHERE id=?",
        (order_id,)
    ).fetchone()

    if (
        not order
        or order["uid"] != call.from_user.id
        or order["status"] != "reserved"
    ):
        db.rollback()
        await call.answer(
            "Заявку нельзя отменить.",
            show_alert=True
        )
        return

    db.execute(
        "UPDATE orders SET status='cancelled' WHERE id=?",
        (order_id,)
    )

    db.execute("""
        UPDATE stock SET reserved=reserved-?
        WHERE id=1
    """, (order["amount"],))

    db.commit()

    await call.message.edit_text(
        f"Заявка №{order_id} отменена.\n"
        "Резерв освобождён.",
        reply_markup=back()
    )
    await call.answer()


# =================================
# ORDER HISTORY
# =================================

@dp.callback_query(F.data == "history")
async def history(call: CallbackQuery):
    rows = db.execute("""
        SELECT * FROM orders
        WHERE uid=?
        ORDER BY id DESC LIMIT 10
    """, (call.from_user.id,)).fetchall()

    if not rows:
        text = "📦 У тебя пока нет заявок."
    else:
        text = "📦 МОИ ЗАЯВКИ\n\n"

        for row in rows:
            text += (
                f"№{row['id']}\n"
                f"Количество: {row['amount']} ⭐\n"
                f"Статус: {row['status']}\n"
                f"Дата: {row['created']}\n\n"
            )

    await call.message.edit_text(
        text,
        reply_markup=back()
    )
    await call.answer()


# =================================
# SUPPORT
# =================================

@dp.callback_query(F.data == "support")
async def support(call: CallbackQuery):
    await call.message.edit_text(
        "💬 ПОДДЕРЖКА\n\n"
        "По вопросам обращайся к администратору.",
        reply_markup=back()
    )
    await call.answer()


# =================================
# ADMIN PANEL
# =================================

@dp.callback_query(F.data == "admin")
async def admin_panel(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа!", show_alert=True)
        return

    total, reserved, available = get_stock()

    await call.message.edit_text(
        "👑 STAR MARKET — ADMIN\n\n"
        f"Всего на учёте: {total} ⭐\n"
        f"В резерве: {reserved} ⭐\n"
        f"Доступно: {available} ⭐\n"
        f"Цена для отображения: {get_price()} ₽\n\n"
        "КОМАНДЫ:\n"
        "/stockadd 1000 — пополнить учётный склад\n"
        "/stockremove 100 — убрать остаток\n"
        "/setprice 1.5 — изменить отображаемую цену\n"
        "/orders — ожидающие заявки\n"
        "/stats — статистика",
        reply_markup=back()
    )
    await call.answer()


# =================================
# ADMIN: ADD STOCK
# =================================

@dp.message(Command("stockadd"))
async def stock_add(message: Message):
    if not is_admin(message.from_user.id):
        return

    try:
        amount = int(message.text.split()[1])

        if not 1 <= amount <= 1000000:
            raise ValueError

        db.execute("""
            UPDATE stock SET total=total+?
            WHERE id=1
        """, (amount,))
        db.commit()

        total, reserved, available = get_stock()

        await message.answer(
            f"✅ Учётный остаток увеличен на {amount} ⭐\n\n"
            f"Всего: {total}\n"
            f"Резерв: {reserved}\n"
            f"Доступно: {available}"
        )

    except (ValueError, IndexError):
        await message.answer(
            "Пример: /stockadd 1000"
        )


# =================================
# ADMIN: REMOVE STOCK
# =================================

@dp.message(Command("stockremove"))
async def stock_remove(message: Message):
    if not is_admin(message.from_user.id):
        return

    try:
        amount = int(message.text.split()[1])

        if not 1 <= amount <= 1000000:
            raise ValueError

        db.execute("BEGIN IMMEDIATE")

        row = db.execute(
            "SELECT * FROM stock WHERE id=1"
        ).fetchone()

        available = row["total"] - row["reserved"]

        if amount > available:
            db.rollback()
            await message.answer(
                "Нельзя убрать больше доступного остатка."
            )
            return

        db.execute("""
            UPDATE stock SET total=total-?
            WHERE id=1
        """, (amount,))

        db.commit()

        total, reserved, available = get_stock()

        await message.answer(
            f"Остаток уменьшен на {amount} ⭐\n\n"
            f"Всего: {total}\n"
            f"Резерв: {reserved}\n"
            f"Доступно: {available}"
        )

    except (ValueError, IndexError):
        await message.answer(
            "Пример: /stockremove 100"
        )


# =================================
# ADMIN: PRICE
# =================================

@dp.message(Command("setprice"))
async def set_price(message: Message):
    if not is_admin(message.from_user.id):
        return

    try:
        price = float(message.text.split()[1])

        if not 0 <= price <= 100000:
            raise ValueError

        db.execute("""
            UPDATE settings SET value=?
            WHERE key='price'
        """, (str(price),))

        db.commit()

        await message.answer(
            f"✅ Информационная цена установлена: {price} ₽"
        )

    except (ValueError, IndexError):
        await message.answer(
            "Пример: /setprice 1.5"
        )


# =================================
# ADMIN: FINISH ORDER
# =================================

@dp.callback_query(F.data.startswith("done:"))
async def finish_order(call: CallbackQuery, bot: Bot):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа!", show_alert=True)
        return

    order_id = int(call.data.split(":")[1])

    db.execute("BEGIN IMMEDIATE")

    order = db.execute(
        "SELECT * FROM orders WHERE id=?",
        (order_id,)
    ).fetchone()

    if not order or order["status"] != "reserved":
        db.rollback()
        await call.answer("Заявка уже обработана!")
        return

    db.execute("""
        UPDATE orders SET status='completed'
        WHERE id=?
    """, (order_id,))

    db.execute("""
        UPDATE stock
        SET total=total-?, reserved=reserved-?
        WHERE id=1
    """, (order["amount"], order["amount"]))

    db.commit()

    await bot.send_message(
        order["uid"],
        f"Заявка №{order_id} закрыта в учётной системе.\n"
        "Это не подтверждает передачу Telegram Stars."
    )

    await call.message.edit_text(
        f"Заявка №{order_id} закрыта.\n"
        "Учётный остаток списан."
    )

    await call.answer()


# =================================
# ADMIN: REJECT ORDER
# =================================

@dp.callback_query(F.data.startswith("reject:"))
async def reject_order(call: CallbackQuery, bot: Bot):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа!", show_alert=True)
        return

    order_id = int(call.data.split(":")[1])

    db.execute("BEGIN IMMEDIATE")

    order = db.execute(
        "SELECT * FROM orders WHERE id=?",
        (order_id,)
    ).fetchone()

    if not order or order["status"] != "reserved":
        db.rollback()
        await call.answer("Заявка уже обработана!")
        return

    db.execute("""
        UPDATE orders SET status='rejected'
        WHERE id=?
    """, (order_id,))

    db.execute("""
        UPDATE stock SET reserved=reserved-?
        WHERE id=1
    """, (order["amount"],))

    db.commit()

    await bot.send_message(
        order["uid"],
        f"Заявка №{order_id} отклонена.\n"
        "Резерв освобождён."
    )

    await call.message.edit_text(
        f"Заявка №{order_id} отклонена."
    )

    await call.answer()


# =================================
# ADMIN: ORDERS
# =================================

@dp.message(Command("orders"))
async def admin_orders(message: Message):
    if not is_admin(message.from_user.id):
        return

    rows = db.execute("""
        SELECT * FROM orders
        WHERE status='reserved'
        ORDER BY id DESC LIMIT 20
    """).fetchall()

    if not rows:
        await message.answer("Ожидающих заявок нет.")
        return

    text = "📦 ОЖИДАЮЩИЕ ЗАЯВКИ\n\n"

    for row in rows:
        text += (
            f"№{row['id']}\n"
            f"Пользователь: {row['uid']}\n"
            f"Количество: {row['amount']} ⭐\n\n"
        )

    await message.answer(text)


# =================================
# ADMIN: STATISTICS
# =================================

@dp.message(Command("stats"))
async def stats(message: Message):
    if not is_admin(message.from_user.id):
        return

    total, reserved, available = get_stock()

    users_count = db.execute(
        "SELECT COUNT(*) AS n FROM users"
    ).fetchone()["n"]

    orders_count = db.execute(
        "SELECT COUNT(*) AS n FROM orders"
    ).fetchone()["n"]

    completed = db.execute(
        "SELECT COUNT(*) AS n FROM orders "
        "WHERE status='completed'"
    ).fetchone()["n"]

    await message.answer(
        "📊 СТАТИСТИКА STAR MARKET\n\n"
        f"Пользователей: {users_count}\n"
        f"Всего заявок: {orders_count}\n"
        f"Закрыто заявок: {completed}\n\n"
        f"Остаток: {total} ⭐\n"
        f"Резерв: {reserved} ⭐\n"
        f"Доступно: {available} ⭐"
    )


# =================================
# RUN
# =================================

async def main():
    if not TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN")

    if ADMIN_ID == 0:
        raise RuntimeError("Не задан ADMIN_ID")

    bot = Bot(token=TOKEN)

    print("STAR MARKET запущен!")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

