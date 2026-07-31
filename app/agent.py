"""
This is the "agentic" part, distinct from a RAG pipeline: the model is given
a set of tools and decides, step by step, which ones to call and in what
order, based on the intermediate results, until it reaches a final decision.
No single fixed retrieval-then-generate call -- the control flow is decided
by the model at each turn.
"""
import json
import time

import google.generativeai as genai

from app.config import GEMINI_API_KEY
from app.tools import TOOL_DECLARATIONS, TOOL_IMPLEMENTATIONS

genai.configure(api_key=GEMINI_API_KEY)

SYSTEM_INSTRUCTION = """You are an incident triage agent for an engineering team.
Given an event (an error/log message and how many times it has recently occurred),
use the available tools to:
1. diagnose the error's root-cause category,
2. check its severity,
3. suggest a fix.
Then decide whether the team can auto-resolve this or whether it must be
escalated to a human on-call engineer. Call tools one at a time, using each
tool's output to inform the next call. When you have enough information,
respond with a final JSON object (no other text) of the form:
{"decision": "auto_resolve" | "escalate", "category": "...", "severity": "...",
 "suggested_action": "...", "reasoning": "..."}
"""

MAX_AGENT_STEPS = 6


def _build_model():
    return genai.GenerativeModel(
        model_name="gemini-flash-latest",
        system_instruction=SYSTEM_INSTRUCTION,
        tools=[{"function_declarations": TOOL_DECLARATIONS}],
    )


def run_agent(error_message: str, occurrence_count: int) -> dict:
    """
    Runs the tool-calling loop and returns the agent's final structured
    decision, along with the trace of tool calls made (useful for the
    dashboard / for debugging "how did it decide that").
    """
    model = _build_model()
    chat = model.start_chat()

    prompt = (
        f"New event.\nerror_message: {error_message}\n"
        f"occurrence_count: {occurrence_count}\n"
        "Begin triage."
    )

    trace = []
    response = chat.send_message(prompt)

    for _ in range(MAX_AGENT_STEPS):
        function_call = _extract_function_call(response)
        if function_call is None:
            # Model returned a final text answer instead of another tool call
            return _finalize(response, trace)

        name = function_call.name
        args = dict(function_call.args)
        tool_fn = TOOL_IMPLEMENTATIONS.get(name)

        if tool_fn is None:
            result = {"error": f"unknown tool '{name}'"}
        else:
            result = tool_fn(**args)

        trace.append({"tool": name, "args": args, "result": result})

        response = chat.send_message(
            genai.protos.Content(
                parts=[
                    genai.protos.Part(
                        function_response=genai.protos.FunctionResponse(
                            name=name, response={"result": result}
                        )
                    )
                ]
            )
        )

    # Safety valve: exceeded MAX_AGENT_STEPS without a final answer
    return {
        "decision": "escalate",
        "reasoning": "Agent exceeded max steps without a final decision.",
        "trace": trace,
    }


def _extract_function_call(response):
    try:
        parts = response.candidates[0].content.parts
        for part in parts:
            if part.function_call and part.function_call.name:
                return part.function_call
    except (IndexError, AttributeError):
        pass
    return None


def _finalize(response, trace) -> dict:
    text = response.text.strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = {
            "decision": "escalate",
            "reasoning": f"Could not parse model output as JSON: {text[:200]}",
        }
    parsed["trace"] = trace
    return parsed
