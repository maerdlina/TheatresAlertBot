from config import Theatre
from parsers.base import parse_generic, parse_maly


def parse_theatre(html: str, theatre: Theatre) -> list[dict]:
    if theatre.parser == "maly":
        return parse_maly(html, theatre)

    return parse_generic(html, theatre)
