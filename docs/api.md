# API

Amounts are integer cents. `plan_paid: null` means not known yet, never zero. Field names follow
[the glossary](glossary.md): CMS uniform glossary, EOB and IRS terms.
Errors are `{code, message}` with fixed text; they never echo submitted values.

Sign-in is OIDC (Auth0) with PKCE. Only a verified email on `OIDC_ALLOWED_EMAILS`
gets a session; the cookie holds a random token and the database only its digest.
Writes from a signed-in browser need `Origin` equal to `BROWSER_ORIGIN` and the
`X-CSRF-Token` from `/api/session`, or answer 403. A User's first sign-in claims a
User added by email who never signed in; a new User gets one Entity of their own.
With `ENVIRONMENT=development` and `DEV_USER_EMAIL` set, requests without a session
act as that seeded synthetic User. Everything except health, sign-in and requesting access answers
`401 not_signed_in` without a session (a test walks every operation). Production
refuses to start without the sign-in settings, or with `DEV_USER_EMAIL`.

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/healthz`, `/readyz` | Liveness; readiness checks the database |
| GET | `/api/auth/login`, `/api/auth/callback` | Start sign-in, and the issuer's redirect back |
| POST | `/api/auth/logout` | End the browser session |
| POST | `/api/access-requests` | No sign-in. `{email, note?, website}` from the landing page; always 202 `{requested: true}`, whether the email is new, already listed or `website` (a honeypot) is filled. 429 `too_many_requests` past `ACCESS_REQUESTS_PER_HOUR` (default 30) new requests across everyone. The operator answers with `python -m amicus.access_requests` |
| GET | `/api/session` | The User's email, reachable Entities with role, people and `checkin_schedule`, `csrf_token`, and `admin` (in `ADMIN_EMAILS`) |
| GET, POST | `/api/entities/{id}/expenses` | List (newest first) or create an expense |
| PUT, DELETE | `/api/entities/{id}/expenses/{expense_id}` | Edit or delete; an edit may not drop `amount_paid` below what is reimbursed |
| POST | `/api/entities/{id}/expenses/{expense_id}/reimbursements` | `{date, source: hsa\|fsa\|insurance, amount, pending}`; 422 `reimbursement_exceeds_paid` or `paid_from_account` |
| DELETE | `/api/entities/{id}/expenses/{expense_id}/reimbursements/{rid}` | Remove a reimbursement |
| PUT, DELETE | `/api/entities/{id}/expenses/{expense_id}/claim` | Record or remove the claim (`status`, `claim_number`, `filed_by`, dates, `denial_reason`); each expense also returns `lifecycle` with its claim, payment and reimbursement status and next step |
| POST | `/api/entities/{id}/people` | `{name}`: add a patient (409 `person_exists`, case-insensitive) |
| PUT, DELETE | `/api/entities/{id}/people/{name}` | Rename everywhere (expenses and plan coverage), or remove a patient no expense or plan names (409 `person_in_use`) |
| PUT | `/api/entities/{id}/checkin-schedule` | `{weekday: 0–6 (Monday 0), hour: 0–23, time_zone}` (IANA name): when the weekly check-in is due. Default Saturday 9:00 `America/New_York`; only the owner may PUT (403); 422 `invalid_time_zone` |
| GET | `/api/entities/{id}/checkin` | The current weekly check-in and the seven before it: `checkin_on`, the week of dates of service it covers, `state` (`upcoming`, `due`, `overdue`, `missed`, `done`) and each person's `status` (`not_answered`, `no_visits`, `visits_recorded`, from visits dated in the week) |
| PUT, DELETE | `/api/entities/{id}/checkin/{date}/people/{name}` | Answer "No visits" for a person, or clear it. Only check-ins that have started (422 `not_scheduled`); 404 for a name not on the Entity. Record a visit with `POST /visits` instead |
| GET, POST | `/api/entities/{id}/members` | List; the owner adds a member by email (403 for members) |
| DELETE | `/api/entities/{id}/members/{user_id}` | The owner removes a member, or a member leaves |
| GET, PUT, DELETE | `/api/model-key` | The User's own OpenRouter key: PUT `{key}` checks it with OpenRouter and stores it encrypted; responses carry only its last four characters (`hint`) |
| GET, POST | `/api/entities/{id}/conversations` | List or start the User's conversations |
| GET | `/api/entities/{id}/conversations/{cid}` | Messages, each with its document, `proposals` (every proposal the reply made: one per claim an EOB lists, in document order) and `proposal` (the first, or null). An answer has `citations` (`kind` claim, visit, plan, provider, term, document or web; a web citation's `href` is the page) and `web_searches`, the queries it sent to the web. While web search is off, an answer that wanted it offers a `web_search` action |
| POST | `/api/entities/{id}/conversations/{cid}/messages` | Multipart `text` and optional `file` (PDF, PNG or JPEG, up to 10 MB; 415 `unsupported_file`). A document becomes a proposal, or one per claim when an EOB lists several; the response adds `proposals`, all this post made. A PDF over 300 pages is refused (413 `too_many_pages`), as is one that cannot be read (415 `unreadable_pdf`). A question is answered from figures Amicus computes |
| POST | `/api/entities/{id}/proposals/{pid}/confirm` | `{edits}`; creates or updates the expense, attaches the document, adds any reimbursement. 409 `already_decided` |
| POST | `/api/entities/{id}/proposals/{pid}/discard` | Saves nothing |
| GET | `/api/entities/{id}/documents/{did}/file` | The stored file, `Cache-Control: private, no-store` |
| GET | `/api/entities/{id}/spending?year=` | Out of pocket (amount paid less insurance reimbursements received) and total (plus plan paid) for each person and month of the year by date of service, the family's sum, `months_elapsed`, `waiting_for_eob`, and each yearly figure's rank against national MEPS percentiles (people, or families of the same size); `year` defaults to this year |
| GET | `/api/entities/{id}/plans` | Plans with accumulators, cost shares, deadlines and provenance |
| PATCH | `/api/entities/{id}/plans/{plan_id}` | `{target: plan\|accumulator\|cost_share\|deadline, target_id, field, value}`; marks the field edited. The health FSA dates `fsa_plan_year_end`, `fsa_grace_period_end` and `fsa_run_out_date` are entered here, never extracted |
| POST | `/api/entities/{id}/plans/{plan_id}/confirm` | Needs the plan year and covered people on the Entity |
| DELETE | `/api/entities/{id}/plans/{plan_id}` | Discard a plan |
| GET | `/api/entities/{id}/coverage` | Deductible and out-of-pocket progress per covered member under each confirmed plan, derived from the Log |
| GET | `/api/entities/{id}/visits/{visit_id}/prep` | What to sort out before a visit (`services/visit_prep.py`), from its `provider_id`, `category` and the confirmed plan covering its date: `network` (`in`, `out` or `unknown`, from that provider's latest claim under the same plan), `estimate_total`, `deductible_remaining` and `oop_remaining` (cents or null), `sections` (`network`, `cost`, `authorization`, optional `referral` and `preventive`, each with `status` `ok`\|`act`\|`unknown`\|`info`, `headline`, `details` and the glossary `term` its title names), and `ask_provider`, `ask_insurer`, `bring` and `cant_know` |
| GET, PUT | `/api/entities/{id}/agent-settings` | What outside agents (MCP) may do: `{outside_access: summaries\|full, outside_mode: read_only\|ask_first\|apply_directly}`. Defaults Summaries and Ask first; only the owner may PUT (403) |
| GET, POST | `/api/entities/{id}/agent-keys` | The User's own agent keys and connected apps for this Entity. POST `{name}` returns the key (`amk_…`) once; later only its last four characters (`hint`). At most 10 keys (409 `too_many_keys`) |
| DELETE | `/api/entities/{id}/agent-keys/{key_id}` | Revoke a key or connection; it stops working on the next request |
| GET | `/api/entities/{id}/agent-writes` | Changes outside agents asked for that wait for a person (Ask first), oldest first |
| POST | `/api/entities/{id}/agent-writes/{write_id}/apply` | Runs the change as the person who applies it. The rules' refusal (such as 422 `reimbursement_exceeds_paid`) leaves it open; 409 `already_decided` once answered |
| POST | `/api/entities/{id}/agent-writes/{write_id}/decline` | Saves nothing |
| GET | `/api/notifications/config` | `{public_key}`: the VAPID key a browser subscribes with; 404 `push_not_configured` without `VAPID_PRIVATE_KEY` |
| GET, PUT | `/api/notifications/preferences` | `{checkin_due, checkin_reminder, deadlines}`, each on until turned off; for every Entity the User reaches |
| POST | `/api/notifications/devices` | The browser's `PushSubscription.toJSON()` (`{endpoint, keys: {p256dh, auth}}`); returns `{id}`. Upserts on the endpoint; 422 `push_endpoint_not_allowed` or `push_keys_invalid` |
| DELETE | `/api/notifications/devices/{device_id}` | Remove one of the User's Devices (404 for anyone else's) |
| POST | `/api/notifications/devices/{device_id}/test` | Send "Notifications are on for this device." to it: `{outcome: delivered\|gone\|error\|disabled}` |

The model proposes; a person confirms. Every proposed value carries provenance:
`{document_id, page, quote, confidence, status: proposed|confirmed|edited}`.
Nothing changes in the Log or a plan, and an unconfirmed plan answers no
questions, until a person confirms.

An Entity or expense the User cannot reach answers 404.

## Bug reports

Admins (`ADMIN_EMAILS`, checked on every request) file notes about Amicus itself
from any screen. Reports stay in Amicus: nothing goes to GitHub, a model or any
other service, and logs never hold a note. Everyone else gets 404 on every route,
even for a malformed body. Browser only: no agent tool reaches them.

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/bug-reports` | The admin's own reports, newest first (at most 200) |
| POST | `/api/bug-reports` | `{kind: bug\|idea\|fix, note, context}` |
| PATCH | `/api/bug-reports/{id}` | `{status: open\|done\|wont_do}`; `resolved_at` is set unless open |

The note (up to 2000 characters) is the only free text, and it can hold
whatever the admin types, including health details. `context` takes only
`screen`, `build`, `viewport`, `user_agent`, the last 20 API calls as method,
path (no query string), status and `ms`, and the class names of the last 10
uncaught errors. Any other field is a 422 and nothing is kept. Before storing,
Amicus replaces each path with the template of the route it matched, such as
`/api/entities/{entity_id}/people/{name}`, from its own routes, and drops a path
no route matches; a screen it doesn't know is stored as `other`. A stored report
holds no IDs, names or amounts outside the note, and a new route or screen needs
no change here.

## Notifications

Web Push to the web app (installed on the iPhone Home Screen, or any browser),
ported from Accanto: an RFC 8291 `aes128gcm` and RFC 8292 VAPID sender that posts
only to Apple, Google, Mozilla and Microsoft push services, with no redirects or
retries. A Device is a browser's push subscription, registered by its signed-in
User; agent keys reach only `/mcp`, so they cannot register or test one. The
endpoint is a capability: never logged, returned or put in an error. A Device the
push service reports gone (404 or 410) is removed.

`python -m amicus.jobs.tick` (the Box's `jobs` service) sends, for each User with
a Device and each Entity they own or are a member of, at or after the Entity's
check-in hour in its time zone:

- `checkin_due` on the check-in day while anyone has not answered: "Weekly
  check-in: did anyone have an appointment or visit this week?"
  It adds the week's counts from `services/nudges.py`, such as "2 claims have
  waited over 30 days for insurance." and "1 bill is ready to pay."
- `checkin_reminder` two days later if anyone still has not: "Weekly check-in:
  N people still need an answer."
- `deadlines` on the day a claim filing or appeal deadline is 30, 14 or 3 days
  away, or a confirmed plan's FSA run-out date is 60, 30 or 7 days away: "1
  appeal deadline is within 14 days." It opens the Log.

Each kind goes at most once per User, Entity and local date: the send is claimed
in `notification_sends` before delivery. Lock screens are public, so the text is
counts only, never a name, provider, amount, date or anything typed. A link opens
`/?checkin=1` (with `&e={entity_id}` for a User with several Entities); the test
opens `/?tab=settings`. `just vapid-keys` prints a key pair; without
`VAPID_PRIVATE_KEY` nothing is sent. `PUSH_RECORD_FILE` (loopback
`BROWSER_ORIGIN` only) writes payloads to a file instead, for local tests.

## Outside agents

`POST /mcp` is a stateless Streamable HTTP MCP server for outside agents, with an
agent key or an OAuth access token as the Bearer token. Each tool runs for the
token's User on its one Entity, under that Entity's agent settings. A request
with an `Origin` header gets 403; a missing, revoked or expired token gets 401
with `WWW-Authenticate` naming `/.well-known/oauth-protected-resource/mcp`.
Refusals are a code plus fixed text. Logs carry the tool name, Entity and key
IDs, the status and `ms`, never arguments or results. Today it offers
`read_profile`, `read_change` and the write tools: `add_provider`,
`update_provider`, `add_visit`, `update_visit`, `add_claim`, `update_claim`,
`set_claim_status`, `set_service_lines`, `record_payment` and
`add_reimbursement`. Each calls the same service as its route and takes a
`request_id` the agent chooses; a retry with the same ID and arguments returns
the first answer, and other arguments get `conflict`. Read only refuses writes
with `read_only`; Ask first stores them open (`status: open`) for a person to
apply or decline; Apply directly saves them at once. A write's reply includes
the saved record only with Full access.

The read tools are the same catalog Amicus's chat uses (`services/tools`). With
Summaries only `plan_progress`, `estimate_cost`, `spending_totals`,
`explain_term` and `explain_billing_code` run; `find_claims`, `read_claim`,
`find_visits`, `read_visit`, `read_plans`, `list_providers`, `list_proposals`,
`read_document` and `prepare_for_visit` need Full
access and are otherwise refused with `summaries_only`. `read_document` with
`include_file` returns the file as its own content block, an image or a PDF
resource (`amicus://documents/{id}`), and leaves it out of the structured result.

An agent key works only for its User and Entity, and only while the User's email
is on the sign-in allowlist and the User can still reach the Entity. Only the
key's SHA-256 digest is stored. No agent tool can reach keys, connections or
agent settings.

## OAuth

How an app such as claude.ai connects to `/mcp`, ported from Praystill. Public
clients with PKCE S256, one scope (`mcp`), identified by a Client ID Metadata
Document. Approving names the Entity the connection may reach; a connection then
works like an agent key. Codes, access tokens and refresh tokens are stored only
as digests. Access tokens last an hour and refresh tokens 90 days from their last
use; a replayed code or replaced refresh token revokes the connection.

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/.well-known/oauth-protected-resource`, also with `/mcp` | The MCP server and its authorization server |
| GET | `/.well-known/oauth-authorization-server` | The endpoints below and what they support |
| GET | `/oauth/authorize` | Checks the app, then redirects to the consent page `/connect/{id}`, or to `/connect/error?code=` |
| POST | `/oauth/token` | Redeems a code or refresh token, form-encoded |
| GET | `/api/oauth/requests/{id}` | Who is asking, for the consent page. Only the browser that started it: 403 elsewhere, 409 once answered, 410 after 10 minutes |
| POST | `/api/oauth/requests/{id}/approve` | `{name, entity_id}`: connects the app to one Entity. At most 10 an hour |
| POST | `/api/oauth/requests/{id}/deny` | Refuses it |
