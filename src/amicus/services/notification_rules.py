"""Notifications over Web Push: what is sent, when, and to which push services.

Pure rules with an explicit time, independent of HTTP, storage and transport.
After Accanto's domains/notifications.py (TDD 20). Lock screens are public, so
a Notification carries counts only: never a person's name, provider, amount,
date or anything typed.
"""

import datetime as dt
import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

Kind = Literal["checkin_due", "checkin_reminder", "deadlines", "test"]
# What a User can turn off, each on until they do. A missing row reads as these.
DEFAULTS: dict[str, bool] = {
    "checkin_due": True,
    "checkin_reminder": True,
    "deadlines": True,
}

TITLE = "Amicus"
# Screens of the web app, as a path with its search params.
CHECKIN_PATH = "/?checkin=1"
SETTINGS_PATH = "/?tab=settings"
LOG_PATH = "/"
# The reminder goes this many days after the check-in day, at the same hour.
REMINDER_AFTER_DAYS = 2

PROVIDER_HOSTS = (
    "push.apple.com",
    "fcm.googleapis.com",
    "push.services.mozilla.com",
    "notify.windows.com",
)


def is_allowed_endpoint(url: str) -> bool:
    """A Device's endpoint: HTTPS on a known push service, no port or credentials.

    Without this, registering a Device would let a caller make the server post
    to any URL. Ambiguous URLs are rejected, never normalized into acceptance.
    """
    if not url or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    host = parsed.hostname or ""
    return (
        parsed.scheme == "https"
        and parsed.netloc.lower() == host
        and not parsed.fragment
        and bool(parsed.path)
        and all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
            for label in host.split(".")
        )
        and any(
            host == allowed or host.endswith("." + allowed)
            for allowed in PROVIDER_HOSTS
        )
    )


@dataclass(frozen=True)
class Notice:
    kind: Kind
    body: str
    path: str
    tag: str
    ttl: int

    def payload(self, origin: str) -> dict:
        """Declarative Web Push JSON; the service worker shows the same shape."""
        return {
            "web_push": 8030,
            "notification": {
                "title": TITLE,
                "body": self.body,
                "navigate": origin.rstrip("/") + self.path,
                "tag": self.tag,
                "lang": "en",
            },
        }


@dataclass(frozen=True)
class CheckinStatus:
    """One Entity's current check-in, as the tick sees it.

    `local` is now in the Entity's time zone, `checkin_on` the current check-in
    (services.checkin.current_checkin), `hour` its hour and `unanswered` how
    many people on the Entity have not answered it yet.
    """

    entity: str
    local: dt.datetime
    checkin_on: dt.date
    hour: int
    unanswered: int
    # Counts-only sentences from services/nudges.py.
    weekly: tuple[str, ...] = ()
    deadlines: tuple[str, ...] = ()


def checkin_due(status: CheckinStatus) -> Notice | None:
    """On the check-in day, from its hour, while anyone still needs to answer.

    current_checkin() only becomes today once the hour has come, and the tick
    can drift past the hour, so any tick that day sends; the send is claimed
    per local date, so it goes once.
    """
    if status.unanswered == 0 or status.local.date() != status.checkin_on:
        return None
    body = " ".join(
        ("Weekly check-in: did anyone have an appointment or visit this week?",)
        + status.weekly
    )
    return Notice(
        "checkin_due",
        body,
        CHECKIN_PATH,
        f"checkin-{status.entity}-{status.checkin_on.isoformat()}",
        43200,
    )


def checkin_reminder(status: CheckinStatus) -> Notice | None:
    """Two days after the check-in day, from its hour, if anyone is unanswered."""
    reminder_on = status.checkin_on + dt.timedelta(days=REMINDER_AFTER_DAYS)
    if (
        status.unanswered == 0
        or status.local.date() != reminder_on
        or status.local.hour < status.hour
    ):
        return None
    count = status.unanswered
    people = "1 person still needs" if count == 1 else f"{count} people still need"
    return Notice(
        "checkin_reminder",
        f"Weekly check-in: {people} an answer.",
        CHECKIN_PATH,
        f"checkin-{status.entity}-{status.checkin_on.isoformat()}",
        43200,
    )


def deadlines(status: CheckinStatus) -> Notice | None:
    """A deadline a window away today, from the check-in hour."""
    if not status.deadlines or status.local.hour < status.hour:
        return None
    return Notice(
        "deadlines",
        " ".join(status.deadlines),
        LOG_PATH,
        f"deadlines-{status.entity}-{status.local.date().isoformat()}",
        43200,
    )


def confirmation() -> Notice:
    """What "Send a test" sends."""
    return Notice(
        "test", "Notifications are on for this device.", SETTINGS_PATH, "test", 600
    )
