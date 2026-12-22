# Running with Docker

**Tested on 2026-12-22** with Docker Desktop 29.10 on a Mac (Apple Silicon): the four containers build and
start, the migrations run, and sign-in, the chatbot, AI suggestions, knowledge search and the approval
flow work at <http://localhost:8080>. The HTTPS setup (`compose.https.yaml`) has not been tried yet.

You need [Docker](https://docs.docker.com/get-docker/) with Compose 2.24 or newer, and about 4 GB of
free disk space.

```bash
./docker/setup.sh                                                   # writes .env with new secrets
docker compose build
docker compose run --rm api python -m app.cli seed-demo             # optional; shows the passwords once
docker compose up -d
```

Open <http://localhost:8080>. For the chatbot, put a Groq key in `.env` (in the main folder, next to `compose.yaml`) as `LLM_API_KEY` and
run `docker compose up -d` again. This is a separate file and database from `backend/.env`.

To start without demo data, make your own admin:

```bash
docker compose run --rm api python -m app.cli create-user --email you@example.com --name "Your Name" --role admin
```

## What runs

| Container | Job | Reachable from outside |
|---|---|---|
| `web` | Caddy: serves the site and passes `/api` on | Yes, port 8080 on this computer |
| `api` | The FastAPI app | No |
| `migrate` | Updates the tables, then stops | No |
| `db` | PostgreSQL 16 | No |

- `api` does not run as root, and `api` and `web` cannot change their own files.
- The app signs in to the database as a user that owns nothing, so it cannot drop tables or switch off
  the audit log's protection.
- Secrets are only in `.env`, which is neither committed nor copied into an image.

## On a public server

Point a domain name at the server, open ports 80 and 443, set `DOMAIN` in `.env`, then:

```bash
docker compose -f compose.yaml -f compose.https.yaml up -d --build
```

Caddy gets and renews the https certificate itself. Before real customers use it:

- Do not add demo data. Its accounts can sign in.
- Raise `MIN_PASSWORD_LENGTH` from 6, in `backend/app/schemas/users.py` and `frontend/src/password.ts`.
- Decide whether strangers may ask for an account. `SIGN_UP_ENABLED=false` in `.env` stops that.
- Tell customers that their messages go to the AI provider, and check that you may send them.
- Set up backups and practise restoring one.

## Backups and updates

```bash
docker compose exec -T db pg_dump -U supportiq -Fc supportiq > supportiq.dump     # back up
git pull && docker compose up -d --build                                          # update
```

The database holds everything that matters. Search vectors can be rebuilt with
`docker compose run --rm api python -m app.cli reindex-knowledge`, followed by
`docker compose restart api`. Keep a copy of `.env` too: without the same `APPROVAL_SIGNING_KEY`,
waiting approvals can no longer be decided.

`docker compose down` stops everything and keeps the data. Adding `-v` **deletes the data**.

## Known limits

- Run one `api` container. The search index and rate limits are not shared.
- Real refunds are not available: business operations are always simulated here.
- There is no monitoring, and no email is sent.
