import os
from dotenv import load_dotenv

load_dotenv()

REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

EVENT_QUEUE = "incident:events"
DLQ_QUEUE = "incident:dlq"
IDEMPOTENCY_PREFIX = "incident:seen:"
IDEMPOTENCY_TTL_SECONDS = 60 * 60 * 24  # 24h

MAX_RETRIES = 3
BASE_BACKOFF_SECONDS = 2  # exponential: 2, 4, 8 ...
