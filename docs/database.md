# Database

PostgreSQL 16, with SQLAlchemy models in [`backend/app/models`](../backend/app/models) and
migrations in [`backend/alembic/versions`](../backend/alembic/versions).

```mermaid
erDiagram
    customers ||--o{ tickets : raises
    customers ||--o{ conversations : has
    tickets ||--o{ ticket_events : "history"
    tickets ||--o{ conversations : "discussed in"
    tickets ||--o{ approval_requests : "needs"
    conversations ||--o{ messages : contains
    approval_requests ||--o| business_operations : "executes as"
    security_events |o--o{ approval_requests : "allowed AI proposal"
    security_events |o--o{ messages : "checked"
    users }o--o{ roles : has
    roles }o--o{ permissions : grants
    users |o--o{ tickets : "assigned"
    users ||--o{ knowledge_documents : uploads
    knowledge_documents ||--o{ document_chunks : "split into"
```

`audit_logs` and `ai_evaluations` stand alone, apart from the audit log's link to its user.

## Rules the database enforces itself

- A ticket or conversation is demo data exactly when its customer is, so the two never mix.
- A conversation can only be attached to a ticket of the same customer.
- A resolved ticket has a time and a resolver; a satisfaction score needs a resolved ticket.
- An AI evaluation that failed or never ran cannot hold scores.
- `audit_logs`, `security_events` and `ticket_events` reject updates and deletes.
- Approval and operation rules are listed in [approval security](approval-security.md).

## Demo data

`uv run python -m app.cli seed-demo` adds demo users, three tickets with orders, and about 435
invented tickets over six months. It is safe to run again after an upgrade: it only adds what is
missing. All of it is marked `is_demo` and uses `example.com` addresses.

The numbers are made up. AI performance in the demo history describes no real model.

To start again from nothing, stop `scripts/dev_db.py`, delete `backend/.devdb`, and repeat the
setup steps in the README.

## Not stored

A customer health score is not stored. It will be calculated from tickets when shown, so it
cannot go out of date.
