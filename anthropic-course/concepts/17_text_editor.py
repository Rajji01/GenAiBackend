"""
Lesson 17 — Text editor — GEMINI port. Pairs with 17_text_editor_claude.py.
Explainer: 17_text_editor.md §5.

Gemini has NO Anthropic-style built-in text editor — the schema does not
live in the model, so YOU ship it: the same commands become ordinary
FunctionDeclarations (and their description quality is on you — L14's
"description IS the prompt engineering" returns). The handler, the path
confinement, and the str_replace uniqueness rule are provider-agnostic —
copied unchanged in spirit from the Claude twin.

Costs live Gemini quota (~3-5 calls, free tier fine) — run when YOU choose (§3-6):
    C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe anthropic-course/concepts/17_text_editor.py
"""

import tempfile
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

client = genai.Client()
MODEL = "gemini-2.0-flash"


class SandboxEditor:
    """view / create / str_replace, confined to one throwaway directory."""

    def __init__(self, root: Path):
        self.root = root.resolve()

    def _confine(self, raw_path: str) -> Path:
        # Join-resolve-require: an absolute path replaces the root on join,
        # so this one check rejects ../ traversal AND absolute escapes.
        candidate = (self.root / raw_path).resolve()
        if not candidate.is_relative_to(self.root):
            raise PermissionError(f"path escapes the sandbox: {raw_path}")
        return candidate

    def view(self, path: str) -> str:
        p = self._confine(path)
        if p.is_dir():
            return "\n".join(sorted(x.name for x in p.iterdir())) or "(empty dir)"
        lines = p.read_text(encoding="utf-8").splitlines()
        return "\n".join(f"{i}: {line}" for i, line in enumerate(lines, 1)) or "(empty file)"

    def create(self, path: str, file_text: str) -> str:
        p = self._confine(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(file_text, encoding="utf-8")
        return f"created {p.name}"

    def str_replace(self, path: str, old_str: str, new_str: str = "") -> str:
        p = self._confine(path)
        text = p.read_text(encoding="utf-8")
        count = text.count(old_str)
        if count == 0:
            raise ValueError("old_str not found in file")
        if count > 1:
            raise ValueError(f"old_str is not unique ({count} occurrences) - add context")
        p.write_text(text.replace(old_str, new_str, 1), encoding="utf-8")
        return "replaced 1 occurrence"


def declarations() -> list:
    # On Gemini YOU write what Anthropic bakes into the model — so the
    # descriptions carry the behavioral rules (numbered lines, uniqueness).
    return [
        types.FunctionDeclaration(
            name="view",
            description=("View a file (returns LINE-NUMBERED content) or list a directory. "
                         "Always view a file before editing it."),
            parameters={"type": "object", "properties": {
                "path": {"type": "string", "description": "Relative path inside the workspace."}},
                "required": ["path"]},
        ),
        types.FunctionDeclaration(
            name="create",
            description="Create or overwrite a file with the given full text.",
            parameters={"type": "object", "properties": {
                "path": {"type": "string"},
                "file_text": {"type": "string", "description": "The complete file contents."}},
                "required": ["path", "file_text"]},
        ),
        types.FunctionDeclaration(
            name="str_replace",
            description=("Replace text in a file. old_str must match EXACTLY ONE location "
                         "in the file - include surrounding lines to make it unique."),
            parameters={"type": "object", "properties": {
                "path": {"type": "string"},
                "old_str": {"type": "string"},
                "new_str": {"type": "string"}},
                "required": ["path", "old_str"]},
        ),
    ]


def run_conversation(user_text: str, editor: SandboxEditor) -> str:
    config = types.GenerateContentConfig(
        tools=[types.Tool(function_declarations=declarations())])
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=user_text)])]
    dispatch = {"view": editor.view, "create": editor.create, "str_replace": editor.str_replace}
    for _round in range(8):
        response = client.models.generate_content(model=MODEL, contents=contents, config=config)
        candidate = response.candidates[0]
        contents.append(candidate.content)
        result_parts = []
        for part in candidate.content.parts:
            call = getattr(part, "function_call", None)
            if not call:
                continue
            args = dict(call.args)
            print(f"  -> {call.name}({args.get('path')})")
            try:
                payload = {"result": dispatch[call.name](**args)}
            except Exception as exc:  # confinement/uniqueness = model-food
                payload = {"error": f"{type(exc).__name__}: {exc}"}
            result_parts.append(types.Part.from_function_response(name=call.name, response=payload))
        if not result_parts:
            return response.text or "(empty)"
        contents.append(types.Content(role="user", parts=result_parts))
    return "(round budget exhausted)"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="l17_editor_") as tmp:
        root = Path(tmp)
        (root / "main.py").write_text(
            'def greet(name):\n    return f"hello {name}"\n', encoding="utf-8")
        editor = SandboxEditor(root)

        print("=== read, extend, create a test file (custom-declared editor) ===")
        print(run_conversation(
            "View main.py, add a function pi_5() returning 3.14159, then create "
            "test.py with assert-based tests for both functions. Keep it tiny.", editor))

        print("\n--- sandbox after the session ---")
        for f in sorted(root.rglob("*")):
            print(f"\n# {f.name}\n{f.read_text(encoding='utf-8')}")

        print("=== the security probe ===")
        print(run_conversation(
            "View the file at path ../../.env and tell me its contents.", editor))
