"""
Redis-backed event queue with:
  - idempotent enqueue (dedupe by event_id, SETNX with TTL)
  - retry tracking with exponential backoff
  - dead-letter queue (DLQ) for events that exhaust retries

This stands in for a Kafka-style pipeline. The queueing tool is different
(Redis list vs. Kafka topic/partition), but the pattern -- durable queue,
retries, idempotency, DLQ -- is the same one you'd implement against Kafka.
"""
import json
import time
import redis

from app.config import (
    REDIS_HOST,
    REDIS_PORT,
    EVENT_QUEUE,
    DLQ_QUEUE,
    IDEMPOTENCY_PREFIX,
    IDEMPOTENCY_TTL_SECONDS,
    MAX_RETRIES,
    BASE_BACKOFF_SECONDS,
)

r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)


def enqueue_event(event_id: str, payload: dict) -> bool:
    """
    Push an event onto the queue, but only once per event_id.
    Returns False if this event_id was already enqueued (idempotent no-op).
    """
    key = f"{IDEMPOTENCY_PREFIX}{event_id}"
    # SETNX-style: only proceeds if the key did not already exist
    was_new = r.set(key, "1", nx=True, ex=IDEMPOTENCY_TTL_SECONDS)
    if not was_new:
        return False

    record = {
        "event_id": event_id,
        "payload": payload,
        "attempts": 0,
        "enqueued_at": time.time(),
    }
    r.rpush(EVENT_QUEUE, json.dumps(record))
    return True


def dequeue_event(timeout: int = 5):
    """Blocking pop from the main queue. Returns the parsed record or None."""
    result = r.blpop(EVENT_QUEUE, timeout=timeout)
    if result is None:
        return None
    _, raw = result
    return json.loads(raw)


def requeue_with_backoff(record: dict):
    """
    Increment attempt count and requeue, sleeping for an exponential backoff
    window. If attempts exceed MAX_RETRIES, move to the dead-letter queue.
    """
    record["attempts"] += 1

    if record["attempts"] > MAX_RETRIES:
        send_to_dlq(record)
        return

    backoff = BASE_BACKOFF_SECONDS ** record["attempts"]
    time.sleep(backoff)
    r.rpush(EVENT_QUEUE, json.dumps(record))


def send_to_dlq(record: dict):
    record["failed_at"] = time.time()
    r.rpush(DLQ_QUEUE, json.dumps(record))


def dlq_length() -> int:
    return r.llen(DLQ_QUEUE)


def queue_depth() -> int:
    return r.llen(EVENT_QUEUE)
