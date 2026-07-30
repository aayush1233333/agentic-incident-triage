# Agentic Incident Triage

A small event-driven system that ingests simulated engineering signals
(error/log events) and uses a tool-calling AI agent to diagnose root cause,
assess severity, suggest a fix, and decide whether to auto-resolve or
escalate to a human. Built to mirror, at small scale, the kind of
system-plus-AI product this project was scoped for.

## Why this exists

Three specific gaps, closed in one build, all free/local:

- **Event-driven systems** (consumers, retries, idempotency, dead-letter
  queues) — implemented with Redis instead of Kafka. Same pattern
  (durable queue → consumer → retry with backoff → DLQ), different
  underlying tool. See `app/queue.py`.
- **Agentic AI**, distinct from RAG — the agent (`app/agent.py`) is given
  a set of tools (`diagnose_error`, `check_severity`, `suggest_fix`) and
  decides, turn by turn, which to call and in what order based on
  intermediate results, rather than a single fixed retrieve-then-generate
  call.
- **Observability** — Prometheus metrics (queue depth, DLQ depth, agent
  decision latency, processed/failed counts) exposed from both the API
  and worker, visualized in Grafana. See `app/worker.py`, `app/main.py`,
  `prometheus.yml`.

**Explicitly NOT covered, and not claimed:** real Kafka, real Kubernetes,
real AWS. Redis stands in for Kafka's queueing role; Docker Compose stands
in for Kubernetes' orchestration role. These are related patterns, not the
same tools — described honestly as such wherever this project is discussed.

## Architecture

```
POST /events --> FastAPI (app/main.py)
                     |
                     | idempotent enqueue (SETNX + TTL)
                     v
                Redis queue (app/queue.py)
                     |
                     v
              Worker (app/worker.py)
                     |
                     | on failure: exponential backoff retry,
                     |             then DLQ after MAX_RETRIES
                     v
              Agent (app/agent.py)
                     |
                     | tool-calling loop (Gemini function calling)
                     v
        diagnose_error -> check_severity -> suggest_fix
                     |
                     v
        final decision: auto_resolve | escalate

Prometheus scrapes /metrics from both API and worker.
Grafana visualizes queue depth, DLQ depth, agent latency, decisions.
```

## Running locally

1. Copy `.env.example` to `.env` and add a real `GEMINI_API_KEY`
   (https://aistudio.google.com/apikey — free tier available).
2. `docker compose up --build`
3. Submit a test event:
   ```bash
   curl -X POST http://localhost:8000/events \
     -H "Content-Type: application/json" \
     -d '{"error_message": "Connection refused to payments-service", "occurrence_count": 7}'
   ```
4. Check API/worker metrics: `curl http://localhost:8000/metrics`
5. Prometheus UI: http://localhost:9090
6. Grafana: http://localhost:3000 (login `admin` / `admin`, add Prometheus
   as a data source at `http://prometheus:9090`, build a dashboard on the
   `incident_*` metrics)

## Testing idempotency / retries / DLQ

- Send the same `event_id` twice — the second call returns
  `duplicate_ignored` without re-processing.
- To see retry/backoff behavior, temporarily raise an exception inside
  `process_record` in `app/worker.py` — watch `incident_events_failed_total`
  climb and the event eventually land in the DLQ after `MAX_RETRIES`.

## Known limitations (be upfront about these in interviews)

- Tools in `app/tools.py` are deterministic mocks, not real log/metrics
  queries — swapping in a real observability API (Coralogix/CloudWatch/
  Sentry) is the natural next step.
- Single-node Redis, no clustering/persistence tuning — fine for a demo,
  not production-hardened.
- No auth on the `/events` endpoint yet.
