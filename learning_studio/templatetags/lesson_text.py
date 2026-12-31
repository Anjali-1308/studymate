"""Shows lesson text with a few safe formats. Everything else is escaped."""

import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

CODE = re.compile(r"`([^`]+)`")
BOLD = re.compile(r"\*\*(.+?)\*\*")


def _inline(text):
    parts = []
    position = 0
    text = escape(text)
    for match in CODE.finditer(text):
        parts.append(BOLD.sub(r"<strong>\1</strong>", text[position : match.start()]))
        parts.append(f"<code>{match[1]}</code>")
        position = match.end()
    parts.append(BOLD.sub(r"<strong>\1</strong>", text[position:]))
    return "".join(parts)


@register.filter
def lesson_text(value):
    """Paragraphs, lists that start with "- ", **bold** and `code`."""
    html, items = [], []

    def close_list():
        if items:
            html.append(f"<ul>{''.join(items)}</ul>")
            items.clear()

    for line in str(value).splitlines():
        line = line.strip()
        if line.startswith("- "):
            items.append(f"<li>{_inline(line[2:])}</li>")
        elif line:
            close_list()
            html.append(f"<p>{_inline(line)}</p>")
        else:
            close_list()
    close_list()
    return mark_safe("".join(html))
