"""Demo task for the smoke dataset: a toy narration classifier.
A real customer task would call their LLM here - EvalOps never does."""


def classify(case_input):
    text = (case_input["narration"] if isinstance(case_input, dict) else str(case_input)).lower()
    if "swiggy" in text or "zomato" in text:
        return "food"
    if "uber" in text or "ola" in text:
        return "transport"
    return "other"
