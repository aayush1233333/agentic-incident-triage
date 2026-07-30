import uuid

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from prometheus_client import Gauge, generate_latest, CONTENT_TYPE_LATEST
from fastapi.responses import Response

from app.queue import enqueue_event, queue_depth, dlq_length

app = FastAPI(title="Agentic Incident Triage API")

QUEUE_DEPTH_GAUGE = Gauge("incident_queue_depth", "Current number of events waiting in the queue")
DLQ_DEPTH_GAUGE = Gauge("incident_dlq_depth", "Current number of events in the dead-letter queue")


class EventIn(BaseModel):
    error_message: str
    occurrence_count: int = 1
    event_id: str | None = None  # optional client-supplied idempotency key


@app.post("/events")
def submit_event(event: EventIn):
    event_id = event.event_id or str(uuid.uuid4())
    accepted = enqueue_event(event_id, event.model_dump())
    if not accepted:
        return {"event_id": event_id, "status": "duplicate_ignored"}
    return {"event_id": event_id, "status": "queued"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    QUEUE_DEPTH_GAUGE.set(queue_depth())
    DLQ_DEPTH_GAUGE.set(dlq_length())
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
