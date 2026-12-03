# SupportBot

A customer-support assistant workspace with grounded demo replies, a curated knowledge base, conversation history, feedback, usage analytics, and an optional LLM provider.

![SupportBot dashboard](docs/screenshots/supportbot-dashboard.png)

## Features

- Customer chat retrieves relevant paragraphs from your help center and shows its sources.
- Optional OpenAI chat-completions integration; provider credentials stay on the FastAPI server.
- Without an API key, deterministic grounded replies cite matching policies; unknown questions are handed off instead of guessed.
- Admin dashboard with conversation queue, feedback metrics, article coverage, and usage trends.
- Conversation history, open/resolved status, and article storage through PostgreSQL or local SQLite.
- Add approved text articles directly from the dashboard.
- Responsive desktop and mobile layouts with API offline, loading, empty, and error states.

## Stack

Python 3.11+, FastAPI, SQLAlchemy, PostgreSQL, optional OpenAI API; Next.js, React, TypeScript.

## Run locally

Backend:

```sh
cd backend
python -m venv .venv
# Activate the environment, then:
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

Frontend in a second terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open <http://localhost:3000>. The API defaults to SQLite and seeds fictional store policies and sample conversations. Set `DATABASE_URL` to a PostgreSQL DSN to use PostgreSQL. Copy `backend/.env.example` to `backend/.env` for local settings. To enable paid AI requests, add `OPENAI_API_KEY` and optionally `OPENAI_MODEL` to the backend environment. No API key is required for grounded demo mode.

## Public browser demo

When the API is unavailable, the dashboard uses a synthetic help center and conversation inbox saved in the visitor's browser. Replies quote matching approved articles and show their sources; visitors can add articles, create conversations, rate replies, and resolve threads. This mode does not call an AI service or send data to the Python API. Use synthetic content only. The full FastAPI application remains available through the local setup above.

## Checks

```sh
cd backend
pip install -e ".[dev]"
pytest
ruff check .
```

```sh
cd frontend
npm ci
npm run lint
npm run build
```

GitHub Actions runs Python tests and lint plus frontend lint and a production build.

## Data and safety notes

The included policies and sample conversations are fictional. The API has no authentication, rate limiting, or tenant isolation, so keep it on a trusted local machine until those controls are implemented. Configure an LLM key only when you want customer messages and retrieved knowledge passages sent to that provider. Never enter passwords or full card details in the demo chat.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).

