from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from bot.telegram_bot import TelegramNotifier
from monitor import run_monitor

load_dotenv()
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("theatre-alert")


async def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise SystemExit(
            "Не заданы TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID. "
            "Скопируйте .env.example в .env и заполните значения."
        )

    notifier = TelegramNotifier(token=token, chat_id=chat_id)
    try:
        summary = await run_monitor(notifier)
        logger.info("Проверка завершена: %s", summary)
    finally:
        await notifier.close()


if __name__ == "__main__":
    asyncio.run(main())
