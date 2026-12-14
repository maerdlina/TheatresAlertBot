from __future__ import annotations

import hashlib
import re
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from config import Theatre, MAX_EVENTS_PER_THEATRE


DATE_RE = re.compile(
    r"\b(?:[0-3]?\d[./-][01]?\d(?:[./-](?:20)?\d{2})?"
    r"|[0-3]?\d\s+(?:января|янв\.?|февраля|фев\.?|марта|мар\.?|"
    r"апреля|апр\.?|мая|июня|июн\.?|июля|июл\.?|августа|авг\.?|"
    r"сентября|сен\.?|октября|окт\.?|ноября|ноя\.?|декабря|дек\.?)"
    r"(?:\s+20\d{2})?(?:\s*,?\s*\d{1,2}:\d{2})?)\b",
    re.IGNORECASE,
)
PREMIERE_RE = re.compile(r"\bпремьера\b", re.IGNORECASE)
IGNORE_WORDS = (
    "купить билет", "подробнее", "афиша", "репертуар",
    "все спектакли", "узнать больше", "подписаться"
)


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip(" \t\r\n•|—–-")


def stable_id(theatre_key: str, title: str, url: str) -> str:
    raw = f"{theatre_key}|{clean_text(title).casefold()}|{url.split('?')[0]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def is_same_site(base_url: str, candidate: str) -> bool:
    return urlparse(base_url).netloc.lower().removeprefix("www.") == \
           urlparse(candidate).netloc.lower().removeprefix("www.")


def parse_generic(html: str, theatre: Theatre) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    found: dict[str, dict] = {}

    # На театральных сайтах карточки могут быть сверстаны по-разному.
    # Поэтому анализируем ссылки, заголовки и ближайшие контейнеры.
    for anchor in soup.select("a[href]"):
        href = urljoin(theatre.url, anchor.get("href", ""))
        title = clean_text(anchor.get_text(" ", strip=True))
        if not title or len(title) < 3 or len(title) > 160:
            continue
        if any(word in title.casefold() for word in IGNORE_WORDS):
            continue
        if not is_same_site(theatre.url, href):
            continue
        if any(x in href.casefold() for x in (
            "ticket", "buy", "login", "search", "calendar", "javascript:"
        )):
            continue

        container = anchor
        for _ in range(4):
            if container.parent and getattr(container.parent, "name", None):
                container = container.parent
            text = clean_text(container.get_text(" ", strip=True))
            if 25 <= len(text) <= 1200:
                break

        card_text = clean_text(container.get_text(" ", strip=True))
        # Берём только похожие на спектакль ссылки: дата, театральные
        # слова рядом или ссылка из афишной области.
        context = f"{title} {card_text}".casefold()
        looks_like_event = (
            DATE_RE.search(card_text)
            or PREMIERE_RE.search(card_text)
            or any(word in context for word in (
                "балет", "опера", "спектакль", "мюзикл", "оперетта",
                "постановка", "драма", "комедия", "трагедия"
            ))
            or any(word in href.casefold() for word in (
                "performance", "spectacle", "event", "repertoire", "show"
            ))
        )
        if not looks_like_event:
            continue

        # В контейнере часто есть и кнопка «Купить билет». Заголовок
        # предпочитаем из h1-h4, а затем из текста ссылки.
        heading = container.find(["h1", "h2", "h3", "h4"])
        candidate_title = clean_text(heading.get_text(" ", strip=True)) if heading else title
        if len(candidate_title) < 3 or len(candidate_title) > 160:
            candidate_title = title

        date_matches = [clean_text(m.group(0)) for m in DATE_RE.finditer(card_text)]
        # Удаляем дубли, сохраняя исходный порядок дат в карточке.
        dates = list(dict.fromkeys(date_matches))
        date_text = dates[0] if dates else ""
        premiere = bool(PREMIERE_RE.search(card_text))
        event_id = stable_id(theatre.key, candidate_title, href)
        found[event_id] = {
            "id": event_id,
            "theatre_key": theatre.key,
            "theatre": theatre.name,
            "title": candidate_title,
            "url": href,
            "date": date_text,
            "dates": dates,
            "premiere": premiere,
        }
        if len(found) >= MAX_EVENTS_PER_THEATRE:
            break

    return list(found.values())


def parse_maly(html: str, theatre: Theatre) -> list[dict]:
    # У Малого театра афиша содержит карточки спектаклей и блоки дат.
    # Используем общий извлекатель с более широкой проверкой текстового контекста.
    return parse_generic(html, theatre)
