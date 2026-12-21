# SupportIQ – AI Customer Support Intelligence

SupportIQ helps a support team handle tickets, answer customers with AI and see how they are doing.
AI can suggest a refund or a cancellation, but **only a person can approve one**.

![Overview page with demo data](docs/images/overview.png)

## What it does

| Page | What you can do there |
|---|---|
| Overview | See satisfaction, response time, backlog, topics and customer health |
| Tickets & Cases | Search, assign, escalate and answer tickets; approve refunds and cancellations |
| AI Chatbot & Voice | Chat by text or voice, with answers that show their sources |
| Sentiment Analysis | Find unhappy customers and those at risk |
| Knowledge Base | Add the PDF, TXT and MD files that the chatbot may answer from |
| Agent Performance | Compare results of the team and of AI |
| Reports | View five reports and download them as CSV |
| Settings | Manage accounts and roles, and read security checks and the audit log |

The chatbot answers only from the knowledge base. If it finds nothing, it passes the chat to a person:

![Chatbot answering with a source and sending a refund request for approval](docs/images/chatbot.png)

## Why it is safe to let AI help

- The AI can only read and decide. It cannot reach the database or the order system.
- A refund or cancellation needs a second person, and nobody can approve their own request.
- Messages are checked for attempts to manipulate the AI. If that check fails, no action is allowed.
- Emails, phone numbers and card numbers are hidden before text goes to the AI provider.
- Every decision and every refusal is written to an audit log that cannot be edited.

## Built with

- **Website:** React, TypeScript, Vite, Tailwind CSS and Recharts
- **Server:** Python, FastAPI, SQLAlchemy and Alembic
- **Data:** PostgreSQL, and ChromaDB for searching articles by meaning
- **AI:** LangGraph, LangChain and models from Groq or any OpenAI-compatible provider

## What is not real, or not done

- Refunds and cancellations are **simulated**, or run against a bundled test system. No money moves.
- The demo tickets, customers and figures are invented, and labelled that way on every page.
- Replies are saved but not sent, because there is no email or chat connection.
- The chatbot was tried by hand with real Groq models on 2026-12-21. The quality of its answers has not
  been measured yet. Automated tests use a scripted stand-in for the model.
- The Docker containers are written but have not been built yet.

## Run it locally

You need [uv](https://docs.astral.sh/uv/), which also installs Python 3.12, and
[Node.js](https://nodejs.org) 22 or newer. To use Docker instead, see
[running with Docker](docs/deployment.md).

```bash
cd backend
uv sync                        # install dependencies into backend/.venv
uv run scripts/dev_db.py       # start PostgreSQL 16; leave this terminal open
```

In a second terminal:

```bash
cd backend
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # run twice, once per secret
```

Edit `.env`: set `DATABASE_URL` to the line printed by the first terminal, and set `JWT_SECRET` and
`APPROVAL_SIGNING_KEY` to the two different values. Then:

```bash
uv run alembic upgrade head              # create the tables
uv run python -m app.cli seed-demo       # demo users, tickets and help articles; shows passwords once
uv run uvicorn app.main:create_app --factory --reload
```

The chatbot and AI suggestions need a key from [Groq](https://console.groq.com): put it in `.env` as
`LLM_API_KEY`. Everything else works without it. See [AI engine](docs/ai-engine.md).

In a third terminal, start the dashboard:

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173> and sign in with a demo user, or create an
account and approve it as the demo admin under Settings, then Users and roles. The API can also be
tried on its own at <http://localhost:8000/docs>. To create a real account:
`uv run python -m app.cli create-user --email you@example.com --name "Your Name" --role admin`

## How it fits together

```mermaid
flowchart LR
    B[Browser: React] -->|"/api"| A[FastAPI]
    A --> P[(PostgreSQL)]
    A --> C[(ChromaDB: search vectors)]
    A -->|masked text| G[Groq models]
    A -->|after a person approves| O[Order system: simulated]
```

## Test it

```bash
cd backend && uv run pytest -n 4
cd frontend && npm run typecheck && npm run lint && npm test
```

Backend tests start their own temporary PostgreSQL. GitHub Actions is set up to run the same checks and
build the containers on each push; it has not run yet.

## Roles

| | Agent | Reviewer | Manager | Admin |
|---|---|---|---|---|
| Work on tickets | Yes | No | Yes | No |
| Assign tickets to others | No | No | Yes | No |
| Use the chatbot and AI suggestions | Yes | No | Yes | No |
| Add knowledge documents | No | No | Yes | Yes |
| Request refunds and cancellations | Yes | No | Yes | No |
| Decide cancellations | No | Yes | Yes | No |
| Decide refunds | No | Up to `REVIEWER_REFUND_LIMIT` | Any amount | No |
| Reports, and results of named agents | No | No | Yes | Yes |
| Audit log and system settings | No | No | Yes | Yes |
| Manage accounts | No | No | No | Yes |

Nobody can decide their own request.

More detail: [AI engine](docs/ai-engine.md), [tickets](docs/tickets.md), [approval security](docs/approval-security.md),
[AI security](docs/ai-security.md), [deployment](docs/deployment.md), [business operations](docs/business-operations.md), the
[database](docs/database.md) and [dashboard figures](docs/analytics.md).

## Licence

[MIT](LICENSE). SupportIQ is an independent implementation. It was planned after studying an
existing support-assistant project that has no licence; no code, text, data or model files from
that project are included here.
