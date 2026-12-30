"""The weekly check-in: which week it covers, and whether it is due.

Pure rules with an explicit `now` or `today`, independent of HTTP and storage.
Each Entity chooses a weekday and hour in its time zone (default Saturday at
9:00). A check-in on day D covers the seven days ending on D. It is upcoming
before D, due on D, overdue until the next check-in's hour, then missed; a missed
check-in can still be answered late. Done is stored, never derived here.
"""

import datetime as dt
from dataclasses import dataclass
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from amicus.services.errors import RejectionError

State = Literal["upcoming", "due", "overdue", "missed", "done"]

DEFAULT_WEEKDAY = 5  # Saturday; Monday is 0, as in datetime.date.weekday().
DEFAULT_HOUR = 9
DEFAULT_TIME_ZONE = "America/New_York"


@dataclass(frozen=True)
class Schedule:
    weekday: int = DEFAULT_WEEKDAY
    hour: int = DEFAULT_HOUR
    time_zone: str = DEFAULT_TIME_ZONE


def check_schedule(schedule: Schedule) -> None:
    """Reject a weekday, hour or time zone the check-in cannot use."""
    if not 0 <= schedule.weekday <= 6:
        raise RejectionError("invalid_weekday", "Choose a day of the week.")
    if not 0 <= schedule.hour <= 23:
        raise RejectionError("invalid_hour", "Choose an hour from 0 to 23.")
    if schedule.time_zone not in available_timezones():
        raise RejectionError("invalid_time_zone", "Choose a time zone from the list.")


def local_now(now: dt.datetime, schedule: Schedule) -> dt.datetime:
    """`now` (timezone-aware) as wall-clock time in the Entity's time zone."""
    try:
        zone = ZoneInfo(schedule.time_zone)
    except ZoneInfoNotFoundError:
        zone = ZoneInfo(DEFAULT_TIME_ZONE)
    return now.astimezone(zone)


def checkin_on_or_before(day: dt.date, schedule: Schedule) -> dt.date:
    """The latest check-in date on or before `day`."""
    return day - dt.timedelta(days=(day.weekday() - schedule.weekday) % 7)


def current_checkin(now: dt.datetime, schedule: Schedule) -> dt.date:
    """The check-in to show now: the latest one whose hour has come.

    Before the hour on check-in day, last week's check-in is still the current
    one, so it is not shown as due before the reminder goes out.
    """
    local = local_now(now, schedule)
    day = local.date()
    if day.weekday() == schedule.weekday and local.hour < schedule.hour:
        day -= dt.timedelta(days=1)
    return checkin_on_or_before(day, schedule)


def week_covered(checkin_on: dt.date) -> tuple[dt.date, dt.date]:
    """The first and last dates of service a check-in asks about, inclusive."""
    return checkin_on - dt.timedelta(days=6), checkin_on


def state(checkin_on: dt.date, current: dt.date, today: dt.date, done: bool) -> State:
    """`current` is current_checkin(): a check-in is missed only once the next
    one has started at its hour, not at midnight."""
    if done:
        return "done"
    if checkin_on > current:
        return "upcoming"
    if checkin_on < current:
        return "missed"
    return "due" if today == checkin_on else "overdue"
