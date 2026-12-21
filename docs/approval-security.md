# Approval security

## Flow

1. An agent or manager requests an action on a ticket. The request is validated, signed and saved.
2. A reviewer or manager sends only the approval ID, `approve` or `reject`, and an optional note.
3. The server locks the row, runs every check below, and commits the decision together with a
   `pending` operation.
4. It then calls the business integration and records the result.

A `200` response means the decision was recorded. Read `operation.status` for the action's result.

## Protections

| Threat | Protection |
|---|---|
| No login, or a forged or old token | Signed 30-minute tokens. The account is reloaded on every request, so role changes, deactivation and sign-out apply immediately |
| Wrong role | A permission per action type, plus a refund limit for reviewers |
| Approving your own request | Refused by the service and by a database constraint |
| Reviewer changes the action | The decision body accepts no action or arguments |
| Database row edited | A keyed signature covers the action, arguments, ticket, order, requester, mode and expiry |
| Arbitrary actions | Only `refund` and `cancel_order` exist, each with strict arguments |
| Someone else's order | The order must match the ticket and belong to its customer. There is no default order |
| Double approval | Row lock, plus unique database indexes per approval and per order |
| Late approval | Requests expire, after 60 minutes by default |
| Hidden activity | Decisions and refusals go to an audit log that rejects updates and deletes |

## Operation status

| Status | Meaning | Can it be requested again? |
|---|---|---|
| `simulated` | Demo only; nothing happened | No |
| `confirmed` | The provider confirmed it. Impossible in demo mode | No |
| `failed` | The provider definitely did not do it | Yes |
| `unknown` | Timeout or unclear answer; it may have happened | No, a manager must settle it first |
| `pending` | In progress, or the server stopped midway | No, a manager must settle it first |

See [business operations](business-operations.md) for modes and settling unclear results.

## Known limits

- An order can be refunded once. A second partial refund is refused.
- Sign-in locks an account after 5 failures but does not limit attempts by IP address. Someone
  could use this to lock another person out for 15 minutes.
- Whoever owns the database can disable the audit trigger. With Docker Compose the app signs in as a
  user that owns nothing and cannot do this. The local setup in the README uses the owner.
- The signature detects edited arguments. It does not detect someone with database write access
  changing user roles.
