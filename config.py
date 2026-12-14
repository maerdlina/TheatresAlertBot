from dataclasses import dataclass

@dataclass(frozen=True)
class Theatre:
    key: str
    name: str
    url: str
    parser: str

THEATRES = [
    Theatre(
        key="bolshoi",
        name="Большой театр",
        url="https://bolshoi.ru/timetable/all",
        parser="generic",
    ),
    Theatre(
        key="novaya_opera",
        name="Новая Опера",
        url="https://novayaopera.ru/playbill/",
        parser="generic",
    ),
    Theatre(
        key="maly",
        name="Малый театр",
        url="https://www.maly.ru/afisha",
        parser="maly",
    ),
    Theatre(
        key="operetta",
        name="Московский театр оперетты",
        url="https://mosoperetta.ru/afisha/",
        parser="generic",
    ),
]

REQUEST_TIMEOUT = 30
MAX_EVENTS_PER_THEATRE = 500
