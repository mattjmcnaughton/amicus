# Screenshots

Captured on December 30, 2026 from the production frontend build served by the API
in development mode, against the synthetic seed (`uv run python -m amicus.seed`,
Example Household, acting as `jordan@example.test`), in a fresh browser profile.
They contain no personal health or financial data. Never capture them from a real
workspace.

Captures are 1280 × 800 (phone 390 × 844) at 2x, with metadata stripped and colors
reduced to 256. The development-only "synthetic data only" strip at the top of the
app was removed from the page before capture, and the Log in `log-light.png` is
scrolled down to its visits; nothing else was changed.

| File | What it shows |
| --- | --- |
| `landing-light.png`, `landing-phone.png` | The signed-out landing page; every figure on it is invented |
| `chat-light.png` | Chat after attaching the generated `fixtures/synthetic/eob-harborline-counseling.pdf` with the stub model |
| `log-light.png` | The same conversation beside the Log |

The landing page's tour images in `src/amicus/web/frontend/public/screenshots/` are
derived from `chat-light.png` and `log-light.png` by
`scripts/render_landing_shots.sh`; rerun it after retaking either.
