# AGENTS.md

Amicus is an AI-enabled tracker for health expenses: what each visit or expense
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
- credentials of any kind: OpenRouter or Exa keys, OIDC secrets, encryption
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
- Per-user keys (OpenRouter, Exa) are stored encrypted, shown only by their last
  four characters, and never returned, logged or put in an error.

## AI and web search

- Models are reached only through OpenRouter zero-data-retention endpoints with
  `data_collection: deny`, on the signed-in User's own key. There is no operator
  key. Tests and dev use the stub model; tests refuse real model requests.
- Web search uses Exa on the User's own key, with no shared fallback key. A
  query never carries health details (names, dates, amounts, IDs, conditions,
  procedures, document text) unless the User explicitly asked for that search.
- The model proposes; a person confirms. Nothing is saved without confirmation.
