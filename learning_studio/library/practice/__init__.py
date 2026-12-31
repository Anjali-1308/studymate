"""Reads the quiz questions and flashcards in this folder. One text file for each course.

# subject.topic
? b | English question | Hindi question      (b, i or a is the level)
?tf b | English statement | Hindi statement  (then a line "true" or "false")
?out b                                       (what does this code show?)
code:                                        (the following lines)
* right answer | in Hindi
- wrong answer | in Hindi
why: English | Hindi                         (ends the question)
@ English front | Hindi front                (a flashcard)
= English back | Hindi back

Add new ones at the end of a topic: their place gives them their name in the database.
"""

import re
from pathlib import Path

from learning_studio.library import pair

FOLDER = Path(__file__).parent
LEVELS = {"b": "beginner", "i": "intermediate", "a": "advanced"}
OUTPUT_QUESTION = {"en": "What does this code show?", "hi": "यह कोड क्या दिखाता है?"}
TRUE_FALSE = [{"en": "True", "hi": "सही"}, {"en": "False", "hi": "गलत"}]


def read_practice_file(path):
    """One entry for each topic, with its questions and cards."""
    topics = []
    question = None
    in_code = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        is_option = line.startswith(("* ", "- "))
        if in_code and not is_option:
            question["code"].append(line)
        elif match := re.fullmatch(r"# ([a-z0-9-]+\.[a-z0-9-]+)", line):
            topics.append({"topic": match[1], "questions": [], "cards": []})
        elif match := re.fullmatch(r"\?(tf|out)? ([bia])(?: \| (.+))?", line):
            question = {
                "kind": "true_false" if match[1] == "tf" else "mcq",
                "is_output": match[1] == "out",
                "level": LEVELS[match[2]],
                "text": pair(match[3]) if match[3] else OUTPUT_QUESTION,
                "code": [],
                "options": [],
                "answer": None,
            }
            topics[-1]["questions"].append(question)
        elif line == "code:":
            in_code = True
        elif is_option:
            in_code = False
            if line.startswith("* "):
                question["answer"] = len(question["options"])
            question["options"].append(pair(line[2:]))
        elif line in ("true", "false"):
            question["options"] = TRUE_FALSE
            question["answer"] = 0 if line == "true" else 1
        elif line.startswith("why: "):
            question["why"] = pair(line[5:])
            question["code"] = "\n".join(question["code"])
        elif line.startswith("@ "):
            topics[-1]["cards"].append({"front": pair(line[2:])})
        elif line.startswith("= "):
            topics[-1]["cards"][-1]["back"] = pair(line[2:])
        elif line.strip():
            raise ValueError(f"{path.name}:{number}: cannot read {line!r}")
    return topics


def read_practice():
    return [topic for path in sorted(FOLDER.glob("*.txt")) for topic in read_practice_file(path)]
