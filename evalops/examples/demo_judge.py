"""Demo judge (stdlib, deterministic — stands in for an LLM judge behind the
same seam). Approves an output that is a non-empty string and not "unknown".

Contract: judge(case_input, output) -> bool. Anything else is an error."""


def approve_informative(case_input, output):
    return isinstance(output, str) and output.strip() != "" and output.strip().lower() != "unknown"
