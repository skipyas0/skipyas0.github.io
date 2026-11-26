"""Parse the workout notes into public stats data.

Note format (one note per session):

    Date: [[2025-09-07]]
    Type: Lower            (optional)
    Start: 10:50           (optional; only used for the duration)
    End: 12:20             (optional)

    Bench Press            an exercise name line ...
    W 100 R 5 E 7          ... followed by its sets: W weight, R reps, E effort,
    W 80 R 6 E 7 (paused)      D distance, T time (any subset, any order)

What gets published per session: date, type, duration in minutes, and each exercise's
sets as numbers. Clock times, comments and anything else in the note stay private.
"""
import re
from pathlib import Path

HEADER = re.compile(r"^\s*(date|type|start|end)\b\s*:*\s*(.*)$", re.I)
SET_START = re.compile(r"^\s*[WREDT]\s*-?\d", re.I)
FIELD = re.compile(r"([WREDT])\s*(-?\d+(?:[.,]\d+)?(?::\d{1,2})?)", re.I)
DATE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
CLOCK = re.compile(r"^(\d{1,2})[:.](\d{2})$")


def number(text):
    if ":" in text:  # T 1:30 → seconds
        m, s = text.split(":")
        return int(m) * 60 + int(s)
    value = float(text.replace(",", "."))
    return int(value) if value.is_integer() else value


def clock_minutes(text):
    m = CLOCK.match(text.strip())
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def clean_name(line):
    name = re.sub(r"\[\[([^\]|]*\|)?([^\]]*)\]\]", r"\2", line)  # [[Link|Alias]] → Alias
    name = re.sub(r"^[#>\-*\s]+", "", name)
    name = re.sub(r"\s*\(.*?\)\s*", " ", name)  # (comments)
    return re.sub(r"\s+", " ", name).strip(" :")


def parse_note(text):
    head, exercises, current = {}, [], None
    for line in text.splitlines():
        if not line.strip() or line.strip() == "---":
            continue
        h = HEADER.match(line)
        if h and not exercises:
            head[h.group(1).lower()] = h.group(2).strip()
        elif SET_START.match(line):
            fields = {k.lower(): number(v) for k, v in FIELD.findall(line)}
            if current is None:
                current = ["Unknown", []]
                exercises.append(current)
            current[1].append(fields)
        else:
            name = clean_name(line)
            if name:
                current = [name, []]
                exercises.append(current)
    return head, [e for e in exercises if e[1]]


def load(folder):
    """Return (sessions sorted by date, warnings)."""
    sessions, warnings = [], []
    for path in sorted(Path(folder).glob("*.md")):
        head, exercises = parse_note(path.read_text(encoding="utf-8"))
        date = DATE.search(head.get("date", ""))
        if not date:
            warnings.append(f"{path.name}: no date, skipped")
            continue
        session = {"date": "%s-%02d-%02d" % (date.group(1), int(date.group(2)), int(date.group(3)))}
        if head.get("type"):
            session["type"] = clean_name(head["type"])
        start, end = clock_minutes(head.get("start", "")), clock_minutes(head.get("end", ""))
        if start is not None and end is not None:
            minutes = (end - start) % (24 * 60)
            if 0 < minutes <= 5 * 60:
                session["min"] = minutes
        if not exercises and "min" not in session:  # an unfilled template
            warnings.append(f"{path.name}: no sets, skipped")
            continue
        session["ex"] = exercises
        sessions.append(session)
    sessions.sort(key=lambda s: s["date"])
    return sessions, warnings
