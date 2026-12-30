"""Run one finite tick of scheduled steps: ``python -m amicus.jobs.tick``.

Ported from Accanto's jobs/tick.py. Each step is independent and has its own
deadline: a step that fails or runs out of time is logged and the next step
still runs. The exit status is 1 when any step failed, so the scheduler can see
it. The tick starts no HTTP server.

A step is an async function returning counts. Logs carry the step name, counts,
outcome and error type only, never a message or traceback.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Sequence

import structlog

from amicus import db
from amicus.logging import configure_logging

log = structlog.get_logger(__name__)

STEP_TIMEOUT_SECONDS = 300.0
TickStep = tuple[str, Callable[[], Awaitable[dict[str, int]]]]


async def run_steps(steps: Sequence[TickStep], *, timeout: float) -> int:
    """Run every step in order; one failure or timeout cannot skip the next."""
    failed = False
    log.info("job_tick_started", steps=len(steps))
    for name, step in steps:
        started = time.perf_counter()
        try:
            async with asyncio.timeout(timeout):
                counts = await step()
            outcome = "failed" if counts.get("failed") else "succeeded"
            failed |= outcome == "failed"
            log.info(
                "job_tick_step",
                step=name,
                outcome=outcome,
                counts=counts,
                ms=round((time.perf_counter() - started) * 1000),
            )
        except Exception as error:
            failed = True
            log.warning(
                "job_tick_step",
                step=name,
                outcome="failed",
                error=type(error).__name__,
                ms=round((time.perf_counter() - started) * 1000),
            )
    log.info("job_tick_finished", failed=failed)
    return int(failed)


async def notifications() -> dict[str, int]:
    """Push the weekly check-in and its reminder once, when due."""
    from amicus.services.notifications import send_due

    return await send_due(db.async_session)


STEPS: list[TickStep] = [("notifications", notifications)]


async def main() -> int:
    configure_logging()
    try:
        return await run_steps(STEPS, timeout=STEP_TIMEOUT_SECONDS)
    finally:
        await db.engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
