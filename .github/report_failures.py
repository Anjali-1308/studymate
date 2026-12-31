"""Shows failed tests as annotations, so the reason is visible on the run page."""

import re
import sys
from pathlib import Path

MAX_TESTS = 8  # GitHub keeps ten annotations per step.
MAX_LENGTH = 3000

log = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
parts = re.split(r"^={70}\n(?=(?:ERROR|FAIL): )", log, flags=re.MULTILINE)[1:]
# The last part is followed by the totals, and then by whatever the tests printed.
parts = [re.split(r"^-{70}\n(?=Ran \d)", part, flags=re.MULTILINE)[0] for part in parts]
reports = [(part.splitlines()[0], part) for part in parts]
totals = re.findall(r"^(?:Ran \d+ tests?|FAILED \().*", log, flags=re.MULTILINE)
summary = "\n".join([*totals, *(title for title, _ in reports)]) or log[-MAX_LENGTH:]
reports = [*reports[:MAX_TESTS], ("Summary", summary)]


def escape(text):
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


for title, text in reports:
    title = escape(title).replace(":", "%3A").replace(",", "%2C")
    print(f"::error title={title}::{escape(text[-MAX_LENGTH:])}")
