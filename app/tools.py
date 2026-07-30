"""
The tools available to the agent. In a real system these would query actual
logs/metrics/traces (e.g. via Coralogix, CloudWatch, Sentry APIs). Here they
are deterministic mocks so the agent's tool-calling loop can be tested and
demoed without needing live production signals.
"""


def diagnose_error(error_message: str) -> dict:
    """Look up likely root cause categories for a given error message."""
    text = error_message.lower()
    if "timeout" in text or "connection refused" in text:
        category = "network/infra"
        likely_cause = "downstream service latency or connectivity issue"
    elif "null" in text or "undefined" in text or "nonetype" in text:
        category = "code defect"
        likely_cause = "missing null-check or unhandled edge case"
    elif "permission" in text or "unauthorized" in text or "403" in text:
        category = "auth/config"
        likely_cause = "misconfigured credentials or expired token"
    elif "out of memory" in text or "oom" in text:
        category = "resource"
        likely_cause = "memory leak or under-provisioned instance"
    else:
        category = "unknown"
        likely_cause = "insufficient signal to classify automatically"

    return {"category": category, "likely_cause": likely_cause}


def check_severity(category: str, occurrence_count: int) -> dict:
    """Estimate severity from error category and how often it's occurred recently."""
    base_scores = {
        "network/infra": 3,
        "code defect": 2,
        "auth/config": 4,
        "resource": 4,
        "unknown": 2,
    }
    score = base_scores.get(category, 2)
    if occurrence_count > 10:
        score += 2
    elif occurrence_count > 3:
        score += 1

    if score >= 6:
        level = "critical"
    elif score >= 4:
        level = "high"
    elif score >= 2:
        level = "medium"
    else:
        level = "low"

    return {"severity": level, "score": score}


def suggest_fix(category: str) -> dict:
    """Return a suggested next action for a given root-cause category."""
    suggestions = {
        "network/infra": "Add retry/backoff on the downstream call and check service health dashboards.",
        "code defect": "Add a regression test reproducing the input, patch the null-check / edge case.",
        "auth/config": "Rotate or refresh the credential; verify config against the target environment.",
        "resource": "Profile memory usage, check for unclosed connections, consider scaling the instance.",
        "unknown": "Escalate to an on-call engineer for manual triage; insufficient signal for auto-fix.",
    }
    return {"suggested_action": suggestions.get(category, suggestions["unknown"])}


# Tool schema exposed to the LLM for function calling
TOOL_DECLARATIONS = [
    {
        "name": "diagnose_error",
        "description": "Classify an error message into a root-cause category and likely cause.",
        "parameters": {
            "type": "object",
            "properties": {
                "error_message": {"type": "string", "description": "The raw error/log message."}
            },
            "required": ["error_message"],
        },
    },
    {
        "name": "check_severity",
        "description": "Estimate severity given a root-cause category and how many times it has recently occurred.",
        "parameters": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "occurrence_count": {"type": "integer"},
            },
            "required": ["category", "occurrence_count"],
        },
    },
    {
        "name": "suggest_fix",
        "description": "Suggest a next action / fix for a given root-cause category.",
        "parameters": {
            "type": "object",
            "properties": {"category": {"type": "string"}},
            "required": ["category"],
        },
    },
]

TOOL_IMPLEMENTATIONS = {
    "diagnose_error": diagnose_error,
    "check_severity": check_severity,
    "suggest_fix": suggest_fix,
}
