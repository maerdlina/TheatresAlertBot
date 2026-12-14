
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

import aiohttp

from config import THEATRES, REQUEST_TIMEOUT
from parsers.theatres import parse_theatre
from storage import load_state, save_state
from bot.telegram_bot import event_message

logger = logging.getLogger(__name__)


async def fetch(session: aiohttp.ClientSession, theatre) -> str:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (compatible; TheatreAlert/1.0; "
            "+https://github.com/)"
        ),
        "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.7",
    }

    async with session.get(theatre.url, headers=headers) as response:
        response.raise_for_status()
        return await response.text()


def event_dates(event: dict) -> set[str]:
    dates = event.get("dates") or (
        [event["date"]] if event.get("date") else []
    )

    return {
        value.strip()
        for value in dates
        if value and value.strip()
    }


async def run_monitor(notifier) -> dict:
    state = load_state()
    old_theatres = state.setdefault("theatres", {})
    theatre_status = state.setdefault("theatre_status", {})

    first_run = not state.get("initialized", False)

    timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
    connector = aiohttp.TCPConnector(limit=8)

    async with aiohttp.ClientSession(
        timeout=timeout,
        connector=connector,
    ) as session:
        results = await asyncio.gather(
            *(fetch(session, theatre) for theatre in THEATRES),
            return_exceptions=True,
        )

    new_events_count = 0
    new_dates_count = 0
    premieres_count = 0
    failures = []

    for theatre, result in zip(THEATRES, results):

        if isinstance(result, Exception):
            logger.error(
                "Не удалось загрузить %s: %s",
                theatre.name,
                result,
                exc_info=(
                    type(result),
                    result,
                    result.__traceback__,
                ),
            )

            failures.append(theatre.name)

            theatre_status[theatre.key] = {
                "name": theatre.name,
                "status": "error",
                "error": str(result),
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

            continue

        try:
            events = parse_theatre(result, theatre)

            logger.info(
                "%s: найдено кандидатов: %d",
                theatre.name,
                len(events),
            )

            theatre_status[theatre.key] = {
                "name": theatre.name,
                "status": "ok",
                "events_count": len(events),
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

            previous = old_theatres.get(theatre.key, {})
            theatre_first_run = theatre.key not in old_theatres

            current = {}
            notifications = []

            for event in events:
                event_id = event["id"]
                old_event = previous.get(event_id)

                current_dates = event_dates(event)
                old_dates = (
                    set(old_event.get("dates", []))
                    if old_event
                    else set()
                )

                if not old_event and not theatre_first_run:
                    notifications.append({
                        **event,
                        "kind": "new_production",
                    })
                    new_events_count += 1

                elif old_event and current_dates - old_dates:
                    for date in sorted(current_dates - old_dates):
                        notifications.append({
                            **event,
                            "kind": "new_date",
                            "date": date,
                        })
                        new_dates_count += 1

                if (
                    event["premiere"]
                    and not (old_event and old_event.get("premiere"))
                    and not theatre_first_run
                ):
                    notifications.append({
                        **event,
                        "kind": "premiere",
                    })
                    premieres_count += 1

                current[event_id] = {
                    "title": event["title"],
                    "url": event["url"],
                    "dates": sorted(old_dates | current_dates),
                    "premiere": (
                        event["premiere"]
                        or bool(old_event and old_event.get("premiere"))
                    ),
                }

            # Сохраняем старые события, временно исчезнувшие с афиши.
            for event_id, old_event in previous.items():
                current.setdefault(event_id, old_event)

            old_theatres[theatre.key] = current

            for notification in notifications:
                try:
                    await notifier.send(event_message(notification))
                except Exception:
                    logger.exception(
                        "Не удалось отправить уведомление: %s",
                        notification,
                    )

        except Exception as exc:
            logger.exception(
                "Ошибка обработки афиши %s",
                theatre.name,
            )

            failures.append(theatre.name)

            theatre_status[theatre.key] = {
                "name": theatre.name,
                "status": "error",
                "error": str(exc),
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

    state["initialized"] = True

    checked_at = datetime.now(timezone.utc).isoformat()
    state["checked_at"] = checked_at

    save_state(state)

    if failures:
        logger.warning(
            "Ошибки загрузки сайтов: %s",
            ", ".join(failures),
        )

    return {
        "new_productions": new_events_count,
        "new_dates": new_dates_count,
        "premieres": premieres_count,
        "failed_theatres": failures,
        "first_run": first_run,
        "checked_at": checked_at,
    }
