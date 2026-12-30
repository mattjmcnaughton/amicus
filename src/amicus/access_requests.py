"""Operator only: read and answer the requests left on the landing page.

    uv run python -m amicus.access_requests list
    uv run python -m amicus.access_requests approve someone@example.test
    uv run python -m amicus.access_requests decline someone@example.test

Run it in a trusted terminal where the app runs. `list` prints one JSON line per
request, oldest first. Approving records the answer only: to let someone in, add
their email to OIDC_ALLOWED_EMAILS and redeploy.
"""

import argparse
import asyncio
import json

from amicus.db import async_session, engine
from amicus.services import access_requests


async def main(command: str, email: str | None) -> None:
    async with async_session() as session:
        if command == "list":
            for row in await access_requests.listed(session):
                print(
                    json.dumps(
                        {
                            "email": row.email,
                            "note": row.note,
                            "status": row.status,
                            "requested_at": row.created_at.isoformat(),
                        }
                    )
                )
        else:
            status = "approved" if command == "approve" else "declined"
            await access_requests.decide(session, email or "", status)
            print(status)
            if status == "approved":
                print("To let them in, add the email to OIDC_ALLOWED_EMAILS.")
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["list", "approve", "decline"])
    parser.add_argument("email", nargs="?")
    args = parser.parse_args()
    if args.command != "list" and not args.email:
        parser.error("approve and decline need an email")
    asyncio.run(main(args.command, args.email))
