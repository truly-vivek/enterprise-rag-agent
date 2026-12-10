

## Enterprise operations agent

The API also exposes an operations-agent workflow under `/operations`. It demonstrates customer lookup, order retrieval, durable run history, and human-approved follow-up task creation.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/operations/agent/execute` | Plan and execute a read-only customer lookup or propose a follow-up |
| POST | `/operations/agent/runs/{run_id}/approval` | Approve or reject a proposed follow-up task |
| GET | `/operations/agent/runs` | List recent agent runs |
| GET | `/operations/tasks` | List created follow-up tasks |

A synthetic customer (`CUST-1001`, Northstar Labs) and order are seeded automatically for local demonstration. Use synthetic data only.

### Example: retrieve customer information

```bash
curl -X POST http://localhost:8000/operations/agent/execute \
  -H 'Content-Type: application/json' \
  -d '{"customer_id":"CUST-1001","request":"Show this customer account and latest order"}'
```

### Example: propose a follow-up

```bash
curl -X POST http://localhost:8000/operations/agent/execute \
  -H 'Content-Type: application/json' \
  -d '{"customer_id":"CUST-1001","request":"Create a follow-up task to call the customer tomorrow"}'
```

The response contains a `run_id` and `awaiting_approval` status. No task is created until a human approves it:

```bash
curl -X POST http://localhost:8000/operations/agent/runs/RUN_ID/approval \
  -H 'Content-Type: application/json' \
  -d '{"approved":true}'
```

When `OPENAI_API_KEY` is configured, the planner uses OpenAI function calling to select a read-only lookup or an approval-gated follow-up proposal. Without a key, deterministic demo mode keeps the workflow testable locally; the API response identifies the planner mode. Demo mode is not an LLM inference result.

Set `OPS_DB_PATH` to change the SQLite database location. The default is `./data/operations.db`.

### Safety and production considerations

- Mutating follow-up actions are approval-gated; the model cannot directly create tasks.
- The sample data is synthetic and must not be replaced with real customer data in a public demo.
- Before production use, add authentication, tenant isolation, role-based approval permissions, audit retention, rate limiting, database migrations, secret management, and request idempotency.
