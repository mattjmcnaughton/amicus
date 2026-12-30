<img src="src/amicus/web/frontend/public/favicon.svg" alt="" width="64" height="64">

# Amicus

**Money back in your pocket. Time back on your calendar.**

A private, chat-first tracker for a family's health expenses: what each medical
visit cost, what the plan paid, how you paid (card, cash, HSA, FSA or insurance),
and the reimbursements that come back.

Drop in a bill, receipt or EOB and Amicus reads it, quotes where each figure came
from, and proposes the expense. Nothing is saved until you confirm. It then follows
the claim and the payment until the plan pays and your HSA or FSA pays you back.

**Amicus is in a private beta. [Request access at amicus.mattjmcnaughton.com](https://amicus.mattjmcnaughton.com/)**:
leave your email and an optional note. Already in? Sign in from the same page.

**For now, Amicus is meant to be self-hosted.** This repository is the whole app;
[run your own copy](#run-it-locally). Access requests help decide whether a hosted
version is worth running.

[![The Amicus landing page: "Money back in your pocket. Time back on your calendar." with the Request access form](docs/screenshots/landing-light.png)](https://amicus.mattjmcnaughton.com/)

- **Chat** about a bill, a claim or your plan. Attach a PDF or a photo, and confirm,
  edit or dismiss what Amicus proposes. "Why?" shows the page and line each figure
  was read from.
- **The Log** holds every visit and expense with its billed amount, plan paid and
  amount paid, the claim's status, and which reimbursements are pending or ready.
- **Plan coverage** is read from your Summary of Benefits and Coverage or Evidence
  of Coverage, so Amicus can tell you deductible and out-of-pocket progress per
  person and what a service is likely to cost.
- **Outside agents** such as Claude can connect over MCP, with the access you allow.
- **Coming soon**: denial management, preventive care checks, find care and prices,
  and an export for your HSA.

![Chat: Amicus reads a synthetic EOB and proposes an update to the Log](docs/screenshots/chat-light.png)

![The Log with Chat beside it](docs/screenshots/log-light.png)

The screenshots use synthetic data only; [docs/screenshots](docs/screenshots/README.md)
says how they were made.

## Privacy

Health and money are the two things people least want to hand over, so Amicus is
built to keep them:

- **Zero-retention AI.** Models are reached only through OpenRouter's
  zero-data-retention endpoints with `data_collection: deny`.
- **Your own key.** Each person uses their own OpenRouter key; there is no shared
  operator key. It is stored encrypted and shown only by its last four characters.
- **Encrypted documents.** Each uploaded file is encrypted with its own AES-256-GCM
  key, wrapped by a master key; chat messages, conversation titles and quoted lines
  are encrypted too. This is encryption at rest, not end to end: the server decrypts
  them to show you and to send to your own model.
- **Web search sends only a checked query.** Off until the owner turns it on, chat
  can then search the web through Exa, via OpenRouter on your key. The search request carries only a short general
  query, which Amicus refuses if it holds a name, amount, date or ID number,
  and the answer shows exactly what was searched. Exa is not zero-retention, so
  treat a query as public.
- **No telemetry.** No analytics, trackers or OpenTelemetry. Logs go to stdout and
  carry event names, IDs, counts and timings, never amounts, names, notes or
  document text.

**This repository is public and holds only synthetic data.** Read
[AGENTS.md](AGENTS.md) before contributing. Install the privacy hooks with
`uvx pre-commit install`; CI runs the same gitleaks and privacy scans and fails on
any finding.

## Connect an agent

Amicus is also an MCP server at `/mcp`, so an agent you already use can read your
expenses and plan and log new ones. Open **Settings › Outside agents**, pick your
agent, and follow the steps there. The snippets have your address and key filled in.

- **Claude app** (claude.ai, desktop, mobile): add a custom connector with the
  address `https://<your Amicus>/mcp`, then approve it on the Amicus page that
  opens. No key needed.
- **Claude Code**: create a key, then
  `claude mcp add --transport http amicus https://<your Amicus>/mcp --header "Authorization: Bearer <key>"`.
- **Amp**: create a key, then
  `printf %s '<key>' | amp mcp remote --personal add Amicus https://<your Amicus>/mcp --auth bearer --bearer-token-file -`.

Each key or connection reaches one Entity and can be revoked in the same place.
The Entity's owner decides what agents get. **Summaries**, the default, means
totals, deductible progress and cost estimates. **Full access** means every
record and document. Changes either wait for you (**Ask first**, the default), save
at once, or are refused. **An agent sends what it reads to its own AI provider**,
outside Amicus's zero-retention setup. [docs/api.md](docs/api.md) lists the tools.

## Run it locally

Amicus runs on seeded, synthetic data out of the box. You need Python 3.12+,
[uv](https://docs.astral.sh/uv/), Node 20+, pnpm, [just](https://just.systems/) and
Postgres (Docker works).

```sh
git clone https://github.com/mattjmcnaughton/amicus.git
cd amicus
uv sync --dev
pnpm --dir src/amicus/web/frontend install
cp .env.example .env          # development, acting as jordan@example.test
docker compose up -d postgres
uv run alembic upgrade head
uv run python -m amicus.seed  # synthetic fixtures only
just dev                      # API on :8000, frontend on Vite's port
```

Set `KEY_ENCRYPTION_KEY` and `DOCUMENT_MASTER_KEY` in `.env` first; `.env.example`
shows how to generate them. The default `MODEL=stub` is a deterministic model that
reads only the generated synthetic PDFs, so nothing leaves your machine.
[docs/development.md](docs/development.md) covers the rest, including tests.

Storybook shows every screen, including the landing page, on invented fixtures with
no backend: `just storybook-fe`.

## Running it for real

Production needs Auth0 (or any OIDC issuer) and an allowlist: only a verified email
in `OIDC_ALLOWED_EMAILS` can sign in. Anyone else lands on the public page and can
request access. Requests hold only an email and an optional note, are capped per
hour, and are never logged. Read and answer them where the app runs:

```sh
uv run python -m amicus.access_requests list
uv run python -m amicus.access_requests approve robin@example.test
```

Approving records the answer only. To let someone in, add their email to
`OIDC_ALLOWED_EMAILS` and redeploy.
