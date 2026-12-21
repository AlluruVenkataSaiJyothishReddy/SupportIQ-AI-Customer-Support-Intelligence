# SupportIQ – AI Customer Support Intelligence

A customer support platform in which AI may propose sensitive actions, such as refunds, but only
an authorised person can approve them.

**Status: in development.** The backend foundation, sign-in, approval workflow and
prompt-injection checks exist today. The
dashboard, AI engine, knowledge base and reports do not yet. Business operations
are **simulated** by default, or run against a bundled test system. No real money ever moves.

## Run it locally

You need [uv](https://docs.astral.sh/uv/), which also installs Python 3.12. Docker is not needed.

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

Open <http://localhost:8000/docs> to try the API. To create a real account:
`uv run python -m app.cli create-user --email you@example.com --name "Your Name" --role admin`

## Test it

```bash
uv run pytest -n 4
```

Tests start their own temporary PostgreSQL.

## Roles

| Role | Request actions | Decide cancellations | Decide refunds | Read audit log |
|---|---|---|---|---|
| Agent | Yes | No | No | No |
| Reviewer | No | Yes | Up to `REVIEWER_REFUND_LIMIT` | No |
| Manager | Yes | Yes | Any amount | Yes |
| Admin | No | No | No | Yes |

Nobody can decide their own request.

More detail: [approval security](docs/approval-security.md),
[AI security](docs/ai-security.md), [business operations](docs/business-operations.md) and the
[database](docs/database.md).

## Licence

[MIT](LICENSE). SupportIQ is an independent implementation. It was planned after studying an
existing support-assistant project that has no licence; no code, text, data or model files from
that project are included here.
