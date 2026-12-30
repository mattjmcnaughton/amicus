"""Notifications over Web Push: push config, preferences and Devices.

Every route needs a signed-in browser (or the development identity): the REST
API takes no agent keys, which reach only /mcp. That matters for Devices and
the test send, since a Device is that browser's own push subscription.
Notifications are a User's device settings, not Entity data, so no MCP tool
reads or changes them.
"""

import uuid

from fastapi import APIRouter, Response

from amicus import dtos
from amicus.auth import CurrentUser, Session
from amicus.services import notifications

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("/config")
async def get_config(user: CurrentUser) -> dtos.PushConfigOut:
    return notifications.push_config()


@router.get("/preferences")
async def get_preferences(
    session: Session, user: CurrentUser
) -> dtos.NotificationPreferences:
    return await notifications.read_preferences(session, user)


@router.put("/preferences")
async def put_preferences(
    body: dtos.NotificationPreferences, session: Session, user: CurrentUser
) -> dtos.NotificationPreferences:
    return await notifications.write_preferences(session, user, body)


@router.post("/devices")
async def post_device(
    body: dtos.DeviceIn, session: Session, user: CurrentUser
) -> dtos.DeviceOut:
    return await notifications.register_device(session, user, body)


@router.delete("/devices/{device_id}", status_code=204)
async def delete_device(
    device_id: uuid.UUID, session: Session, user: CurrentUser
) -> Response:
    await notifications.remove_device(session, user, device_id)
    return Response(status_code=204)


@router.post("/devices/{device_id}/test")
async def post_test(
    device_id: uuid.UUID, session: Session, user: CurrentUser
) -> dtos.PushTestOut:
    return await notifications.send_test(session, user, device_id)
