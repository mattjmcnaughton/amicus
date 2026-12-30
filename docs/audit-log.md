# Audit log

Amicus keeps one append-only log of who or what created, changed, confirmed,
discarded or deleted each record, and when. Settings → Activity shows it to an
Entity's members. It is modelled on Slate's audit log, without the values: an
entry holds IDs, an action, an actor, a time and the names of the fields that
changed, never a value, a name, a provider or document text.

## Where entries come from

Every write goes through a SQLAlchemy session, so the log is written in one
place, `src/amicus/audit.py`. An `after_flush` listener notes one entry per row
a flush created, changed or deleted, and `before_commit` inserts them in the
same transaction as the change. An entry exists exactly when its change does,
and a rolled-back request or savepoint leaves none.

A new model is logged without extra code once it is listed in `audit.LOGGED`,
folded into the record it belongs to in `audit.FOLDED` (a service line edit
reads "changed a claim: service lines"), or listed in `audit.NOT_LOGGED` with
the reason. `tests/unit/test_audit.py` fails on a model in none of them.

Bulk `insert()`, `update()` and `delete()` statements, upserts included, skip
the flush. A bulk write to a
logged table must pass `execution_options(audit=...)`: `"recorded"` when the
caller calls `audit.record(...)`, `"covered"` when another entry in the same
request already says it, or `"not_logged"` for bookkeeping. Without it the
statement raises.

## Who acted

The actor sits on `session.info`:

| Entry point | Actor | Set in |
| --- | --- | --- |
| Browser request | the person | `auth.current_user` |
| Sign-in, sign-out | the person | `services/auth.py` |
| What the model reads from an upload | `chat`, with whose chat it was | `services/chat.py` (`audit.acting`) |
| MCP write, Apply directly | the agent key or OAuth connection | `services/agent_writes.py` |
| MCP write, Ask first, applied by a person | the key asks, the person applies | `services/agent_writes.py` |
| A connection made by approving an app | the person who approved | `services/oauth.py` |
| A replayed refresh token revoking a connection | `system` | `services/oauth.py` |

Seeding turns the log off. Everything one request or MCP tool call wrote shares
a `group_id`, which the screen folds into one row.

Not logged: reads; token rotation and `last_used_at`; expired-row pruning; chat
messages and conversations (their own record); landing-page access requests and
admin bug reports (outside every Entity); push devices and the push job's sends.

## Privacy

Labels and names are looked up from the records when the screen asks
(`services/activity.py`), so a renamed provider shows its new name and a deleted
record shows none. The log stores no before or after values, so it cannot show a
diff or undo a change, unlike Slate's. Entries never go to stdout logs.

## Deletion and retention

- **Deleting a record keeps its entries.** They hold only its ID, which then
  points at nothing, so no health data stays behind.
- **Deleting an Entity deletes its entries**, and deleting a User deletes their
  own (sign-ins, AI key), by foreign-key cascade. A trigger refuses every other
  `UPDATE` or `DELETE` on `audit_events`.
- **Backups follow the deploy plan.** Entries live in the same Neon database as
  the records, so they stay in instant restore for 7 days and in weekly snapshots
  for up to 4 weeks after the Entity is deleted. A restore also rolls the log back
  to that point, together with the records.
- There is no separate retention window: an entry lasts as long as its Entity.
