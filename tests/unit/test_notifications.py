"""Notifications: push transport against published vectors, the rules and copy.

The encryption test uses RFC 8291 Appendix A's published inputs and output, not
a round trip through our own code; the VAPID signature is checked with an
independent cryptography primitive. Ported from Accanto. Every value is
synthetic.
"""

import asyncio
import datetime as dt
import json
import re
import uuid

import httpx
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from amicus.services import notification_rules as rules
from amicus.services.push import (
    Device,
    PushResult,
    WebPushSender,
    decode_key,
    encrypt_payload,
    new_private_key,
    public_key_of,
)

# RFC 8291 Appendix A's published test keys and vectors, not secrets.
PRIVATE = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
PUBLIC = (
    "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcx"
    "aOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
)
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"  # RFC 8291 test vector gitleaks:allow
# Appendix A's application server public key, the pair of PRIVATE (as_public).
SERVER_PUBLIC = (
    "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK"
    "6PBru3jl7A8"
)
ORIGIN = "https://amicus.example.test"
NEW_YORK = dt.timezone(dt.timedelta(hours=-5))


def device(endpoint="https://web.push.apple.com/synthetic"):
    return Device(uuid.uuid4(), endpoint, PUBLIC, AUTH)


@pytest.mark.parametrize(
    "host",
    [
        "push.apple.com",
        "web.push.apple.com",
        "fcm.googleapis.com",
        "updates.push.services.mozilla.com",
        "wns2.notify.windows.com",
    ],
)
def test_push_services_are_allowed(host):
    assert rules.is_allowed_endpoint(f"https://{host}/subscription")


@pytest.mark.parametrize(
    "url",
    [
        "http://push.apple.com/x",
        "https://evilpush.apple.com/x",
        "https://fcm.googleapis.com.evil.example/x",
        "https://push.apple.com:443/x",
        "https://:@push.apple.com/x",  # userinfo, even empty
        "https://127.0.0.1/x",
        "https://[::1]/x",
        "https://push.apple.com./x",
        "https://push.apple.com/x#fragment",
        "https://push.apple.com\\@evil.example/x",
        " https://push.apple.com/x",
        "https://push.apple.com",
        "",
    ],
)
def test_other_endpoints_are_refused(url):
    assert not rules.is_allowed_endpoint(url)


def test_rfc8291_appendix_a():
    private = ec.derive_private_key(int.from_bytes(decode_key(PRIVATE)), ec.SECP256R1())
    encrypted = encrypt_payload(
        b"When I grow up, I want to be a watermelon",
        decode_key(PUBLIC),
        decode_key(AUTH),
        private_key=private,
        salt=decode_key("DGv6ra1nlYgDCS1FRnbzlw"),
    )
    assert encrypted == decode_key(
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDl"
        "l6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2K"
        "s3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )


def test_generated_key_pair_matches():
    key = new_private_key()
    public = decode_key(public_key_of(key))
    assert len(decode_key(key)) == 32 and len(public) == 65 and public[0] == 4


@pytest.mark.parametrize(
    ("status", "result"),
    [
        (201, PushResult.DELIVERED),
        (404, PushResult.GONE),
        (410, PushResult.GONE),
        (200, PushResult.ERROR),
        (307, PushResult.ERROR),
        (429, PushResult.ERROR),
        (500, PushResult.ERROR),
    ],
)
def test_send_signs_with_vapid_and_maps_responses(status, result):
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(status, headers={"Location": "http://127.0.0.1/x"})

    async def run():
        transport = httpx.MockTransport(respond)
        async with httpx.AsyncClient(transport=transport) as client:
            sender = WebPushSender(PRIVATE, ORIGIN, client=client, clock=lambda: 1000)
            return await sender.send(device(), rules.confirmation())

    assert asyncio.run(run()) == result
    assert len(requests) == 1  # no redirect followed and no retry
    request = requests[0]
    assert request.headers["TTL"] == "600"
    assert request.headers["Content-Encoding"] == "aes128gcm"
    assert re.fullmatch(r"[A-Za-z0-9_-]{32}", request.headers["Topic"])
    token, key = request.headers["Authorization"].removeprefix("vapid t=").split(", k=")
    assert key == SERVER_PUBLIC
    header, claims, signature = token.split(".")
    assert json.loads(decode_key(header))["alg"] == "ES256"
    assert json.loads(decode_key(claims)) == {
        "aud": "https://web.push.apple.com",
        "exp": 1000 + 12 * 3600,
        "sub": ORIGIN,
    }
    raw = decode_key(signature)
    ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), decode_key(key)
    ).verify(
        encode_dss_signature(int.from_bytes(raw[:32]), int.from_bytes(raw[32:])),
        f"{header}.{claims}".encode(),
        ec.ECDSA(hashes.SHA256()),
    )
    assert request.content[16:21] == b"\0\0\x10\0\x41"


def test_refused_or_malformed_devices_are_never_contacted():
    def unexpected(request):
        pytest.fail("network attempted")

    async def run(stored):
        transport = httpx.MockTransport(unexpected)
        async with httpx.AsyncClient(transport=transport) as client:
            sender = WebPushSender(PRIVATE, ORIGIN, client=client)
            return await sender.send(stored, rules.confirmation())

    good = device()
    for stored in (
        device("https://evilpush.apple.com/x"),
        device("http://push.apple.com/x"),
        Device(good.id, good.endpoint, "AAAA", AUTH),
        Device(good.id, good.endpoint, PUBLIC, "not base64url!"),
    ):
        assert asyncio.run(run(stored)) == PushResult.ERROR


def status(day: int, hour: int, unanswered: int) -> rules.CheckinStatus:
    """Saturday Dec 12, 2026 check-in at 9:00; `day` is the local day of month."""
    local = dt.datetime(2026, 12, day, hour, tzinfo=NEW_YORK)
    return rules.CheckinStatus("e", local, dt.date(2026, 12, 12), 9, unanswered)


def test_checkin_due_on_the_day_while_anyone_is_unanswered():
    assert rules.checkin_due(status(12, 10, 2)) is not None
    assert rules.checkin_due(status(12, 23, 1)) is not None  # a drifted tick
    assert rules.checkin_due(status(12, 10, 0)) is None  # done
    assert rules.checkin_due(status(13, 10, 2)) is None  # the day after


def test_reminder_two_days_later_from_the_hour():
    assert rules.checkin_reminder(status(14, 9, 1)) is not None
    assert rules.checkin_reminder(status(14, 8, 1)) is None
    assert rules.checkin_reminder(status(13, 10, 1)) is None
    assert rules.checkin_reminder(status(15, 10, 1)) is None
    assert rules.checkin_reminder(status(14, 10, 0)) is None


def body(notice: rules.Notice | None) -> str:
    assert notice is not None
    return notice.body


def test_copy_carries_counts_only():
    assert body(rules.checkin_due(status(12, 10, 3))) == (
        "Weekly check-in: did anyone have an appointment or visit this week?"
    )
    assert body(rules.checkin_reminder(status(14, 10, 1))) == (
        "Weekly check-in: 1 person still needs an answer."
    )
    assert body(rules.checkin_reminder(status(14, 10, 2))) == (
        "Weekly check-in: 2 people still need an answer."
    )
    assert rules.confirmation().body == "Notifications are on for this device."
    notice = rules.checkin_due(status(12, 10, 1))
    assert notice is not None
    payload = notice.payload(ORIGIN + "/")
    assert payload["web_push"] == 8030
    assert payload["notification"]["title"] == "Amicus"
    assert payload["notification"]["navigate"] == ORIGIN + "/?checkin=1"
    settings_link = rules.confirmation().payload(ORIGIN)["notification"]["navigate"]
    assert settings_link == ORIGIN + "/?tab=settings"


def test_defaults_are_on():
    assert rules.DEFAULTS == {
        "checkin_due": True,
        "checkin_reminder": True,
        "deadlines": True,
    }
