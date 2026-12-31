"""Finds every text marked for translation, without needing the gettext tools."""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FUNCTIONS = {"_", "gettext", "gettext_lazy"}
TRANSLATE = re.compile(r"""{%\s*translate\s+(["'])(.+?)\1""")
BLOCK = re.compile(r"{%\s*blocktranslate[^%]*%}(.*?){%\s*endblocktranslate\s*%}", re.S)
VARIABLE = re.compile(r"{{\s*(\w+)\s*}}")


def _from_python(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in FUNCTIONS
            and node.args
            and isinstance(node.args[0], ast.Constant)
        ):
            yield node.args[0].value


def _from_template(path):
    text = path.read_text(encoding="utf-8")
    for match in TRANSLATE.finditer(text):
        yield match[2]
    for match in BLOCK.finditer(text):
        yield VARIABLE.sub(r"%(\1)s", match[1])


def find_messages():
    """Map each text to the files that use it."""
    messages = {}
    for path in sorted(ROOT.rglob("*")):
        relative = path.relative_to(ROOT)
        if not path.is_file() or relative.parts[0].startswith(".") or "tests" in relative.parts:
            continue
        if "venv" in relative.parts or "staticfiles" in relative.parts:
            continue
        if path.suffix == ".py":
            found = _from_python(path)
        elif "templates" in relative.parts and path.suffix in {".html", ".txt"}:
            found = _from_template(path)
        else:
            continue
        for message in found:
            messages.setdefault(message, set()).add(relative.as_posix())
    return messages
