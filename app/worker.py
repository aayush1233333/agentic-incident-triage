"""
Consumer process: pulls events off the Redis queue, runs the triage agent,
and handles retries/DLQ on failure. Run as a separate process/container from
the FastAPI app (mirrors a real producer/consumer split).
"""
import json
import logging
import time

from prometheus_client import Counter, Histogram, start_http_server

from app.queue import dequeue_event, requeue_with_backoff

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("worker")

EVENTS_PROCESSED = Counter("incident_events_processed_total", "Events successfully processed")
EVENTS_FAILED = Counter("incident_events_failed_total", "Events that raised an error during processing")
EVENTS_DLQ = Counter("incident_events_dlq_total", "Events sent to the dead-letter queue")
AGENT_LATENCY = Histogram("incident_agent_latency_seconds", "Time for the agent to reach a decision")
AGENT_DECISIONS = Counter("incident_agent_decisions_total", "Agent decisions", ["decision"])


def process_record(record: dict):
    from app.agent import run_agent  # imported lazily so the worker can start without a valid key for local testing

    payload = record["payload"]
    error_message = payload.get("error_message", "")
    occurrence_count = payload.get("occurrence_count", 1)

    start = time.time()
    result = run_agent(error_message, occurrence_count)
    AGENT_LATENCY.observe(time.time() - start)

    decision = result.get("decision", "escalate")
    AGENT_DECISIONS.labels(decision=decision).inc()

    log.info(
        "event_id=%s decision=%s category=%s severity=%s",
        record["event_id"], decision, result.get("category"), result.get("severity"),
    )
    return result


def main():
    start_http_server(9000)  # exposes /metrics for Prometheus to scrape
    log.info("Worker started, metrics on :9000/metrics")

    while True:
        record = dequeue_event(timeout=5)
        if record is None:
            continue

        try:
            process_record(record)
            EVENTS_PROCESSED.inc()
        except Exception:
            log.exception("Failed processing event_id=%s (attempt %s)", record["event_id"], record["attempts"])
            EVENTS_FAILED.inc()
            if record["attempts"] + 1 > 3:
                EVENTS_DLQ.inc()
            requeue_with_backoff(record)


if __name__ == "__main__":
    main()
