# Development

## Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- [just](https://just.systems/)
- [Docker](https://www.docker.com/) (for dependencies)
- [Node.js](https://nodejs.org/) 20+ and [pnpm](https://pnpm.io/) (for frontend)

## Setup

```sh
# Install backend dependencies
uv sync --dev

# Copy environment file
cp .env.example .env

# Install frontend dependencies (after scaffolding)
cd src/amicus/web/frontend && pnpm install
```

## Frontend Scaffolding

The frontend is scaffolded separately using the `frontend-react` Copier template:

```sh
copier copy --trust path/to/templates/frontend-react src/amicus/web/frontend
```

## Database

```sh
# Start Postgres
docker compose up -d

# Run migrations
uv run alembic upgrade head
```

## Running Locally

```sh
# Start both dev servers
just dev

# Or start separately
just dev-be   # Backend at http://localhost:8000
just dev-fe   # Frontend dev server
```

The API will be available at `http://localhost:8000`. Interactive docs at `http://localhost:8000/docs`.

The TanStack Router and Query devtools are off by default, because their buttons
sit over the phone's tabs and the chat's Send. Turn them on for a session with
`VITE_DEVTOOLS=1 just dev-fe`. They never reach a production build.

## Common Tasks

```sh
# Format and lint (backend + frontend)
just fmt-fix
just lint-fix

# Backend only
just fmt-fix-be
just lint-fix-be

# Frontend only
just fmt-fix-fe
just lint-fix-fe

# Type check
just typecheck

# Run tests
just test-unit
just test-all

# Full pre-push check
just gate

# Full check including integration and e2e
just gate-expensive
```

## Testing

Tests are organized by type:

- `tests/unit/` — fast, isolated tests
- `tests/integration/` — tests with real dependencies
- `tests/e2e/` — end-to-end tests

Use `@pytest.mark.external` for tests that hit external services. These run via `just test-external`.

## Docker

```sh
# Build image
docker build -t amicus .

# Run container
docker run -p 8000:8000 amicus
```

## Running Amicus locally (synthetic data only)

```sh
cp .env.example .env                 # ENVIRONMENT=development, DEV_USER_EMAIL=jordan@example.test
docker compose up -d postgres        # or any local Postgres on 127.0.0.1:5433
uv run alembic upgrade head
uv run python -m amicus.seed         # loads fixtures/synthetic/seed.json (dev/test only)
just dev                             # API on :8000, Vite proxies /api to it
```

To act as another seeded User, change `DEV_USER_EMAIL` (`casey@example.test` is a
member of Example Household; `lee@example.test` is not) and restart the API.

### Trying /mcp with a real agent

Create a key in Settings › Outside agents (pick Claude Code or Amp), then check
that the client connects and lists the tools. Use a throwaway settings file so
your own agent config is untouched:

```sh
claude mcp add --transport http amicus http://localhost:8000/mcp --header "Authorization: Bearer amk_…"
claude mcp list                      # amicus: … ✔ Connected
echo '{"amp.mcpServers":{"amicus":{"url":"http://localhost:8000/mcp","headers":{"Authorization":"Bearer amk_…"}}}}' > /tmp/amp-amicus.json
amp --settings-file /tmp/amp-amicus.json mcp doctor amicus   # connected (N tools: …)
```

OAuth (the Claude app's path) needs the client's metadata document at a public
HTTPS address, so try it on a deployment. Locally, `tests/integration/test_oauth.py`
covers the flow.

### Model, keys and uploads

`MODEL=stub` (the default) is a deterministic model that reads only the generated
synthetic PDFs; nothing leaves Amicus, and the app refuses to start with it in
production. Any other value is an OpenRouter model id, called on each User's own
key with `provider: {zdr: true, data_collection: "deny"}`. Saving a key needs
`KEY_ENCRYPTION_KEY`, a Fernet key. `THINK_HARDER_MODEL` (default
`anthropic/claude-sonnet-5.6`) is the stronger model a person can switch on in
chat with "Think harder", for one question or the rest of a conversation, on the
same key and routing. It answers questions only; documents are always read by
`MODEL`. Its replies are marked `thought_harder` and cost about 60 times more
than `openai/gpt-6-luna`'s. Claude's zero-retention endpoints (Vertex and
Bedrock) accept only `tool_choice` `auto` and `none`.

Chat can search the web once the Entity's owner turns it on in Settings (`web_search` on
`/chat-settings`, off by default; while off, the answer offers the setting).
Then (`services/web_search.py`) the model calls
`search_web`, Amicus checks the query (no names, amounts, dates or IDs), and
one OpenRouter request on the User's key runs the `openrouter:web_search` server
tool with `engine: exa` and `max_uses: 1`; results come from its `url_citation`
annotations. Each search costs about $0.007 plus a short `MODEL` request, even in
Think harder; at most 2 run per answer. With `MODEL=stub`, "Search the web for
X" searches X as typed and returns pages on `example.test`, so tests can try
to leak details. The `web_` cases in `scripts/eval_assistant.py` check a real
model's queries against the question's own personal details.

```sh
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Uploads are stored in Postgres, sealed (`services/crypto.py`): each file has its
own AES-256-GCM key, wrapped by `DOCUMENT_MASTER_KEY`, a key in the same format.
Chat messages, conversation titles and provenance quotes are sealed with it too,
as is each PDF page's own text layer (`document_pages`), read locally with pypdf.
Generate a development key the same way; a production key is made on the owner's
own computer. To rotate, move the old key to `DOCUMENT_MASTER_KEY_PREVIOUS` and
raise `DOCUMENT_MASTER_KEY_VERSION`. `KEY_ENCRYPTION_KEY` takes a comma-separated
list during its own rotation, newest first.

A real model gets a PDF's page text, in chunks of at most 10 pages or about
30,000 characters, 8 at a time (`services/llm.py`); only pages without a text layer go to it,
as a PDF of just those pages. PDFs over 300 pages are refused. Images go to it
downscaled to 2000 px on the longest side; stored images are capped at 4000 px.

The sample PDFs in `fixtures/synthetic/` are generated, never
hand-made: `uv run python scripts/generate_synthetic_pdfs.py` reproduces them byte
for byte, and `tests/unit/test_synthetic_pdfs.py` fails if they drift.

Integration tests reseed a disposable database from `AMICUS_TEST_DATABASE_URL`
(default `postgresql+asyncpg://postgres:postgres@127.0.0.1:5433/amicus_test`):
`just test-integration`. `tests/integration/test_log_privacy.py` fails if synthetic
canary values reach server output or error responses.
