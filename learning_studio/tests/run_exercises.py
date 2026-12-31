"""Runs the code of our own exercises, to check them. Never for code from a learner."""

import itertools
import sqlite3
import subprocess
import sys


def run_python(code):
    """The output, or None after an error."""
    done = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=20, check=False
    )
    return done.stdout.strip() if done.returncode == 0 else None


def run_sql(code):
    """Build the tables from the comments at the top, then run the query."""
    comments = [line[2:].strip() for line in code.splitlines() if line.startswith("--")]
    query = "\n".join(line for line in code.splitlines() if not line.startswith("--"))
    database = sqlite3.connect(":memory:")
    for is_gap, group in itertools.groupby(comments, key=lambda line: not line):
        if is_gap:
            continue
        name, header, *rows = group
        columns = [column.strip() for column in header.split("|")]
        database.execute(f"CREATE TABLE {name} ({', '.join(columns)})")
        for row in rows:
            values = [cell.strip() for cell in row.split("|")]
            values = [int(value) if value.isdecimal() else value for value in values]
            places = ", ".join("?" * len(values))
            database.execute(f"INSERT INTO {name} VALUES ({places})", values)
    try:
        rows = database.execute(query).fetchall()
    except sqlite3.Error:
        return None
    finally:
        database.close()
    return "\n".join(" ".join(str(value) for value in row) for row in rows)


def problems(topic, exercise):
    """What is wrong with an exercise: a list of texts, empty when it is fine."""
    run = run_sql if topic.startswith("sql.") else run_python
    kind, code, output = exercise["kind"], exercise["code"], exercise["output"]
    if kind == "match":
        found = []
        for language in ("en", "hi"):
            for side in (0, 1):
                texts = [item[side][language] for item in exercise["pairs"]]
                if len(set(texts)) != len(texts) or len(texts) < 3:
                    found.append("pairs are not clear")
        return found
    if kind == "output":
        return [] if run(code) == output else ["wrong output"]
    if kind == "fill":
        if code.count("___") != 1 or not exercise["answers"]:
            return ["needs one gap and an answer"]
        return [
            f"wrong answer {answer}"
            for answer in exercise["answers"]
            if run(code.replace("___", answer)) != output
        ]
    if kind == "error":
        found = []
        if run(code) == output:
            found.append("there is no mistake")
        if run(exercise["fixed"]) != output:
            found.append("the solution is wrong")
        if not 1 <= (exercise["line"] or 0) <= len(code.splitlines()):
            found.append("the line does not exist")
        return found
    orders = {
        order
        for order in itertools.permutations(exercise["lines"])
        if run("\n".join([code, *order])) == output
    }
    return [] if orders == {tuple(exercise["lines"])} else ["not exactly one right order"]
