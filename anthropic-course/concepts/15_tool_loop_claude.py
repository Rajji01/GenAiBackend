"""
Lesson 15 — The conversation loop + refactored helpers (CLAUDE native).
Explainer: 15_tool_loop.md. Pairs with 15_tool_loop.py (Gemini port).

The course's exact refactor, runnable:
  - add_user_message / add_assistant_message accept str | blocks | Message
  - chat() takes tools= and returns the FULL Message (decision lives in it)
  - text_from_message() extracts display text from multi-block content
  - run_conversation() loops while stop_reason == "tool_use"
Demo = the course's own chaining case: "What day is 103 days from today?"
(round 1 get_current_datetime -> round 2 add_duration_to_datetime -> answer).

One honest upgrade over the course: the loop is BOUNDED (range(5)), never
while True — chat_service.py's TOOL_MAX_ITERATIONS lesson.

Costs live Anthropic quota (~3 calls) — run when YOU choose (§3-6):
    C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe anthropic-course/concepts/15_tool_loop_claude.py
"""

import json
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from anthropic import Anthropic
from anthropic.types import Message

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

client = Anthropic()
MODEL = "claude-haiku-4-5"


# --- refactored helpers (course shapes, verbatim) ----------------------------

def add_user_message(messages, message):
    messages.append({
        "role": "user",
        "content": message.content if isinstance(message, Message) else message,
    })


def add_assistant_message(messages, message):
    messages.append({
        "role": "assistant",
        "content": message.content if isinstance(message, Message) else message,
    })


def chat(messages, system=None, temperature=1.0, stop_sequences=[], tools=None):
    params = {
        "model": MODEL,
        "max_tokens": 1000,
        "messages": messages,
        "temperature": temperature,
        "stop_sequences": stop_sequences,
    }
    if tools:
        params["tools"] = tools          # tools=None default: old callers unchanged
    if system:
        params["system"] = system
    return client.messages.create(**params)   # FULL Message — stop_reason + blocks


def text_from_message(message):
    # The type filter is load-bearing: tool_use blocks have no .text.
    return "\n".join(block.text for block in message.content if block.type == "text")


# --- tools: the chaining pair ------------------------------------------------

def get_current_datetime(date_format="%Y-%m-%d %H:%M:%S"):
    if not date_format:
        raise ValueError("date_format cannot be empty")   # model-readable error
    return datetime.now().strftime(date_format)


def add_duration_to_datetime(datetime_str, duration=0, unit="days", input_format="%Y-%m-%d"):
    from datetime import timedelta
    date = datetime.strptime(datetime_str, input_format)
    if unit in ("seconds", "minutes", "hours", "days", "weeks"):
        return (date + timedelta(**{unit: duration})).strftime("%A, %B %d, %Y %I:%M:%S %p")
    raise ValueError(f"Unsupported time unit: {unit}")


TOOL_FUNCTIONS = {
    "get_current_datetime": get_current_datetime,
    "add_duration_to_datetime": add_duration_to_datetime,
}

TOOLS = [
    {
        "name": "get_current_datetime",
        "description": ("Returns the current date and time formatted per the given strftime "
                        "format string. Use it whenever the user's question depends on 'now' "
                        "or 'today' — the model does not know the current date on its own."),
        "input_schema": {
            "type": "object",
            "properties": {
                "date_format": {"type": "string",
                                "description": "strftime format, default '%Y-%m-%d %H:%M:%S'."},
            },
            "required": [],
        },
    },
    {
        "name": "add_duration_to_datetime",
        "description": ("Adds a duration to a datetime string and returns a detailed "
                        "human-readable result like 'Monday, March 01, 2027 02:30:00 PM'. "
                        "Use after you know the base date (e.g. from get_current_datetime)."),
        "input_schema": {
            "type": "object",
            "properties": {
                "datetime_str": {"type": "string",
                                 "description": "Base datetime, formatted per input_format."},
                "duration": {"type": "number", "description": "Amount to add; negative = past."},
                "unit": {"type": "string",
                         "description": "'seconds'|'minutes'|'hours'|'days'|'weeks'."},
                "input_format": {"type": "string",
                                 "description": "strptime format of datetime_str, default '%Y-%m-%d'."},
            },
            "required": ["datetime_str"],
        },
    },
]


# --- the worker + the loop ----------------------------------------------------

def run_tool(tool_name, tool_input):
    """Course part-3's 'scalable routing', one rung up: dict dispatch instead
    of the if/elif chain (new tool = one dict entry, zero dispatcher edits;
    unknown name = KeyError -> the is_error path). The REAL scalable rung is
    P5's registry, where menu + validation + dispatch share one source."""
    return TOOL_FUNCTIONS[tool_name](**tool_input)


def run_tools(message):
    tool_requests = [b for b in message.content if b.type == "tool_use"]
    results = []
    for tool_request in tool_requests:
        print(f"  -> round wants {tool_request.name}({json.dumps(tool_request.input)})")
        try:
            tool_output = run_tool(tool_request.name, tool_request.input)
            results.append({
                "type": "tool_result",
                "tool_use_id": tool_request.id,
                "content": json.dumps(tool_output),  # result is ALWAYS a string on the wire
                "is_error": False,                    # explicit > implicit (symmetric branches)
            })
        except Exception as exc:   # error = data for the model, never a crash
            results.append({
                "type": "tool_result",
                "tool_use_id": tool_request.id,
                "content": f"Error: {exc}",
                "is_error": True,
            })
    return results


def run_conversation(messages):
    for _round in range(5):                      # bounded, never while True
        response = chat(messages, tools=TOOLS)
        add_assistant_message(messages, response)   # FULL blocks preserved
        # Show each round's narration as it happens — the baby version of
        # walk-42's SSE progress streaming (show the WORK, not raw tokens).
        round_text = text_from_message(response)
        if round_text:
            print(f"  [claude] {round_text}")
        if response.stop_reason != "tool_use":
            return messages                         # done — final answer in history
        add_user_message(messages, run_tools(response))
    return messages                                  # budget spent — last reply stands


def text_from_history_entry(entry):
    """History entries are dicts whose content is a BLOCK LIST (we preserved
    it whole) — same extraction as text_from_message, dict edition."""
    content = entry["content"]
    if isinstance(content, str):
        return content
    return "\n".join(b.text for b in content if getattr(b, "type", None) == "text")


if __name__ == "__main__":
    messages = []
    add_user_message(messages, "What day is 103 days from today? Name the weekday.")
    messages = run_conversation(messages)

    last_assistant = [m for m in messages if m["role"] == "assistant"][-1]
    print("\n=== final answer ===")
    print(text_from_history_entry(last_assistant))
    rounds = sum(1 for m in messages if m["role"] == "assistant")
    print(f"\n(assistant rounds used: {rounds} — expect 3: get date -> add 103d -> answer)")
