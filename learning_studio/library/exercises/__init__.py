"""Reads the exercises for games and practice. One text file for each course.

# subject.topic
% kind level | English task | Hindi task     (level b, i or a; "output" and "error" need no task)
code: / lines: / fixed: / output:            (the following lines)
= right answer || another right answer       (for "fill")
& left | in Hindi => right | in Hindi        (for "match")
!! 2                                         (for "error": the line with the mistake)
hint: English | Hindi
why: English | Hindi                         (ends the exercise)

Kinds: fill (the gap is ___), output, arrange, error, match. The output is what the finished
code gives; the tests run it. For SQL, comments at the top describe the tables.
Add new ones at the end of a topic: their place gives them their name in the database.
"""

import re
from pathlib import Path

from learning_studio.library import pair

FOLDER = Path(__file__).parent
KINDS = {"fill", "output", "arrange", "error", "match"}
LEVELS = {"b": "beginner", "i": "intermediate", "a": "advanced"}
DEFAULT_TASK = {
    "output": {"en": "What does this code show?", "hi": "यह कोड क्या दिखाता है?"},
    "error": {"en": "Which line has the mistake?", "hi": "किस लाइन में गलती है?"},
}


def read_exercise_file(path):
    topics = []
    exercise = block = None
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if match := re.fullmatch(r"# ([a-z0-9-]+\.[a-z0-9-]+)", line):
            topics.append({"topic": match[1], "exercises": []})
            block = None
        elif match := re.fullmatch(r"% (\w+) ([bia])(?: \| (.+))?", line):
            if match[1] not in KINDS:
                raise ValueError(f"{path.name}:{number}: unknown kind {match[1]}")
            exercise = {
                "kind": match[1],
                "level": LEVELS[match[2]],
                "text": pair(match[3]) if match[3] else DEFAULT_TASK[match[1]],
                "code": [],
                "lines": [],
                "fixed": [],
                "output": [],
                "answers": [],
                "pairs": [],
                "line": None,
            }
            topics[-1]["exercises"].append(exercise)
            block = None
        elif line in ("code:", "lines:", "fixed:", "output:"):
            block = line[:-1]
        elif line.startswith("= "):
            exercise["answers"] = line[2:].split(" || ")
            block = None
        elif line.startswith("& "):
            left, right = line[2:].split(" => ")
            exercise["pairs"].append((pair(left), pair(right)))
        elif line.startswith("!! "):
            exercise["line"] = int(line[3:])
            block = None
        elif line.startswith("hint: "):
            exercise["hint"] = pair(line[6:])
            block = None
        elif line.startswith("why: "):
            exercise["why"] = pair(line[5:])
            for name in ("code", "fixed", "output"):
                exercise[name] = "\n".join(exercise[name])
        elif block:
            exercise[block].append(line)
        elif line.strip():
            raise ValueError(f"{path.name}:{number}: cannot read {line!r}")
    return topics


def read_exercises():
    return [topic for path in sorted(FOLDER.glob("*.txt")) for topic in read_exercise_file(path)]
