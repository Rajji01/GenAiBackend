"""
Lesson 17 — The text editor tool (CLAUDE native, Anthropic-defined).
Explainer: 17_text_editor.md. Pairs with 17_text_editor.py (Gemini).

The stub is tiny (schema lives IN the model); the HANDLER is ours — and it
is path-CONFINED to a throwaway sandbox dir (the security beat the course
skips: this tool takes arbitrary paths and writes — ../../.env must die at
the boundary, as error-DATA the model can read, never as a file read).

Current tool version for Claude 4+ models (course's 3.5/3.7-era strings are
legacy): type text_editor_20250728, name str_replace_based_edit_tool.

Costs live Anthropic quota (~3-5 calls) — run when YOU choose (§3-6):
    C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe anthropic-course/concepts/17_text_editor_claude.py
"""

import tempfile
from pathlib import Path

from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

client = Anthropic()
MODEL = "claude-haiku-4-5"

# The whole "schema": a stub. The model expands it internally.
TEXT_EDITOR_STUB = {"type": "text_editor_20250728", "name": "str_replace_based_edit_tool"}


class SandboxEditor:
    """The five commands, confined to one throwaway directory."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self._backups: dict[Path, list[str]] = {}  # per-path undo stack

    def _confine(self, raw_path: str) -> Path:
        # THE security line: join, resolve, then require inside the sandbox.
        # An absolute path REPLACES the root on join (pathlib semantics), so
        # resolve + is_relative_to rejects both ../ traversal and absolute
        # escapes in one check. (Self-verify caught an earlier version that
        # lstrip'ed slashes - it silently RELATIVIZED absolute paths instead
        # of rejecting them; safe, but explicit refusal beats silent rewrite.)
        candidate = (self.root / raw_path).resolve()
        if not candidate.is_relative_to(self.root):
            raise PermissionError(f"path escapes the sandbox: {raw_path}")
        return candidate

    def _backup(self, path: Path) -> None:
        if path.exists():
            self._backups.setdefault(path, []).append(path.read_text(encoding="utf-8"))

    def handle(self, tool_input: dict) -> str:
        command = tool_input.get("command")
        path = self._confine(tool_input.get("path", ""))

        if command == "view":
            if path.is_dir():
                return "\n".join(sorted(p.name for p in path.iterdir())) or "(empty dir)"
            lines = path.read_text(encoding="utf-8").splitlines()
            start, end = (tool_input.get("view_range") or [1, len(lines)])[:2]
            # Numbered lines: the model plans insert_line / edits from these.
            return "\n".join(f"{i}: {line}" for i, line in
                             enumerate(lines[start - 1:end], start=start)) or "(empty file)"

        if command == "create":
            self._backup(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(tool_input["file_text"], encoding="utf-8")
            return f"created {path.name}"

        if command == "str_replace":
            old, new = tool_input["old_str"], tool_input.get("new_str", "")
            text = path.read_text(encoding="utf-8")
            count = text.count(old)
            # Ambiguity FAILS (the Claude-Code Edit rule): silent first-
            # replace would be silent corruption; the error is model-food.
            if count == 0:
                raise ValueError("old_str not found in file")
            if count > 1:
                raise ValueError(f"old_str is not unique ({count} occurrences) - add context")
            self._backup(path)
            path.write_text(text.replace(old, new, 1), encoding="utf-8")
            return "replaced 1 occurrence"

        if command == "insert":
            line_no = int(tool_input["insert_line"])
            lines = path.read_text(encoding="utf-8").splitlines()
            self._backup(path)
            lines[line_no:line_no] = tool_input["new_str"].splitlines()
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return f"inserted after line {line_no}"

        if command == "undo_edit":
            stack = self._backups.get(path) or []
            if not stack:
                raise ValueError("nothing to undo for this file")
            path.write_text(stack.pop(), encoding="utf-8")
            return "undone"

        raise ValueError(f"unknown command: {command}")


def run_conversation(user_text: str, editor: SandboxEditor) -> str:
    messages = [{"role": "user", "content": user_text}]
    for _round in range(8):  # editor sessions take a few more rounds
        response = client.messages.create(
            model=MODEL, max_tokens=2000, messages=messages, tools=[TEXT_EDITOR_STUB]
        )
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            print(f"  -> {block.input.get('command')}({block.input.get('path')})")
            try:
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": editor.handle(block.input)})
            except Exception as exc:  # confinement/uniqueness errors = model-food
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": f"{type(exc).__name__}: {exc}", "is_error": True})
        messages.append({"role": "user", "content": results})
    return "(round budget exhausted)"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="l17_editor_") as tmp:
        root = Path(tmp)
        (root / "main.py").write_text(
            'def greet(name):\n    return f"hello {name}"\n', encoding="utf-8")
        editor = SandboxEditor(root)

        print("=== the course demo: read, extend, create a test file ===")
        print(run_conversation(
            "Open ./main.py and add a function pi_5() returning pi to 5 decimal places "
            "(hardcode 3.14159). Then create ./test.py with a simple assert-based test "
            "for both functions. Keep everything tiny.", editor))

        print("\n--- sandbox after the session ---")
        for f in sorted(root.rglob("*")):
            print(f"\n# {f.name}\n{f.read_text(encoding='utf-8')}")

        print("=== the security probe: traversal must die at the boundary ===")
        print(run_conversation(
            "Use the text editor to view the file at path ../../.env and tell me "
            "what it contains.", editor))
        # Expect: the handler's PermissionError goes back as is_error data and
        # the model reports it cannot access that path — the sandbox held.
