"""Reads the starter lessons in this folder. One text file for each course.

# subject.topic | English title | Hindi title
== kind | English heading | Hindi heading
en: English text            (repeat for more lines)
hi: Hindi text
code: / output:             (the following lines, shared by both languages)
* right answer | in Hindi   (only in a "check")
- wrong answer | in Hindi
why: English | Hindi
"""

import re
from pathlib import Path

FOLDER = Path(__file__).parent
KINDS = {"text", "example", "diagram", "key_points", "summary", "check"}


def _pair(text):
    """English and Hindi, separated by " | ". One value serves both languages."""
    english, _, hindi = text.partition(" | ")
    return {"en": english.strip(), "hi": (hindi or english).strip()}


def read_course(path):
    lessons = []
    section = block = None
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if match := re.match(r"# (\S+) \| (.+)", line):
            # A code line may start with "#" too, so the subject.topic part is required.
            if re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+", match[1]):
                lesson = {"topic": match[1], "title": _pair(match[2]), "sections": []}
                lessons.append(lesson)
                section = block = None
                continue
        if match := re.match(r"== (\w+)(?: \| (.+))?$", line):
            if match[1] not in KINDS:
                raise ValueError(f"{path.name}:{number}: unknown kind {match[1]}")
            section = {
                "kind": match[1],
                "title": _pair(match[2] or ""),
                "body": {"en": [], "hi": []},
                "code": [],
                "output": [],
                "options": [],
                "answer": None,
                "why": {"en": "", "hi": ""},
            }
            lesson["sections"].append(section)
            block = None
        elif line in ("code:", "output:"):
            block = line[:-1]
        elif block:
            section[block].append(line)
        elif line.startswith(("en: ", "hi: ")):
            section["body"][line[:2]].append(line[4:])
        elif line.startswith(("* ", "- ")) and section and section["kind"] == "check":
            if line.startswith("* "):
                section["answer"] = len(section["options"])
            section["options"].append(_pair(line[2:]))
        elif line.startswith("why: "):
            section["why"] = _pair(line[5:])
        elif line.strip():
            raise ValueError(f"{path.name}:{number}: cannot read {line!r}")
    for lesson in lessons:
        for section in lesson["sections"]:
            for name in ("code", "output"):
                section[name] = "\n".join(section[name]).strip("\n")
            for language in ("en", "hi"):
                section["body"][language] = "\n".join(section["body"][language])
    return lessons


def read_library():
    return [lesson for path in sorted(FOLDER.glob("*.txt")) for lesson in read_course(path)]
