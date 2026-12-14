
import aiohttp
import logging
from html import escape

logger = logging.getLogger(__name__)


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str):
        self.token = token
        self.chat_id = str(chat_id)
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=25)
        )
        self.base_url = f"https://api.telegram.org/bot{token}"

    async def _request(self, method: str, **kwargs):
        url = f"{self.base_url}/{method}"

        async with self.session.post(url, **kwargs) as response:
            data = await response.json(content_type=None)

            if response.status != 200 or not data.get("ok"):
                raise RuntimeError(
                    f"Telegram API error: {data}"
                )

            return data.get("result")

    async def send_to(self, chat_id: str, text: str) -> None:
        result = await self._request(
            "sendMessage",
            json={
                "chat_id": str(chat_id),
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
        )

        returned_chat = result.get("chat", {})
        returned_chat_id = str(returned_chat.get("id", ""))
        sender = result.get("from", {})

        logger.info(
            "TELEGRAM DELIVERY CHECK | "
            "message_id=%s | "
            "requested_chat_matches=%s | "
            "chat_type=%s | "
            "bot_username=%s | "
            "date=%s",
            result.get("message_id"),
            returned_chat_id == str(chat_id),
            returned_chat.get("type"),
            sender.get("username"),
            result.get("date"),
        )

    async def send(self, text: str) -> None:
        await self.send_to(self.chat_id, text)

    async def get_updates(self, offset: int | None = None) -> list:
        params = {
            "timeout": 0,
            "allowed_updates": ["message"],
        }

        if offset is not None:
            params["offset"] = offset

        result = await self._request(
            "getUpdates",
            params=params,
        )

        return result or []

    async def close(self) -> None:
        await self.session.close()


def event_message(event: dict) -> str:
    kind = event["kind"]

    if kind == "new_production":
        heading = "🩰 <b>Новая постановка</b>"
    elif kind == "premiere":
        heading = "✨ <b>Обнаружена премьера</b>"
    else:
        heading = "🔔 <b>Новая дата спектакля</b>"

    title = escape(event["title"])
    theatre = escape(event["theatre"])
    url = escape(event.get("url") or "", quote=True)
    date = escape(event.get("date") or "Дата пока не указана")

    lines = [
        heading,
        f"<b>{theatre}</b>",
        title,
    ]

    if kind == "new_date":
        lines.append(f"Новая дата: <b>{date}</b>")
    elif date and date != "Дата пока не указана":
        lines.append(f"Дата: {date}")

    if url:
        lines.append(
            f'<a href="{url}">Открыть на сайте театра</a>'
        )

    return "\n".join(lines)
