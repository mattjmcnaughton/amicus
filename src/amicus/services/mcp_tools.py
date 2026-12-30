"""The tools outside agents get over MCP, under their Entity's settings.

`read_profile` tells an agent what this Entity lets it do, and `read_change`
whether a change it asked for was applied. The read tools are the catalog
Amicus's chat uses (`services/tools`), under the Entity's `outside_access`:
with Summaries only its summary tools run, and the rest are refused with
`summaries_only`. The write tools come from `services/agent_writes`, under the
Entity's `outside_mode`.

A write's reply carries the saved record only with Full access; with Summaries
it carries its status and IDs, so a write can't be used to read records.
"""

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel, ConfigDict

from amicus import db
from amicus.mcp import Caller, Tools, ToolSpec
from amicus.services import agent_writes, tools
from amicus.services.errors import RejectionError


class NoArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReadChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    write_id: uuid.UUID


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


def _reply(caller: Caller, answer: dict[str, Any]) -> dict[str, Any]:
    result = answer["result"]
    reply = {"status": answer["status"], "write_id": answer["write_id"]}
    if caller.entity.outside_access == "full":
        reply["result"] = result
    elif isinstance(result, dict) and "id" in result:
        reply["id"] = result["id"]
    return reply


async def read_change(caller: Caller, a: ReadChange) -> dict[str, Any]:
    return _reply(
        caller,
        await agent_writes.read_write(caller.key_id, caller.entity.id, a.write_id),
    )


def _write(tool: agent_writes.WriteTool):
    async def run(caller: Caller, args: Any) -> dict[str, Any]:
        answer = await agent_writes.ask(
            tool,
            key_id=caller.key_id,
            user=caller.user,
            entity_id=caller.entity.id,
            mode=caller.entity.outside_mode,
            args=args,
        )
        return _reply(caller, answer)

    return run


def _read(tool: tools.ReadTool):
    async def run(caller: Caller, args: BaseModel) -> Any:
        if not tools.allowed(tool, caller.entity.outside_access):
            raise RejectionError(
                "summaries_only",
                "This Entity lets outside agents read only totals, plan progress"
                " and cost estimates. The person can allow Full access in Amicus's"
                " Settings.",
            )
        async with db.async_session() as session:
            ctx = tools.ReadContext(session, caller.user, caller.entity)
            return await tools.call(tool, ctx, args.model_dump(exclude_unset=True))

    return run


Handler = Callable[[Caller, Any], Awaitable[Any]]

SPECS: list[ToolSpec] = [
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
    ToolSpec(
        name="read_change",
        description=(
            "Whether a change you asked for is still open (waiting for the person),"
            " applied or declined."
        ),
        input=ReadChange,
        writes=False,
    ),
    *(
        ToolSpec(name=t.name, description=t.description, input=t.input, writes=False)
        for t in tools.READ_TOOLS
    ),
    *(
        ToolSpec(name=t.name, description=t.description, input=t.input, writes=True)
        for t in agent_writes.WRITE_TOOLS
    ),
]
HANDLERS: dict[str, Handler] = {
    "read_profile": read_profile,
    "read_change": read_change,
    **{t.name: _read(t) for t in tools.READ_TOOLS},
    **{t.name: _write(t) for t in agent_writes.WRITE_TOOLS},
}
INPUTS = {spec.name: spec.input for spec in SPECS}


async def call(caller: Caller, name: str, arguments: dict[str, Any]) -> Any:
    if name not in HANDLERS:
        raise RejectionError("unknown_tool", "There is no such tool. List the tools.")
    return await HANDLERS[name](caller, INPUTS[name].model_validate(arguments))


def outside_tools() -> Tools:
    return Tools(SPECS, call)
