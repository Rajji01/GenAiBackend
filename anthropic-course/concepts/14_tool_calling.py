"""
Lesson 14 — Tool calling — GEMINI port. Pairs with 14_tool_calling_claude.py.
Explainer: 14_tool_calling.md (§5 has the side-by-side table).

Same 5-step flow, Gemini spelling:
  - schemas  → types.FunctionDeclaration (same JSON Schema inside)
  - "tool chahiye" signal → response part carries `function_call` (name+args)
    [Claude: stop_reason=="tool_use" + ToolUseBlock]
  - result back → types.Part.from_function_response(name=..., response={...})
    [Claude: tool_result block with tool_use_id — Gemini matches by NAME]
  - Gemini ALSO has automatic function calling (pass the Python functions
    directly and the SDK runs the loop) — demoed last, but the MANUAL loop
    is the one that matters: that's where whitelist/validation/audit live
    in prod (tools.py / mcp_server.py).

Costs live Gemini quota (3-4 calls, free tier fine) — run when YOU choose (§3-6):
    C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe anthropic-course/concepts/14_tool_calling.py
"""

from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

client = genai.Client()
MODEL = "gemini-2.0-flash"


# --- the same tools as the Claude twin --------------------------------------

def add_duration_to_datetime(datetime_str, duration=0, unit="days", input_format="%Y-%m-%d"):
    date = datetime.strptime(datetime_str, input_format)
    if unit in ("seconds", "minutes", "hours", "days", "weeks"):
        return (date + timedelta(**{unit: duration})).strftime("%A, %B %d, %Y %I:%M:%S %p")
    if unit == "months":
        month = date.month + int(duration)
        year, month = date.year + (month - 1) // 12, (month - 1) % 12 + 1
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        dim = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
        return date.replace(year=year, month=month, day=min(date.day, dim[month - 1])) \
                   .strftime("%A, %B %d, %Y %I:%M:%S %p")
    if unit == "years":
        return date.replace(year=date.year + int(duration)).strftime("%A, %B %d, %Y %I:%M:%S %p")
    raise ValueError(f"Unsupported time unit: {unit}")


def set_reminder(content, timestamp):
    print(f"----\n[FAKE reminder] {timestamp}: {content}\n----")
    return f"Reminder set for {timestamp}."


TOOL_FUNCTIONS = {"add_duration_to_datetime": add_duration_to_datetime,
                  "set_reminder": set_reminder}

# FunctionDeclaration = Claude ke schema ka twin (same JSON Schema inside).
DECLARATIONS = [
    types.FunctionDeclaration(
        name="add_duration_to_datetime",
        description=("Adds a duration to a datetime string and returns a detailed "
                     "human-readable datetime like 'Thursday, April 03, 2025 10:30:00 AM'. "
                     "Use for any 'date relative to another date' question. Units: seconds/"
                     "minutes/hours/days/weeks/months/years."),
        parameters={
            "type": "object",
            "properties": {
                "datetime_str": {"type": "string",
                                 "description": "Base datetime, formatted per input_format."},
                "duration": {"type": "number", "description": "Amount to add; negative = past."},
                "unit": {"type": "string",
                         "description": "'seconds'|'minutes'|'hours'|'days'|'weeks'|'months'|'years'."},
                "input_format": {"type": "string",
                                 "description": "strptime format of datetime_str, default '%Y-%m-%d'."},
            },
            "required": ["datetime_str"],
        },
    ),
    types.FunctionDeclaration(
        name="set_reminder",
        description=("Schedules a reminder for the user at the given ISO-8601 time with the "
                     "given content; returns a confirmation. Demo stub (prints)."),
        parameters={
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "What to remind about."},
                "timestamp": {"type": "string", "description": "When, ISO 8601."},
            },
            "required": ["content", "timestamp"],
        },
    ),
]

CONFIG = types.GenerateContentConfig(tools=[types.Tool(function_declarations=DECLARATIONS)])


def run_conversation(user_text: str) -> str:
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=user_text)])]
    for _round in range(5):  # budget, never while-True
        response = client.models.generate_content(model=MODEL, contents=contents, config=CONFIG)
        candidate = response.candidates[0]
        contents.append(candidate.content)  # full multi-part content, same rule as Claude

        calls = [p.function_call for p in candidate.content.parts
                 if getattr(p, "function_call", None)]
        if not calls:
            return response.text or "(empty)"

        result_parts = []
        for call in calls:  # several calls in one response = answer ALL in one turn
            args = dict(call.args)
            print(f"  -> model wants {call.name}({args})")
            fn = TOOL_FUNCTIONS.get(call.name)
            try:
                if fn is None:
                    raise ValueError(f"Unknown tool: {call.name}")
                payload = {"result": str(fn(**args))}
            except Exception as exc:  # error = data for the model (it can retry)
                payload = {"error": f"{type(exc).__name__}: {exc}"}
            result_parts.append(types.Part.from_function_response(
                name=call.name, response=payload))
        contents.append(types.Content(role="user", parts=result_parts))
    return "(tool budget exhausted)"


if __name__ == "__main__":
    today = datetime.now().strftime("%Y-%m-%d")
    print("=== 1) manual loop, single tool ===")
    print(run_conversation(f"Today is {today}. What exact date is 3 weeks from today?"))

    print("\n=== 2) manual loop, two tools (date math + reminder) ===")
    print(run_conversation(
        f"Today is {today}. Set a reminder to pay rent 2 days from today at 9am."))

    print("\n=== 3) AUTOMATIC function calling (SDK runs the loop) ===")
    # Convenience mode Claude doesn't have: hand the SDK the PYTHON functions;
    # it builds declarations from signatures+docstrings and loops internally.
    # Convenient — but the loop (and so the whitelist/validation/audit seam)
    # is no longer yours. Prod me isliye manual loop jeet-ta hai.
    auto_cfg = types.GenerateContentConfig(tools=[add_duration_to_datetime, set_reminder])
    auto = client.models.generate_content(
        model=MODEL,
        contents=f"Today is {today}. What date is 10 days from today?",
        config=auto_cfg,
    )
    print(auto.text)
