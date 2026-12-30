"""The tick runs every step: a failure or timeout is logged and the next runs."""

import asyncio

from amicus.jobs.tick import run_steps


def test_a_failed_or_slow_step_does_not_skip_the_next():
    ran = []

    async def broken():
        raise RuntimeError("synthetic failure")

    async def slow():
        await asyncio.sleep(1)
        return {}

    async def fine():
        ran.append("fine")
        return {"notified": 0}

    steps = [("broken", broken), ("slow", slow), ("fine", fine)]
    assert asyncio.run(run_steps(steps, timeout=0.05)) == 1
    assert ran == ["fine"]
    assert asyncio.run(run_steps([("fine", fine)], timeout=1)) == 0
