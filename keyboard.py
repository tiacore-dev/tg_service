import logging
import os

from aiogram import Bot, F, Router, types
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from dotenv import load_dotenv

import late_notifications
from formatters import format_route_info, format_route_page
from request import get_details, set_late

load_dotenv()

# Настройка логирования
logger = logging.getLogger("telegram_bot")

router_keyboard = Router()


run_chats = os.getenv("ROUTER_CHATS", "").split(",")
logger.info(f"Доступные пользователи: {run_chats}")
# ✅ Отображаем клавиатуру при команде /keyboard


@router_keyboard.message(F.text == "/get_chat_id")
async def get_chat_id(message: types.Message):
    if not message.from_user:
        raise ValueError()
    chat_id = message.chat.id
    await message.answer(f"ID чата: {chat_id}")


@router_keyboard.message(F.text == "/keyboard")
async def show_keyboard(message: types.Message):
    if not message.from_user:
        raise ValueError()
    user_id = message.from_user.id
    if str(user_id) not in run_chats:
        logger.warning(f"Not authorized user trying to get keyboard: {user_id}")
        await message.answer("Перейдите в личные сообщения.")
        return
    logger.info(f"Пользователь {user_id} вызвал клавиатуру")
    await message.answer("Выберите опцию:", reply_markup=get_main_keyboard())


@router_keyboard.message(F.text == "/remove_keyboard")
async def remove_keyboard(message: types.Message):
    if not message.from_user:
        raise ValueError()
    logger.info(f"Пользователь {message.from_user.id} скрыл клавиатуру")
    await message.answer("Клавиатура скрыта!", reply_markup=ReplyKeyboardRemove())


# Создаём клавиатуру


def get_main_keyboard():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Список рейсов на сегодня")],
            [KeyboardButton(text="Список рейсов на вчера")],
        ],
        resize_keyboard=True,  # Уменьшает клавиатуру под размер экрана
        one_time_keyboard=False,  # Оставляет клавиатуру на экране
    )
    return keyboard


def build_city_pagination_keyboard(number, page, total_pages):
    buttons = []

    if page > 0:
        buttons.append(
            InlineKeyboardButton(
                text="⬅️ Назад", callback_data=f"details:{number}:{page - 1}"
            )
        )
    if page < total_pages - 1:
        buttons.append(
            InlineKeyboardButton(
                text="➡️ Вперёд", callback_data=f"details:{number}:{page + 1}"
            )
        )

    return InlineKeyboardMarkup(
        inline_keyboard=[
            buttons,
            [
                InlineKeyboardButton(
                    text="⚠️ Сообщить о задержке", callback_data=f"late:{number}"
                )
            ],
        ]
    )


async def send_routes(user_id, routes, bot: Bot):
    for route in routes:
        number = route["number"]
        text = format_route_info(route)  # откуда name, user, auto
        await bot.send_message(
            user_id,
            text=text,
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="📋 Детали", callback_data=f"details:{number}:0"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="⚠️ Сообщить о задержке", callback_data=f"late:{number}"
                        )
                    ],
                ]
            ),
        )


# Обработчик callback-кнопок


@router_keyboard.callback_query(lambda call: call.data.startswith("details"))
async def handle_details(call: types.CallbackQuery):
    try:
        if not call.data:
            raise ValueError()
        parts = call.data.split(":")
        if len(parts) != 3:
            logger.warning(f"Некорректный callback_data: {call.data}")
            await call.answer("⚠️ Неверный формат", show_alert=True)
            return

        _, number, page = parts
        page = int(page)
        if not isinstance(call.message, types.Message):
            raise TypeError()
        user_id = call.message.chat.id

        logger.info(
            f"[details] Пользователь {user_id} открыл рейс {number}, стр. {page}"
        )

        details = await get_details(number)
        if not details:
            await call.message.edit_text("❌ Манифесты отсутствуют")
            return

        if page < 0 or page >= len(details):
            await call.answer("📄 Страница вне диапазона", show_alert=True)
            return

        current_text = call.message.text or call.message.caption
        text, total_pages, modified = format_route_page(details, page, current_text)
        keyboard = build_city_pagination_keyboard(number, page, total_pages)

        markup_changed = dict(keyboard) != (
            dict(call.message.reply_markup) if call.message.reply_markup else None
        )

        if not modified and not markup_changed:
            await call.answer("🔄 Уже на этой странице")
            return

        await call.message.edit_text(
            text=text, reply_markup=keyboard, parse_mode="Markdown"
        )
        await call.answer()

    except Exception as e:
        logger.error(f"Ошибка при пагинации по городам: {e}")


@router_keyboard.callback_query(lambda call: call.data.startswith("late"))
async def handle_inline_button(call: types.CallbackQuery):
    if not call.data or not isinstance(call.message, types.Message):
        await call.answer("⚠️ Неверный формат", show_alert=True)
        return
    user_id = call.message.chat.id
    action, number = call.data.split(":")  # Убрали text из callback_data
    logger.info(
        f"Получен запрос от пользователя {user_id} для номера {number} с действием {action}."
    )
    try:
        await call.message.edit_text(
            text=f"⚠️ Вы уверены, что хотите сообщить о задержке рейса {number}?",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="✅ Да", callback_data=f"yes:{number}")],
                    [InlineKeyboardButton(text="❌ Нет", callback_data=f"no:{number}")],
                ]
            ),
        )
        await call.answer()

    except Exception as e:
        logger.error(
            f"Ошибка при обработке callback-кнопки от пользователя {user_id}: {e}"
        )


# (chat_id, message_id) of confirmations being processed right now.
# shortcut: per-process only, use shared storage if the bot ever runs as several replicas.
_late_in_progress: set[tuple[int, int]] = set()


def late_result_text(number: str, messages: list[str] | None, sent: int) -> str:
    if messages is None:
        return f"Не удалось получить уведомления о задержке рейса {number} от 1С."
    if not messages:
        return f"1С не вернула уведомлений для рейса {number}."
    if sent == len(messages):
        return f"Уведомления о задержке рейса {number} отправлены: {sent} из {len(messages)}."
    if sent:
        return (
            f"Уведомления о задержке рейса {number} отправлены частично: "
            f"{sent} из {len(messages)}."
        )
    return f"Не удалось отправить уведомления о задержке рейса {number}."


# Обработчик callback-кнопок
@router_keyboard.callback_query(lambda call: call.data.split(":")[0] in ["yes", "no"])
async def handle_yes_no_button(call: types.CallbackQuery):
    parts = (call.data or "").split(":")
    if len(parts) != 2 or not parts[1] or not isinstance(call.message, types.Message):
        logger.warning(f"Некорректный callback_data: {call.data}")
        await call.answer("⚠️ Неверный формат", show_alert=True)
        return
    action, number = parts
    message = call.message
    user_id = call.from_user.id
    logger.info(
        f"Получен запрос от пользователя {user_id} для номера {number} с действием {action}."
    )
    if str(user_id) not in run_chats:
        logger.warning(f"Not authorized user trying to confirm late: {user_id}")
        await call.answer("Нет доступа", show_alert=True)
        return

    if action == "no":
        try:
            await message.edit_text(
                text=f"Уведоление не отправлено для рейса: {number}"
            )
            await call.answer()
        except Exception as e:
            logger.error(
                f"Ошибка при отмене от пользователя {user_id}: {type(e).__name__}"
            )
        return

    if late_notifications.LATE_CONFIG is None:
        await call.answer()
        await message.edit_text(
            text=f"Отправка уведомлений о задержке не настроена. Рейс {number} не обработан."
        )
        return

    key = (message.chat.id, message.message_id)
    if key in _late_in_progress:  # no await between check and add, so this is race-free
        await call.answer("⏳ Уже отправляется")
        return
    _late_in_progress.add(key)
    try:
        logger.info(f"Пользователь {user_id} подтвердил задержку рейса {number}")
        await call.answer()
        # Removes the yes/no buttons before calling 1C.
        await message.edit_text(
            text=f"⏳ Отправка уведомлений о задержке рейса {number}..."
        )
        messages = await set_late(number)
        sent = await late_notifications.send_late_messages(messages) if messages else 0
        if messages:
            logger.info(
                f"Задержка рейса {number}: всего {len(messages)}, "
                f"отправлено {sent}, ошибок {len(messages) - sent}"
            )
        await message.edit_text(text=late_result_text(number, messages, sent))
    except Exception as e:
        logger.error(
            f"Ошибка при обработке задержки рейса {number} от {user_id}: {type(e).__name__}"
        )
    finally:
        _late_in_progress.discard(key)
