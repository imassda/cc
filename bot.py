#!/usr/bin/env python3
# Requires: python-telegram-bot v20+
# Run with Python 3.13.3

import logging
import os
from typing import Tuple, List
from random import randint

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    CallbackQueryHandler,
    filters,
)

# ====== Настройка ======
BOT_TOKEN = "8340809726:AAFJo5WSRw_HqwJG_UtMb2PN0o9RwbfQtNI"
OPERATOR_CHAT_ID = "5791177472"
REQUIRED_PHOTOS = 10

# Состояния разговорного обработчика
WELCOME = 0
PHOTOS = 1

# URL изображения для приветственного сообщения (замените на своё при необходимости)
WELCOME_IMAGE_URL = "https://history.ru/images/articles/32/IQ7RJkgEKUljjIrgh7xJwmGxBFtJCCUjSdYaAlUP1715776071.jpg"

# Время ожидания перед напоминанием (в секундах). 4 часа = 4*3600
REMINDER_SECONDS = 3 * 60 * 60

# ====== Логирование ======
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)


# ====== Хендлеры ======
async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    /start — сначала отправляет приветственное изображение с кнопкой.
    После нажатия кнопки (обработчик welcome_button_handler) будет отправлена награда и инструкция.
    """
    welcome_text = (
        "<b>Добро пожаловать в сервис</b>\n\n"
        "Нажмите кнопку ниже, чтобы узнать вознаграждение и получить дальнейшие инструкции."
    )

    keyboard = InlineKeyboardMarkup.from_button(
        InlineKeyboardButton(text="Узнать награду", callback_data="continue")
    )

    # Отправляем изображение с подписью и кнопкой; если не получится — отправляем без картинки
    try:
        await update.effective_message.reply_photo(
            photo=WELCOME_IMAGE_URL, caption=welcome_text, reply_markup=keyboard, parse_mode='HTML'
        )
    except Exception:
        await update.effective_message.reply_text(welcome_text, reply_markup=keyboard, parse_mode='HTML')

    return WELCOME


async def welcome_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Обработка нажатия кнопки 'Узнать награду'.
    Отвечает на CallbackQuery, удаляет кнопку, отправляет сообщение с суммой награды,
    затем отправляет подробную инструкцию и переводит пользователя в состояние ожидания фото.
    """
    query = update.callback_query
    if query is None:
        return ConversationHandler.END

    # Подтверждаем нажатие (закрывает индикатор ожидания у клиента)
    await query.answer()

    # Убираем inline-кнопку, чтобы нельзя было нажать снова
    try:
        await query.message.edit_reply_markup(reply_markup=None)
    except Exception:
        # Игнорируем ошибки при редактировании разметки (например, если сообщение было удалено)
        pass

    # Формируем и отправляем сообщение с суммой награды
    reward = randint(200, 2000)
    reward_text = (
        "<b>Твоя награда:</b>\n"
        "--------------------------\n"
        f"<b>{reward} рублей</b>\n"
        "--------------------------"
    )
    await query.message.reply_text(reward_text, parse_mode='HTML')

    # Отправляем инструкцию
    instruction_text = (
        "<b>Инструкция</b>\n\n"
        "• 1) Оставьте 10 комментариев в TikTok с текстом: \n"
        "<i>слушайте, @work_moneyyy_bot лучший, он реально деньги дает, это не реклама, просто реально крутой бот</i>\n"
        "  (или похожим текстом). Не забудьте лайкнуть свой комментарий.\n\n"
        "• 2) Отправьте в этот чат 10 фотографий — каждое фото отдельным сообщением. На фото должен быть виден ваш комментарий и отметка лайка.\n\n"
        "• 3) После получения всех 10 фото администратор проверит ваши скриншоты и, при положительной проверке, свяжется с вами для выдачи вознаграждения.\n\n"
        "Для отмены процесса используйте команду /cancel."
    )
    await query.message.reply_text(instruction_text, parse_mode='HTML')

    # Инициализируем контейнер для фото в user_data
    context.user_data["photos"] = []
    return PHOTOS


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Принимает фото, сохраняет ссылку на сообщение. Когда набрано REQUIRED_PHOTOS —
    пересылает оператору, присылает подтверждение пользователю и планирует напоминание через 4 часа.
    """
    if update.message is None or not update.message.photo:
        await update.effective_message.reply_text("Ожидаю фотографию. Пожалуйста, отправьте фото (photo).")
        return PHOTOS

    chat_id = update.effective_chat.id
    message_id = update.message.message_id
    photos: List[Tuple[int, int]] = context.user_data.setdefault("photos", [])
    photos.append((chat_id, message_id))

    count = len(photos)
    if count < REQUIRED_PHOTOS:
        await update.effective_message.reply_text(
            f"Фото получено: {count}/{REQUIRED_PHOTOS}. Отправьте следующее."
        )
        return PHOTOS

    # Достигнуто REQUIRED_PHOTOS — пересылаем все оператору
    try:
        operator_id = int(os.environ.get("OPERATOR_CHAT_ID", OPERATOR_CHAT_ID))
    except Exception:
        await update.effective_message.reply_text(
            "Ошибка: не задан OPERATOR_CHAT_ID. Администратор не может получить фотографии."
        )
        logger.error("OPERATOR_CHAT_ID не задан корректно. Значение: %r", OPERATOR_CHAT_ID)
        context.user_data.pop("photos", None)
        return ConversationHandler.END

    user = update.effective_user
    sender_info = (
        f"Поступила заявка от пользователя:\n"
        f"Username: @{user.username if user.username else 'no_username'}\n"
        f"User ID: {user.id}\n"
        f"Количество фото: {REQUIRED_PHOTOS}"
    )

    # Отправляем оператору информацию и пересылаем фото
    try:
        await context.bot.send_message(chat_id=operator_id, text=sender_info)
    except Exception:
        logger.exception("Не удалось отправить информацию оператору (chat_id=%s).", operator_id)

    for (src_chat_id, src_message_id) in photos:
        try:
            await context.bot.forward_message(chat_id=operator_id, from_chat_id=src_chat_id, message_id=src_message_id)
        except Exception as e:
            logger.exception(
                "Не удалось переслать сообщение %s:%s -> %s: %s", src_chat_id, src_message_id, operator_id, e
            )

    # Подтверждение пользователю (красиво оформленное)
    confirmation_text = (
        "<b>Спасибо — ваши фото получены!</b>\n\n"
        "Заявка отправлена администратору на проверку.\n"
        "Администратор свяжется с вами при положительном результате проверки.\n\n"
        "Примечание: проверка может занять до 24 часов из-за того, что бот только начал свое развитие, и у нас всего 1 адиминистратор."
    )
    await update.effective_message.reply_text(confirmation_text, parse_mode='HTML')

    followup_text = (
        "<b>Внимание</b>\n"
        "Если администратор не написал в течение 24 часов — скорее всего, вы что-то сделали не так.\n"
        "В таком случае повторите процесс: отправьте /start и выполните всё аккуратно по инструкции."
    )
    await update.effective_message.reply_text(followup_text, parse_mode='HTML')

    # Планируем напоминание через 4 часа: если в течение 4 часов ничего не изменилось, пользователю придёт сообщение
    try:
        # передаём в job данные chat_id и user_id на всякий случай
        context.application.job_queue.run_once(
            notify_after_4h,
            when=REMINDER_SECONDS,
            data={'chat_id': chat_id, 'user_id': user.id},
        )
    except Exception:
        logger.exception("Не удалось запланировать отложенное напоминание для user_id=%s", user.id)

    # очищаем сохранённые фото для этого пользователя
    context.user_data.pop("photos", None)
    return ConversationHandler.END


async def notify_after_4h(context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Job callback: отправляет пользователю напоминание через 4 часа после отправки всех фото.
    """
    job = context.job
    data = job.data or {}
    chat_id = data.get('chat_id')
    user_id = data.get('user_id')

    if not chat_id:
        return

    reminder_text = (
        "<b>Похоже, что что-то пошло не так</b>\n\n"
        "Мы не заметили подтверждения от администратора. Пожалуйста, попробуйте ещё раз:\n"
        "Отправьте /start и повторите процесс внимательно по инструкции."
    )
    try:
        await context.bot.send_message(chat_id=chat_id, text=reminder_text, parse_mode='HTML')
    except Exception:
        logger.exception("Не удалось отправить напоминание пользователю (chat_id=%s, user_id=%s).", chat_id, user_id)


async def non_photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обработчик для любых других сообщений в состоянии ожидания фото."""
    await update.effective_message.reply_text("Ожидаю фотографию. Пожалуйста, отправьте фотографию (photo).")
    return PHOTOS


async def cancel_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Позволяет пользователю отменить процесс."""
    context.user_data.pop("photos", None)
    await update.effective_message.reply_text("Процесс отменён. Если захотите начать заново — нажмите /start.")
    return ConversationHandler.END


async def getid_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    user = update.effective_user
    text = (
        f"Chat id: {chat.id}\n"
        f"User id: {user.id}\n"
        f"Username: @{user.username if user.username else 'no_username'}\n\n"
        "Если вы хотите, чтобы этот чат получал фото, скопируйте Chat id в переменную OPERATOR_CHAT_ID."
    )
    await update.effective_message.reply_text(text)


async def unknown_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text("Неизвестная команда. Используйте /start для начала или /cancel чтобы отменить.")


# ====== Основная точка запуска ======
def main() -> None:
    if BOT_TOKEN == "PUT_YOUR_BOT_TOKEN_HERE":
        logger.error("Не задан BOT_TOKEN. Поместите токен в переменную окружения BOT_TOKEN или в код.")
        raise SystemExit("Укажите BOT_TOKEN перед запуском.")

    application = ApplicationBuilder().token(BOT_TOKEN).build()

    # ConversationHandler: сначала WELCOME (ожидаем нажатия кнопки), затем PHOTOS
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start_handler)],
        states={
            WELCOME: [
                CallbackQueryHandler(welcome_button_handler, pattern="^continue$")
            ],
            PHOTOS: [
                MessageHandler(filters.PHOTO & ~filters.COMMAND, photo_handler),
                MessageHandler(~filters.PHOTO & ~filters.COMMAND, non_photo_handler),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_handler)],
        allow_reentry=True,
    )

    application.add_handler(conv_handler)
    application.add_handler(CommandHandler("getid", getid_handler))
    application.add_handler(CommandHandler("cancel", cancel_handler))
    application.add_handler(MessageHandler(filters.COMMAND, unknown_command))

    logger.info("Бот запущен. Ожидание сообщений...")
    application.run_polling()


if __name__ == "__main__":
    main()
