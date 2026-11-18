"""
Lesson 15 — The conversation loop — GEMINI port. Pairs with 15_tool_loop_claude.py.
Explainer: 15_tool_loop.md (§5 names the spelling differences).

Same chaining demo ("What day is 103 days from today?" — the model must call
get_current_datetime FIRST, then add_duration_to_datetime on its result), same
loop shape; Gemini spelling:
  - exit check = "no function_call parts in the reply" (Claude: stop_reason)
  - results go back as Part.from_function_response (name-matched, no id)
  - history keeps the candidate's FULL content (same preserve-the-blocks rule)

Costs live Gemini quota (~3 calls, free tier fine) — run when YOU choose (§3-6):
    C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe anthropic-course/concepts/15_tool_loop.py
"""

from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

client = genai.Client()
MODEL = "gemini-2.0-flash"


# --- the chaining pair --------------------------------------------------------

def get_current_datetime(date_format="%Y-%m-%d %H:%M:%S"):
    if not date_format:
        raise ValueError("date_format cannot be empty")
    return datetime.now().strftime(date_format)


def add_duration_to_datetime(datetime_str, duration=0, unit="days", input_format="%Y-%m-%d"):
    date = datetime.strptime(datetime_str, input_format)
    if unit in ("seconds", "minutes", "hours", "days", "weeks"):
        return (date + timedelta(**{unit: int(duration)})).strftime("%A, %B %d, %Y %I:%M:%S %p")
    raise ValueError(f"Unsupported time unit: {unit}")


def set_reminder(content, timestamp):
    print(f"----\n[FAKE reminder] {timestamp}: {content}\n----")
    return f"Reminder set for {timestamp}."


TOOL_FUNCTIONS = {"get_current_datetime": get_current_datetime,
                  "add_duration_to_datetime": add_duration_to_datetime,
                  "set_reminder": set_reminder}

DECLARATIONS = [
    types.FunctionDeclaration(
        name="get_current_datetime",
        description=("Returns the current date/time formatted per the given strftime format. "
                     "Use whenever the question depends on 'now' or 'today'."),
        parameters={"type": "object", "properties": {
            "date_format": {"type": "string",
                            "description": "strftime format, default '%Y-%m-%d %H:%M:%S'."}},
            "required": []},
    ),
    types.FunctionDeclaration(
        name="add_duration_to_datetime",
        description=("Adds a duration to a datetime string; returns a detailed human-readable "
                     "datetime. Use AFTER the base date is known (e.g. from get_current_datetime)."),
        parameters={"type": "object", "properties": {
            "datetime_str": {"type": "string", "description": "Base datetime per input_format."},
            "duration": {"type": "number", "description": "Amount to add; negative = past."},
            "unit": {"type": "string", "description": "'seconds'|'minutes'|'hours'|'days'|'weeks'."},
            "input_format": {"type": "string", "description": "strptime format, default '%Y-%m-%d'."}},
            "required": ["datetime_str"]},
    ),
    types.FunctionDeclaration(
        name="set_reminder",
        description=("Schedules a reminder for the user at the given ISO-8601 time with the "
                     "given content; compute the exact timestamp FIRST if the user gave a "
                     "relative date. Returns a confirmation. Demo stub (prints)."),
        parameters={"type": "object", "properties": {
            "content": {"type": "string", "description": "What to remind about."},
            "timestamp": {"type": "string", "description": "When, ISO 8601."}},
            "required": ["content", "timestamp"]},
    ),
]

CONFIG = types.GenerateContentConfig(tools=[types.Tool(function_declarations=DECLARATIONS)])


# --- the loop -------------------------------------------------------------------

def run_tools(parts):
    """Gemini's run_tools: every function_call part answered in ONE user turn."""
    result_parts = []
    for part in parts:
        call = getattr(part, "function_call", None)
        if not call:
            continue
        args = dict(call.args)
        print(f"  -> round wants {call.name}({args})")
        try:
            payload = {"result": str(TOOL_FUNCTIONS[call.name](**args))}
        except Exception as exc:        # error = data; the model can retry
            payload = {"error": f"{type(exc).__name__}: {exc}"}
        result_parts.append(types.Part.from_function_response(name=call.name, response=payload))
    return result_parts


def run_conversation(user_text):
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=user_text)])]
    for _round in range(5):                       # bounded, never while True
        response = client.models.generate_content(model=MODEL, contents=contents, config=CONFIG)
        candidate = response.candidates[0]
        contents.append(candidate.content)        # FULL content preserved
        results = run_tools(candidate.content.parts)
        if not results:                           # no function_call = final answer
            return response.text or "(empty)", contents
        contents.append(types.Content(role="user", parts=results))
    return "(tool budget exhausted)", contents


if __name__ == "__main__":
    print("=== demo 1: chaining (103 days from today) ===")
    answer, history = run_conversation("What day is 103 days from today? Name the weekday.")
    print("\n--- final answer ---")
    print(answer)
    rounds = sum(1 for c in history if c.role == "model")
    print(f"(model rounds: {rounds} — expect 3: get date -> add 103d -> answer)")

    print("\n=== demo 2 (part 4): compute THEN act — the 3-tool reminder chain ===")
    answer, _ = run_conversation(
        "Set a reminder for my doctor's appointment. It's 177 days after Jan 1st, 2050.")
    print("\n--- final answer ---")
    print(answer)
    # Expect: add_duration('2050-01-01', 177) -> June 27, 2050 -> set_reminder.
