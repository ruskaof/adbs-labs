from datetime import date, datetime
from zoneinfo import ZoneInfo


MOSCOW = ZoneInfo("Europe/Moscow")


def billing_month(interval_start: datetime) -> date:
    return interval_start.astimezone(MOSCOW).date().replace(day=1)
