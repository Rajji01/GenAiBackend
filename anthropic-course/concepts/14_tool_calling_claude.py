"""
Lesson 14 — Tool calling (CLAUDE native). Explainer: 14_tool_calling.md.
Pairs with 14_tool_calling.py (Gemini port). Notebook source: ../001_tools.ipynb.

THE five-step flow, run for real:
  1. user msg + tool schemas  →  2. multi-block reply (text + tool_use)
  →  3. WE execute the function  →  4. tool_result back (id-linked)
  →  5. final answer. Plus the error path (is_error=True — Claude reads
  the error and retries with fixed args) and multi-tool handling.

Costs live Anthropic quota (3-4 calls) — run when YOU choose (§3-6):
    C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe anthropic-course/concepts/14_tool_calling_claude.py
Key: ANTHROPIC_API_KEY from narration-enrichment/.env (gitignored).
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

client = Anthropic()
MODEL = "claude-haiku-4-5"


# --- the tools (notebook cell 2, trimmed) ----------------------------------

def add_duration_to_datetime(datetime_str, duration=0, unit="days", input_format="%Y-%m-%d"):
    # Everything arrives as strings/JSON — parse AT the boundary; a parse
    # error here is a MESSAGE TO THE MODEL, not a crash (see the loop).
    date = datetime.strptime(datetime_str, input_format)
    if unit in ("seconds", "minutes", "hours", "days", "weeks"):
        new_date = date + timedelta(**{unit: duration})
    elif unit == "months":
        month = date.month + duration
        year, month = date.year + (month - 1) // 12, (month - 1) % 12 + 1
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        dim = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
        new_date = date.replace(year=year, month=month, day=min(date.day, dim[month - 1]))
    elif unit == "years":
        new_date = date.replace(year=date.year + duration)
    else:
        raise ValueError(f"Unsupported time unit: {unit}")  # model-readable error
    return new_date.strftime("%A, %B %d, %Y %I:%M:%S %p")


def set_reminder(content, timestamp):
    print(f"----\n[FAKE reminder] {timestamp}: {content}\n----")
    return f"Reminder set for {timestamp}."


TOOL_FUNCTIONS = {
    "add_duration_to_datetime": add_duration_to_datetime,
    "set_reminder": set_reminder,
}

TOOLS = [
    {
        "name": "add_duration_to_datetime",
        "description": (
            "Adds a duration to a datetime string and returns the resulting datetime as a "
            "detailed, human-readable string like 'Thursday, April 03, 2025 10:30:00 AM'. "
            "Use it whenever the user asks about a date/time relative to another date "
            "(e.g. '3 weeks from today'). Handles seconds/minutes/hours/days/weeks/months/"
            "years, including month-length and leap-year edge cases."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "datetime_str": {"type": "string",
                                 "description": "The base datetime, formatted per input_format."},
                "duration": {"type": "number",
                             "description": "Amount to add; negative = past. Default 0."},
                "unit": {"type": "string",
                         "description": "'seconds'|'minutes'|'hours'|'days'|'weeks'|'months'|'years'. Default 'days'."},
                "input_format": {"type": "string",
                                 "description": "strptime format of datetime_str. Default '%Y-%m-%d'."},
            },
            "required": ["datetime_str"],
        },
    },
    {
        "name": "set_reminder",
        "description": (
            "Schedules a reminder notification for the user at the given time with the given "
            "content. Use it when the user asks to be reminded about something. Returns a "
            "confirmation string. (Demo stub — prints instead of persisting.)"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "What to remind the user about."},
                "timestamp": {"type": "string",
                              "description": "When to fire, ISO 8601 (YYYY-MM-DDTHH:MM:SS)."},
            },
            "required": ["content", "timestamp"],
        },
    },
]


# --- the loop (the part the notebook builds toward) -------------------------

def run_conversation(user_text: str) -> str:
    messages = [{"role": "user", "content": user_text}]
    for _round in range(5):  # budget, never while-True (the P5 lesson)
        response = client.messages.create(
            model=MODEL, max_tokens=1000, messages=messages, tools=TOOLS
        )
        # CRITICAL: append the WHOLE multi-block content, never just the text —
        # dropping the tool_use block orphans the tool_result and 400s the next call.
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")

        # One response may carry SEVERAL tool_use blocks — answer ALL of them
        # in ONE user message (id-linked), or the API rejects the turn.
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            print(f"  -> model wants {block.name}({json.dumps(block.input)})")
            fn = TOOL_FUNCTIONS.get(block.name)
            try:
                if fn is None:
                    raise ValueError(f"Unknown tool: {block.name}")
                output = str(fn(**block.input))
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": output})
            except Exception as exc:  # error = DATA for the model, not a crash
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": f"{type(exc).__name__}: {exc}",
                                "is_error": True})
        messages.append({"role": "user", "content": results})
    return "(tool budget exhausted)"


if __name__ == "__main__":
    today = datetime.now().strftime("%Y-%m-%d")
    print("=== 1) single tool ===")
    print(run_conversation(
        f"Today is {today}. What exact date is 3 weeks from today?"))
    print("\n=== 2) two tools in one ask (date math + reminder) ===")
    print(run_conversation(
        f"Today is {today}. Set a reminder to pay rent 2 days from today at 9am."))
    print("\n=== 3) the error path (bad unit forces a model retry) ===")
    print(run_conversation(
        f"Today is {today}. Add exactly one fortnight to today — if the tool rejects "
        f"'fortnight' as a unit, convert it yourself and retry with a supported unit."))
