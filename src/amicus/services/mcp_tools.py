"""The tools outside agents get over MCP, under their Entity's settings.

`read_profile` is theirs alone: it tells an agent what this Entity lets it do.
The shared read and write catalog (`services/tools`) joins it here once it
exists, with the outside agents' access setting and write mode applied.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel, ConfigDict

from amicus.mcp import Caller, Tools, ToolSpec
from amicus.services.errors import RejectionError


class NoArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


async def read_profile(caller: Caller, _: NoArguments) -> dict[str, Any]:
    entity = caller.entity
    full = entity.outside_access == "full"
    return {
        "email": caller.user.email,
        "entity": entity.name,
        # Patients' names are records too, so only with Full access.
        "people": entity.people if full else None,
        "outside_access": entity.outside_access,
        "outside_mode": entity.outside_mode,
    }


SPECS = [
    ToolSpec(
        name="read_profile",
        description=(
            "Who connected you, which Amicus Entity you reach, and what it lets you"
            " do: outside_access (summaries or full) and outside_mode (read_only,"
            " ask_first or apply_directly). Call it first."
        ),
        input=NoArguments,
        writes=False,
    ),
]
HANDLERS: dict[str, Callable[[Caller, Any], Awaitable[Any]]] = {
    "read_profile": read_profile
}


async def call(caller: Caller, name: str, arguments: dict[str, Any]) -> Any:
    spec = next((s for s in SPECS if s.name == name), None)
    if spec is None:
        raise RejectionError("unknown_tool", "There is no such tool. List the tools.")
    return await HANDLERS[name](caller, spec.input.model_validate(arguments))


def outside_tools() -> Tools:
    return Tools(SPECS, call)
