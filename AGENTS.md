# AGENTS.md

Amicus is an AI-enabled tracker for health expenses: what each medical expense
was, how it was paid (card, cash, HSA, FSA or insurance), and reimbursements as
separate linked records.

## Privacy comes first: this repository is public

The owner will keep real health and financial records in Amicus. **Only
synthetic data may ever be committed.** Everything in Git, and everything pasted
into a PR, issue or thread about it, must be invented for the purpose: source,
tests, fixtures, seeds, sample PDFs, Storybook mocks, docs, screenshots,
recordings, logs, task notes, PR text and commit messages.

Never commit, screenshot or paste, even "anonymized" or with names changed:

- real visits, expenses, providers, pharmacies, insurers, plans, people, dates
  of service or amounts, or examples derived from them;
- member, subscriber, policy, group, claim or account numbers, NPIs, tax IDs,
  SSNs, diagnosis or procedure codes tied to a real person;
- uploaded files (receipts, bills, EOBs, benefits summaries), exports, CSVs,
  database dumps, HAR files, API responses, model prompts or replies, or logs
  from any running instance;
- credentials of any kind: OpenRouter or other API keys, OIDC secrets, encryption
  keys, connection strings, tokens, `.env` files;
- personal contact details. Use `@example.test` emails and `555-01xx` phone
  numbers.

Synthetic data rules:

- Make it obviously fictional: invented names (Jordan, Casey, Robin Example),
  providers such as "Willowbrook Dermatology", insurers such as "Example Mutual
  Health", IDs that start with `EX-` or `SYN-`, addresses on "Example Parkway".
- Synthetic seed data lives in `fixtures/synthetic/`. Sample PDFs are generated
  by a committed script into that directory so their provenance can be checked;
  never add a hand-made or downloaded document.
- **No real data while Amicus runs only in orbs.** Develop and test with seeded
  fake data only. A running instance, local or deployed, is tested only with
  seeded fake data, and screenshots or recordings come only from a synthetic
  workspace in an isolated browser profile.
- Keep any private working data outside the checkout. `.gitignore` is a
  backstop, not the control.

Before committing:

- Stage explicit paths and read the staged diff. Never `git add -A` blindly.
- `scripts/privacy_scan.py --staged` and gitleaks run as pre-commit hooks
  (`pre-commit install`) and as a blocking CI job (`.github/workflows/privacy.yml`).
  They catch obvious mistakes only: they cannot recognise a real amount or
  provider, so review the provenance of every example.
- If a scan flags a real-looking value that is synthetic, change the value to an
  obviously fictional one rather than allowlisting it. Use the inline marker
  `privacy-scan: allow` only for scanner patterns and their tests.
- A deletion commit does not remove leaked data from history. If real data is
  found, stop, do not push, and ask the owner before any history rewrite.

## Logs, telemetry and secrets

The approved privacy plan applies (no OpenTelemetry or Logfire; logs to stdout).

- Logs carry a constant event name plus IDs, counts, statuses, error types or
  codes and `ms`. Never log request or response bodies, file contents,
  extracted text, model prompts or replies, search queries or results, amounts,
  descriptions, provider or person names, exception messages or tracebacks.
- Keep uvicorn access logs off; query strings can carry OIDC codes.
- Per-user OpenRouter keys are stored encrypted, shown only by their last four
  characters, and never returned, logged or put in an error. There is no Exa
  key: web search runs through OpenRouter on that same key.
- The audit log (`src/amicus/audit.py`, `docs/audit-log.md`) records every write
  through the session: IDs, actions, actors, times and changed field names, never
  values. A new model goes in `LOGGED`, `FOLDED` or `NOT_LOGGED`, and a bulk
  `insert()`/`update()`/`delete()` on a logged table needs `execution_options(audit=...)`.

## AI and web search

- Models are reached only through OpenRouter zero-data-retention endpoints with
  `data_collection: deny`, on the signed-in User's own key. There is no operator
  key. Tests and dev use the stub model; tests refuse real model requests.
- Web search is chat's `search_web` tool (`src/amicus/services/web_search.py`):
  Exa through OpenRouter's web search server tool, on the User's own OpenRouter
  key, in a request whose only input is the query. OpenRouter's zero-data
  retention does not cover Exa, which may keep queries. `check_query` refuses,
  in code, any query with a person's or the household's name, an amount, a
  date, an email or phone number, or an ID, even when the User asks; keep it
  that way and add a test for each new kind of detail. Conditions and
  procedures go in a query only when the User asked about them. Chat shows every
  query sent. Search is off until the Entity's owner turns it on in Settings,
  beside a warning that Exa may keep queries. MCP does not get the tool.
- The model proposes; a person confirms. Nothing is saved without confirmation.

## Development

Python web application (scaffolded from the `python-web` template) using
FastAPI, uvicorn, uv, ruff, ty and pytest, with a React frontend in
`src/amicus/web/frontend/` (from `frontend-react`). Postgres runs locally with
`docker compose up -d postgres` and holds seeded synthetic data only.

| Command | Purpose |
| ------- | ------- |
| `just privacy` | Scan tracked files for credentials and personal data |
| `just fmt` / `just fmt-fix` | Check or fix formatting (backend + frontend) |
| `just lint` / `just lint-fix` | Check or fix linting (backend + frontend) |
| `just typecheck` | Type check (backend + frontend) |
| `just test-unit` | Unit tests (backend + frontend) |
| `just test-integration` / `just test-e2e` | Integration and end-to-end tests |
| `just test-external` | Tests that reach external services |
| `just gate` | Pre-push check: privacy + fmt + lint + typecheck + unit tests |
| `just gate-expensive` | gate + integration + e2e |
| `just dev` / `just dev-be` / `just dev-fe` | Dev servers |
| `just storybook-fe` | Storybook on synthetic fixtures, no backend |

Most targets have `-be` and `-fe` variants.

```
src/amicus/
  app.py            # FastAPI app factory
  config.py         # pydantic-settings config
  logging.py        # structlog setup
  routers/          # HTTP endpoints (health.py: /healthz, /readyz)
  controllers/      # Request orchestration
  services/         # Business logic
  dtos/             # Pydantic request/response models
  db.py             # Async engine and session
  models/           # SQLAlchemy models
  repositories/     # Data access
  web/serve.py      # Static file serving for production
  web/frontend/     # React app; Storybook stories in src/stories/
tests/              # unit/, integration/, e2e/
fixtures/synthetic/ # Synthetic seed data and generated sample documents
```

- Name fields, labels and prompts with the industry terms in `docs/glossary.md`
  (CMS uniform glossary, EOBs, IRS Publications 969 and 502).
- Layering: routers -> controllers -> services -> repositories.
- DTOs are Pydantic models for API I/O, always separate from DB models.
- Use `@pytest.mark.external` for tests that hit external services.
- Storybook stories read only `src/stories/mocks/` fixtures, which are invented.
- Read `docs/architecture.md` before adding modules and `docs/development.md`
  for environment setup.
