import logging
import os
from collections.abc import Mapping

from aiogram import Bot
from aiogram.utils.token import TokenValidationError, validate_token
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("telegram_bot")


def load_late_config(env: Mapping[str, str]) -> tuple[str, int, int | None] | None:
    """(token, chat_id, thread_id) from LATE_* env vars, or None if missing/invalid."""
    token = env.get("LATE_TELEGRAM_TOKEN", "").strip()
    try:
        validate_token(token)
    except TokenValidationError:
        logger.error("LATE_TELEGRAM_TOKEN не задан или некорректен")
        return None
    try:
        chat_id = int(env.get("LATE_CHAT_ID", "").strip())
    except ValueError:
        logger.error("LATE_CHAT_ID не задан или некорректен")
        return None
    thread = env.get("LATE_MESSAGE_THREAD_ID", "").strip()
    try:
        thread_id = int(thread) if thread else None
    except ValueError:
        logger.error("LATE_MESSAGE_THREAD_ID некорректен")
        return None
    return token, chat_id, thread_id


LATE_CONFIG = load_late_config(os.environ)
# Separate from the interactive bot; its HTTP session is closed in main.py on shutdown.
late_bot = Bot(token=LATE_CONFIG[0]) if LATE_CONFIG else None


async def send_late_messages(messages: list[str]) -> int:
    """Send each message to the late-notification group; returns the number sent."""
    assert LATE_CONFIG and late_bot, "notification config must be checked first"
    token, chat_id, thread_id = LATE_CONFIG
    sent = 0
    # No retries: a retried send after a timeout can deliver the same message twice.
    for i, text in enumerate(messages, 1):
        try:
            # aiogram omits None fields, so the thread id is sent only when configured.
            await late_bot.send_message(
                chat_id, text, message_thread_id=thread_id, parse_mode=None
            )
            sent += 1
        except Exception as e:
            logger.error(
                "Не удалось отправить уведомление %d/%d: %s: %s",
                i,
                len(messages),
                type(e).__name__,
                str(e).replace(token, "<token>"),
            )
    return sent
