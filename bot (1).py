import sqlite3
import os
import asyncio
from datetime import datetime, timedelta

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import TelegramError
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)

TOKEN = os.getenv("TOKEN")

ADMIN_ID = 7827848028
CHANNEL_ID = -1003865247708


db = sqlite3.connect("users.db", check_same_thread=False)
cursor = db.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users(
user_id INTEGER PRIMARY KEY,
expire_date TEXT
)
""")

db.commit()


def add_user(user_id):
    expire = datetime.now() + timedelta(days=30)

    cursor.execute(
        "INSERT OR REPLACE INTO users VALUES (?,?)",
        (user_id, expire.isoformat())
    )

    db.commit()


def get_user(user_id):

    cursor.execute(
        "SELECT expire_date FROM users WHERE user_id=?",
        (user_id,)
    )

    return cursor.fetchone()


def get_users():

    cursor.execute("SELECT * FROM users")

    return cursor.fetchall()


def remove_user(user_id):

    cursor.execute(
        "DELETE FROM users WHERE user_id=?",
        (user_id,)
    )

    db.commit()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.message.from_user
    data = get_user(user.id)

    if data:

        expire = datetime.fromisoformat(data[0])

        if datetime.now() < expire:

            await update.message.reply_text(
                f"У вас уже есть подписка до {expire.date()}"
            )
            return

    keyboard = [
        [InlineKeyboardButton("Оплатить", callback_data="pay")],
        [InlineKeyboardButton("Отправить чек", callback_data="check")]
    ]

    await update.message.reply_text(
        "Подписка на канал 30 дней\n\nЦена: 1000₽",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):

    query = update.callback_query
    await query.answer()

    if query.data == "pay":

        await query.message.reply_text(
            "Реквизиты для оплаты:\n\n"
            "СБП: +79999999999\n\n"
            "После оплаты отправьте чек"
        )

    if query.data == "check":

        await query.message.reply_text(
            "Отправьте фото чека"
        )


async def receive_check(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.message.from_user
    file_id = update.message.photo[-1].file_id

    keyboard = [[
        InlineKeyboardButton(
            "Одобрить",
            callback_data=f"approve_{user.id}"
        ),
        InlineKeyboardButton(
            "Отклонить",
            callback_data=f"reject_{user.id}"
        )
    ]]

    await context.bot.send_photo(
        ADMIN_ID,
        file_id,
        caption=f"Чек от @{user.username}\nID:{user.id}",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

    await update.message.reply_text("Чек отправлен администратору")


async def admin_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):

    query = update.callback_query
    await query.answer()

    data = query.data
    user_id = int(data.split("_")[1])

    if "approve" in data:

        invite = await context.bot.create_chat_invite_link(
            CHANNEL_ID,
            member_limit=1,
            expire_date=datetime.now() + timedelta(minutes=5)
        )

        add_user(user_id)

        await context.bot.send_message(
            user_id,
            f"Оплата подтверждена\n\n"
            f"Ссылка на канал (действует 5 минут):\n{invite.invite_link}"
        )

        await query.message.edit_caption("Чек одобрен")

    if "reject" in data:

        await context.bot.send_message(
            user_id,
            "Чек отклонён\nОтправьте правильный чек"
        )

        await query.message.edit_caption("Чек отклонён")


async def check_expire(context: ContextTypes.DEFAULT_TYPE):

    users = get_users()

    for user_id, expire in users:

        expire_date = datetime.fromisoformat(expire)
        if datetime.now() > expire_date:

            try:

                await context.bot.ban_chat_member(
                    CHANNEL_ID,
                    user_id
                )

                await context.bot.unban_chat_member(
                    CHANNEL_ID,
                    user_id
                )

                print(f"user {user_id} removed")

            except TelegramError as e:

                print(f"error removing {user_id}: {e}")

            remove_user(user_id)


async def users(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if update.message.from_user.id != ADMIN_ID:
        return

    users = get_users()

    await update.message.reply_text(
        f"Активных пользователей: {len(users)}"
    )


async def id(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_text(
        f"Ваш ID: {update.message.from_user.id}"
    )


async def main():

    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("users", users))
    app.add_handler(CommandHandler("id", id))

    app.add_handler(
        CallbackQueryHandler(buttons, pattern="pay|check")
    )

    app.add_handler(
        CallbackQueryHandler(admin_buttons, pattern="approve_|reject_")
    )

    app.add_handler(
        MessageHandler(filters.PHOTO, receive_check)
    )

    app.job_queue.run_repeating(check_expire, interval=3600)

    print("Bot started")

    await app.run_polling()


if __name__ == "main":
    asyncio.run(main())