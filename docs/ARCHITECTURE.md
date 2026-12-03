# SupportBot Architecture

FastAPI validates chat requests and stores help articles, conversations, messages, and feedback through SQLAlchemy. SQLite is the local default; `DATABASE_URL` can select PostgreSQL. Each customer message is ranked against help-center paragraphs and the best passages are returned as visible citations. An OpenAI API call is optional and only runs when the backend has an API key. Without a key, the API returns a deterministic quoted answer; when no relevant passage exists it offers a human handoff instead of inventing policy.

The Next.js dashboard reads aggregate metrics, conversation history, and article records through a small JSON API. API credentials never enter browser code. The demo has no authentication or tenant isolation, so keep it on a trusted machine until those controls are added.

