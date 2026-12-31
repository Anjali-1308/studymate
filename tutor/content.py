"""Checks what the AI sent. Plain Python: nothing unexpected gets past this file."""

import json
import re

KINDS = ("text", "example", "key_points")
MAX_TOPICS = 40
MAX_SECTIONS = 20
FENCE = re.compile(r"^\s*```\w*\s*|\s*```\s*$")


class BadAnswer(ValueError):
    pass


def read_json(text):
    """The JSON object in an answer, also when the AI put it in a code block."""
    try:
        data = json.loads(FENCE.sub("", text), strict=False)
    except ValueError as error:
        raise BadAnswer("not JSON") from error
    if not isinstance(data, dict):
        raise BadAnswer("not an object")
    return data


def clean_course(data):
    """The course, or None when the AI says that this cannot be taught."""
    if data.get("can_teach") is False:
        return None
    topics, known = [], set()
    for item in _list(data, "topics")[:MAX_TOPICS]:
        title = _line(item, "title", 200)
        if title and title.casefold() not in known:
            known.add(title.casefold())
            topics.append(
                {
                    "title": title,
                    "about": _line(item, "about", 500),
                    "minutes": _number(item, "minutes", 15, 240, 45),
                    "importance": _number(item, "importance", 1, 3, 2),
                }
            )
    title = _line(data, "title", 100)
    if not title or len(topics) < 2:
        raise BadAnswer("no course")
    return {
        "title": title,
        "summary": _line(data, "summary", 1000),
        "is_exam": data.get("is_exam") is True,
        "topics": topics,
    }


def clean_sections(data):
    sections = []
    for item in _list(data, "sections")[:MAX_SECTIONS]:
        body, code = _text(item, "body", 8000), _text(item, "code", 5000)
        if body or code:
            kind = item.get("kind")
            sections.append(
                {
                    "kind": kind if kind in KINDS else "text",
                    "title": _line(item, "title", 200),
                    "body": body,
                    "code": code,
                }
            )
    if not sections:
        raise BadAnswer("no sections")
    return sections


def _list(data, name):
    value = data.get(name)
    if not isinstance(value, list):
        raise BadAnswer(f"no {name}")
    return [item for item in value if isinstance(item, dict)]


def _text(data, name, length):
    value = data.get(name)
    return value.replace("\x00", "").strip()[:length] if isinstance(value, str) else ""


def _line(data, name, length):
    return " ".join(_text(data, name, 5000).split())[:length]


def _number(data, name, least, most, default):
    value = data.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return int(min(max(value, least), most))
