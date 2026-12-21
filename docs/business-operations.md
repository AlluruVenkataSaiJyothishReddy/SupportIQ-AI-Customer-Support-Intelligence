# Business operations

Refunds, cancellations and order lookups go through one interface,
[`OperationsAdapter`](../backend/app/integrations/base.py). `OPERATIONS_MODE` selects the adapter
when the app starts.

| Mode | What happens | Best possible result |
|---|---|---|
| `demo` (default) | Nothing leaves SupportIQ; the orders are invented | `simulated` |
| `sandbox` | A separate test system really changes its test orders | `confirmed`, labelled as sandbox |
| `production` | Not available: the app refuses to start | – |

## Keeping modes apart

- A missing setting stops the app starting. It never falls back to another mode.
- Each approval is signed with the mode it was requested in and can only run in that mode.
- The database refuses `confirmed` in demo mode, and `simulated` in any other.
- Before each operation, the sandbox adapter asks the provider which environment it is. If the
  answer is not `sandbox`, it sends nothing.
- Demo tickets cannot be used in production mode.

## Checks before a request is accepted

The order must exist, belong to the ticket's customer and allow the action. The provider applies
the same rules again when the operation runs.

## Unclear results

After a timeout, a refund may or may not have happened. The operation becomes `unknown`, and the
same action on that order is refused until a manager settles it:

- `POST /api/v1/operations/{id}/check` asks the provider what happened. It never repeats the
  operation. "No record" counts as `failed` only after `OPERATION_STALE_MINUTES`.
- `POST /api/v1/operations/{id}/resolve` records a result by hand, with evidence. The people who
  requested or approved the operation cannot do this.

The same applies to an operation left `pending` because the server stopped.

## Try the sandbox

The bundled test system stores its own orders in `backend/.devdb/sandbox.sqlite`.

1. In `backend/.env`, set `OPERATIONS_MODE=sandbox` and `SANDBOX_API_KEY` to any value you invent.
2. In a new terminal, from `backend/`, using the same value:

   ```bash
   SANDBOX_API_KEY=your-value uv run uvicorn sandbox.server:create_app --factory --port 8100
   ```

3. Restart the SupportIQ API.

Refunds on `ORD-90003` succeed but answer too slowly. Use one to see an `unknown` result, then
settle it with `check`.

## What production would need

1. An adapter for the actual provider, such as Stripe or Shopify, implementing the same interface.
   Its idempotency keys must outlast `OPERATION_STALE_MINUTES`.
2. The same distrust of replies as the sandbox adapter: check the environment, order and amount.
3. Tests against that provider's own sandbox.
4. Registering it in [`registry.py`](../backend/app/integrations/registry.py).

The bundled sandbox is our own test system. It does not show that SupportIQ works with any real
provider.
