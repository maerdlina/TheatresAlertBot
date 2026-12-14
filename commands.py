from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime
from html import escape

from dotenv import load_dotenv

from bot.telegram_bot import TelegramNotifier
from monitor import run_monitor
from storage import (
    load_state,
    load_update_offset,
    save_update_offset,
)

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("theatre-alert-commands")


def format_date(value: str | None) -> str:
    if not value:
        return "Проверок пока не было"

    try:
        date = datetime.fromisoformat(value)
        return date.strftime("%d.%m.%Y %H:%M UTC")
    except (ValueError, TypeError):
        return value


def build_status_message() -> str:
    state = load_state()

    checked_at = format_date(state.get("checked_at"))
    theatre_status = state.get("theatre_status", {})

    lines = [
        "📊 <b>Статус TheatreAlert</b>",
        "",
        f"Последняя проверка: <b>{escape(checked_at)}</b>",
        "",
        "<b>Состояние театров:</b>",
    ]

    theatres = [
        ("bolshoi", "Большой театр"),
        ("novaya_opera", "Новая Опера"),
        ("maly", "Малый театр"),
        ("operetta", "Московский театр оперетты"),
    ]

    for key, name in theatres:
        info = theatre_status.get(key)

        if not info:
            lines.append(f"⚪ {name}: ещё не проверялся")
            continue

        if info.get("status") == "ok":
            count = info.get("events_count", 0)
            lines.append(
                f"🟢 {name}: доступен, кандидатов: {count}"
            )
        else:
            error = escape(
                info.get("error", "Неизвестная ошибка")
            )
            lines.append(f"🔴 {name}: ошибка")
            lines.append(f"   <i>{error[:250]}</i>")

    lines.extend([
        "",
        "<b>Доступные команды:</b>",
        "/start — приветствие",
        "/check — проверить афиши сейчас",
        "/status — состояние мониторинга",
    ])

    return "\n".join(lines)


async def handle_command(
    command: str,
    notifier: TelegramNotifier,
    chat_id: str,
) -> None:

    logger.info(
        "Начата обработка команды %s для chat_id=%s",
        command,
        chat_id,
    )

    if command == "/start":
        response = (
            "🎭 <b>Добро пожаловать в TheatreAlert!</b>\n\n"
            "Я отслеживаю афиши четырёх московских театров "
            "и сообщаю о новых постановках, датах и премьерах.\n\n"
            + build_status_message()
        )

        await notifier.send_to(chat_id, response)

    elif command == "/status":
        response = build_status_message()
        await notifier.send_to(chat_id, response)

    elif command == "/check":
        await notifier.send_to(
            chat_id,
            "🔄 <b>Запускаю проверку афиш...</b>\n"
            "Это может занять некоторое время.",
        )

        summary = await run_monitor(notifier)

        failures = summary["failed_theatres"]

        lines = [
            "✅ <b>Проверка завершена!</b>",
            "",
            f"Новые постановки: {summary['new_productions']}",
            f"Новые даты: {summary['new_dates']}",
            f"Премьеры: {summary['premieres']}",
        ]

        if failures:
            lines.extend([
                "",
                "⚠️ <b>Не удалось проверить:</b>",
                *[
                    f"• {escape(name)}"
                    for name in failures
                ],
            ])
        else:
            lines.extend([
                "",
                "Все театры проверены успешно.",
            ])

        await notifier.send_to(
            chat_id,
            "\n".join(lines),
        )

    logger.info(
        "Команда %s успешно обработана и ответ отправлен",
        command,
    )


async def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        raise SystemExit(
            "Не заданы TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID."
        )

    notifier = TelegramNotifier(
        token=token,
        chat_id=chat_id,
    )

    try:
        offset = load_update_offset()

        logger.info(
            "Начинаю получение обновлений Telegram. Offset: %s",
            offset,
        )

        updates = await notifier.get_updates(offset)

        logger.info(
            "Получено обновлений Telegram: %d",
            len(updates),
        )

        for update in updates:
            update_id = update["update_id"]
            message = update.get("message", {})

            incoming_chat_id = str(
                message.get("chat", {}).get("id", "")
            )

            incoming_text = (
                message.get("text") or ""
            ).strip()

            logger.info(
                "Получено сообщение: update_id=%s, "
                "chat_id=%s, text=%r",
                update_id,
                incoming_chat_id,
                incoming_text,
            )

            try:
                if incoming_chat_id != chat_id:
                    logger.warning(
                        "Сообщение проигнорировано: "
                        "неизвестный chat_id=%s",
                        incoming_chat_id,
                    )

                elif incoming_text.startswith("/"):
                    command = (
                        incoming_text
                        .split()[0]
                        .split("@")[0]
                        .lower()
                    )

                    logger.info(
                        "Распознана команда: %s",
                        command,
                    )

                    if command in (
                        "/start",
                        "/status",
                        "/check",
                    ):
                        await handle_command(
                            command,
                            notifier,
                            incoming_chat_id,
                        )
                    else:
                        logger.warning(
                            "Неизвестная команда: %s",
                            command,
                        )

                else:
                    logger.info(
                        "Сообщение не является командой."
                    )

                # Сохраняем offset только после успешной обработки.
                save_update_offset(update_id + 1)

                logger.info(
                    "Обновление %s успешно обработано. "
                    "Сохранён offset=%s",
                    update_id,
                    update_id + 1,
                )

            except Exception:
                logger.exception(
                    "Ошибка обработки update_id=%s, text=%r",
                    update_id,
                    incoming_text,
                )
                raise

    finally:
        await notifier.close()


if __name__ == "__main__":
    asyncio.run(main())
