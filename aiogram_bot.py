import asyncio
import logging
import sys
from dotenv import load_dotenv
import os
from aiogram import F
import requests
import base64
import json
from requests import RequestException
from io import BytesIO
from aiogram import Bot, Dispatcher, html
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import Message

url = "https://ocr.api.cloud.yandex.net/ocr/v1/recognizeText"

load_dotenv()  # Загружаем переменные из .env
TOKEN = os.getenv("TELEGRAM_TOKEN")
folder_id = os.getenv("YANDEX_FOLDER_ID")
IAM_token = os.getenv("YANDEX_IAM_TOKEN")
bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))

# All handlers should be attached to the Router (or Dispatcher)
dp = Dispatcher()

async def encode_telegram_photo(bot: Bot, message: Message) -> str:
    if not message.photo:
        raise ValueError("Сообщение не содержит фото")
    
    # Берём файл с наибольшим разрешением
    file_id = message.photo[-1].file_id
    file = await bot.get_file(file_id)
    
    # Скачиваем файл в память
    file_data = BytesIO()
    await bot.download_file(file.file_path, file_data)
    file_data.seek(0)
    
    # Кодируем в base64
    image_base64 = base64.b64encode(file_data.read()).decode('utf-8')
    
    return image_base64

# Команда /start
@dp.message(CommandStart())
async def command_start_handler(message: Message) -> None:
    await message.answer(
        "Привет! 👋\n\n"
        "Я бот для распознавания данных паспорта.\n"
        "Умею извлекать:\n"
        "• ФИО\n"
        "• Дату рождения\n"
        "• Дату выдачи\n\n"
        "📸 Отправьте фото разворота паспорта с личными данными."
    )

# Обработчик фото
@dp.message(F.photo)
async def echo_handler(message: Message, bot: Bot) -> None:
    try:
        message_image = await encode_telegram_photo(bot, message)

        payload = {
            "mimeType": "JPEG",
            "languageCodes": ["*"],
            "model": "passport",
            "content": message_image
        }

        headers = {
            "Authorization": f"Bearer {IAM_token}",
            "x-folder-id": folder_id,
        }

        response = requests.post(url=url, headers=headers, json=payload, timeout=30)

        if response.status_code != 200:
            print(json.dumps(response.text))
            return

        result_json = response.json()
        print("Пришел ответ:")
        print(json.dumps(result_json, ensure_ascii=False, indent=2))

        # К сожалению мне дали не правильный API ключ и модель passport не работает
        # поэтому я не могу протестировать правильный ответ
        # тут дальше на всякий случай если придет JSON модель password с массивом entities
        # как в документации
        entities = (
            result_json.get("result", {})
                       .get("textAnnotation", {})
                       .get("entities")
        ) or result_json.get("entities") or []

        values = {e.get("name"): e.get("text") for e in entities if isinstance(e, dict) and e.get("name")}

        fio = " ".join(filter(None, [
            values.get("surname"),
            values.get("name"),
            values.get("middle_name")
        ])) or "не найдено"

        birth_date = values.get("birth_date", "не найдено")
        issue_date = values.get("issue_date", "не найдено")

        reply_text = (
            f"👤 ФИО: {fio}\n"
            f"📅 Дата рождения: {birth_date}\n"
            f"📝 Дата выдачи: {issue_date}"
        )
        await message.answer(reply_text)
        
    except RequestException as e:
        await message.answer("❌ Произошла ошибка при обработке изображения. Попробуйте позже.")
        print("RequestException:", e)
    except Exception as e:
        await message.answer("⚠️ Не удалось распознать документ.")
        print("Exception while handling OCR response:", e)

# Обработчик всех остальных сообщений
@dp.message()
async def echo_handler(message: Message) -> None:
    await message.answer("📸 Пожалуйста, отправьте фото паспорта для распознавания ФИО, даты рождения и выдачи.")

async def main() -> None:
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    asyncio.run(main())
