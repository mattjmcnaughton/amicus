import datetime as dt

import pytest

from amicus.services.checkin import (
    Schedule,
    check_schedule,
    current_checkin,
    state,
    week_covered,
)
from amicus.services.errors import RejectionError

SATURDAY_9 = Schedule()  # Saturday 9:00, America/New_York
SAT = dt.date(2027, 1, 2)


def utc(*args: int) -> dt.datetime:
    return dt.datetime(*args, tzinfo=dt.UTC)


def test_default_is_saturday_at_nine_new_york():
    assert SAT.weekday() == SATURDAY_9.weekday
    # Sat Jan 2 09:00 EST is 14:00 UTC.
    assert current_checkin(utc(2027, 1, 2, 14, 0), SATURDAY_9) == SAT


def test_before_the_hour_last_week_is_still_current():
    # 13:59 UTC is 8:59 in New York, so the Jan 2 check-in hasn't started.
    assert current_checkin(utc(2027, 1, 2, 13, 59), SATURDAY_9) == dt.date(2026, 12, 26)


def test_uses_the_entity_time_zone_not_utc():
    # Sun Jan 3 02:00 UTC is still Sat Jan 2 at 21:00 in New York...
    assert current_checkin(utc(2027, 1, 3, 2, 0), SATURDAY_9) == SAT
    # ...and the following Friday evening in New York is Saturday in UTC.
    assert current_checkin(utc(2027, 1, 9, 3, 0), SATURDAY_9) == SAT


def test_follows_daylight_saving_time():
    # Sat Mar 20, 2027 is after the switch to EDT, so 9:00 is 13:00 UTC.
    assert current_checkin(utc(2027, 3, 20, 13, 0), SATURDAY_9) == dt.date(2027, 3, 20)


def test_configured_day_and_hour():
    sunday_18_la = Schedule(weekday=6, hour=18, time_zone="America/Los_Angeles")
    # Sun Jan 3 18:00 PST is Mon 02:00 UTC.
    assert current_checkin(utc(2027, 1, 4, 1, 59), sunday_18_la) == dt.date(
        2026, 12, 27
    )
    assert current_checkin(utc(2027, 1, 4, 2, 0), sunday_18_la) == dt.date(2027, 1, 3)


def test_week_covers_seven_days_ending_on_the_checkin():
    assert week_covered(SAT) == (dt.date(2026, 12, 27), SAT)


NEXT = dt.date(2027, 1, 9)


@pytest.mark.parametrize(
    ("current", "today", "expected"),
    [
        (dt.date(2026, 12, 26), dt.date(2027, 1, 1), "upcoming"),
        (SAT, SAT, "due"),
        (SAT, dt.date(2027, 1, 8), "overdue"),
        # Next Saturday before 9:00 the next check-in hasn't started yet.
        (SAT, NEXT, "overdue"),
        (NEXT, NEXT, "missed"),
    ],
)
def test_state_is_missed_once_the_next_checkin_starts(current, today, expected):
    assert state(SAT, current, today, done=False) == expected


def test_a_missed_checkin_answered_late_is_done():
    assert state(SAT, dt.date(2027, 1, 30), dt.date(2027, 2, 1), done=True) == "done"


@pytest.mark.parametrize(
    ("schedule", "code"),
    [
        (Schedule(weekday=7), "invalid_weekday"),
        (Schedule(hour=24), "invalid_hour"),
        (Schedule(time_zone="Mars/Olympus"), "invalid_time_zone"),
    ],
)
def test_rejects_an_unusable_schedule(schedule, code):
    with pytest.raises(RejectionError) as error:
        check_schedule(schedule)
    assert error.value.code == code


def test_accepts_the_edges():
    check_schedule(Schedule(weekday=0, hour=0, time_zone="Pacific/Honolulu"))
    check_schedule(Schedule(weekday=6, hour=23))
