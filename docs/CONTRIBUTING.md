# Contributing

1. Use Python 3.11+ in `backend/`, install `.[dev]`, and run `pytest` plus `ruff check .`.
2. In `frontend/`, run `npm ci`, `npm run lint`, and `npm run build`.
3. Tie policy answers to retrieved articles; add a test when retrieval or response behavior changes.
4. Never commit `.env`, provider keys, customer information, or local SQLite databases.

