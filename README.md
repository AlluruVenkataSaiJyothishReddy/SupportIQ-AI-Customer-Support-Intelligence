# SupportIQ – AI Customer Support Intelligence

A customer support platform in which AI may propose sensitive actions, such as refunds, but only
an authorised person can approve them.

**Status: in development.** These work today: tickets and approvals, past conversations, sentiment
and agent figures, reports with CSV export, user accounts, settings, the audit log and
prompt-injection checks. The AI engine is not built, so there is no chatbot, voice input, knowledge
base, automatic classification or suggested replies yet; the app says so where they will go.

Business operations are **simulated** by default, or run against a bundled test system. No real
money ever moves. Replies are saved but not sent, because there is no email or chat connection.

## Run it locally

You need [uv](https://docs.astral.sh/uv/), which also installs Python 3.12, and
[Node.js](https://nodejs.org) 22 or newer. Docker is not needed.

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
uv run python -m app.cli seed-demo       # demo users and tickets; passwords are shown once
uv run uvicorn app.main:create_app --factory --reload
```

An AI key is optional for now; see [AI security](docs/ai-security.md).

In a third terminal, start the dashboard:

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173> and sign in with a demo user. The API can also be tried on its own at
<http://localhost:8000/docs>. To create a real account:
`uv run python -m app.cli create-user --email you@example.com --name "Your Name" --role admin`

## Test it

```bash
cd backend && uv run pytest -n 4
cd frontend && npm run typecheck && npm run lint && npm test
```

Backend tests start their own temporary PostgreSQL.

## Roles

| | Agent | Reviewer | Manager | Admin |
|---|---|---|---|---|
| Work on tickets | Yes | No | Yes | No |
| Assign tickets to others | No | No | Yes | No |
| Request refunds and cancellations | Yes | No | Yes | No |
| Decide cancellations | No | Yes | Yes | No |
| Decide refunds | No | Up to `REVIEWER_REFUND_LIMIT` | Any amount | No |
| Reports, and results of named agents | No | No | Yes | Yes |
| Audit log and system settings | No | No | Yes | Yes |
| Manage accounts | No | No | No | Yes |

Nobody can decide their own request.

More detail: [tickets](docs/tickets.md), [approval security](docs/approval-security.md),
[AI security](docs/ai-security.md), [business operations](docs/business-operations.md), the
[database](docs/database.md) and [dashboard figures](docs/analytics.md).

## Licence

[MIT](LICENSE). SupportIQ is an independent implementation. It was planned after studying an
existing support-assistant project that has no licence; no code, text, data or model files from
that project are included here.
