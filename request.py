import json
import logging
import os

import aiohttp
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("telegram_bot")


url_routes = os.getenv("URL_ROUTES")
url_late = os.getenv("URL_LATE")
url_details = os.getenv("URL_DETAILS")
token = os.getenv("TOKEN")
db_url = os.getenv("DB_URL")
db_add_user_endpoint = os.getenv("DB_ADD_USER_ENDPOINT")
db_sent_message_endpoint = os.getenv("DB_SENT_MESSAGE_ENDPOINT")


async def get_routes(date):
    try:
        async with aiohttp.ClientSession() as session:
            payload = {"token": token, "date": date}
            logger.info(f"Дата: {date}")
            headers = {"Content-Type": "application/json"}
            logger.info("Отправа запроса на роуты")
            async with session.post(
                url_routes or "", data=json.dumps(payload), headers=headers
            ) as response:
                logger.info(f"Статус: {response.status}")
                if response.status == 200:
                    text_response = await response.text()  # Получаем текст
                    logger.info(f"Полученный ответ: {text_response}")
                    try:
                        # Пробуем преобразовать в JSON
                        return json.loads(text_response)
                    except json.JSONDecodeError as json_error:
                        logger.error(f"Ошибка при декодировании JSON: {json_error}")
                        return {"error": f"Неправильный формат ответа: {text_response}"}
                else:
                    text_response = await response.text()  # Получаем текст
                    logger.info(f"Полученный ответ: {text_response}")
                    return {"error": f"HTTP Error: {response.status}"}
    except Exception as e:
        logger.error(f"Ошибка при выполнении POST запроса: {e}")
        return {"error": str(e)}


async def set_late(number) -> list[str] | None:
    """Ask 1C for route delay notifications. Returns the messages, or None on any failure."""
    payload = {"token": token, "number": number}
    headers = {"Content-Type": "application/json"}
    logger.info(f"Запрос уведомлений о задержке рейса {number}")
    try:
        async with (
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session,
            session.post(
                url_late or "", data=json.dumps(payload), headers=headers
            ) as response,
        ):
            logger.info(f"URL_LATE статус: {response.status}")
            if response.status != 200:
                # Error bodies only: a 200 body carries notification texts and stays unlogged.
                error_body = (await response.text(errors="replace"))[:500]
                logger.error(
                    f"URL_LATE вернул {response.status} для рейса {number}: {error_body}"
                )
                return None
            body = await response.text()
    except Exception as e:
        # Type only: aiohttp error text can carry the request URL.
        logger.error(f"Ошибка запроса URL_LATE для рейса {number}: {type(e).__name__}")
        return None
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        logger.error(f"URL_LATE вернул не JSON для рейса {number}")
        return None

    messages = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(messages, list) or not all(isinstance(m, str) for m in messages):
        logger.error(f"URL_LATE вернул некорректное поле messages для рейса {number}")
        return None
    logger.info(f"1С вернула {len(messages)} уведомлений для рейса {number}")
    return messages


async def get_details(number):
    try:
        async with aiohttp.ClientSession() as session:
            payload = {"token": token, "number": number}
            logger.info(f"Номер: {number}")
            headers = {"Content-Type": "application/json"}
            logger.info("Отправа запроса на роуты")
            async with session.post(
                url_details or "", data=json.dumps(payload), headers=headers
            ) as response:
                logger.info(f"Статус: {response.status}")
                if response.status == 200:
                    text_response = await response.text()  # Получаем текст
                    logger.info(f"Полученный ответ: {text_response}")

                    try:
                        # Пробуем преобразовать в JSON
                        return json.loads(text_response)
                    except json.JSONDecodeError as json_error:
                        logger.error(f"Ошибка при декодировании JSON: {json_error}")
                        return {"error": f"Неправильный формат ответа: {text_response}"}
                else:
                    text_response = await response.text()  # Получаем текст
                    logger.info(f"Полученный ответ: {text_response}")
                    return {"error": f"HTTP Error: {response.status}"}
    except Exception as e:
        logger.error(f"Ошибка при выполнении POST запроса: {e}")
        return {"error": str(e)}


async def send_request(text, payload):
    if text == "add_user":
        url = (db_url or "") + (db_add_user_endpoint or "")
    elif text == "send_message":
        url = (db_url or "") + (db_sent_message_endpoint or "")
    else:
        logger.error("No url provided")
        return

    headers = {"Content-Type": "application/json"}  # Указываем заголовки
    async with aiohttp.ClientSession() as session:
        try:
            logger.info(f"Отправляетмые данные: {payload}")
            async with session.post(url, json=payload, headers=headers) as response:
                logger.info(f"Запрос {text} -> Статус: {response.status}")

                return await response.text()

        except Exception as e:
            logger.error(f"Error during sending request: {e}")
            return
