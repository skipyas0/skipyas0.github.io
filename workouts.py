"""Parse the workout notes into public stats data.

Note format (one note per session, see templates/Workout.md in the vault):

    Date: [[2026-11-25]]
    Type: Full-Body        (optional, Full-Body if missing)
    Start: 9:25            (optional; only used for the duration)
    End: 10:34             (optional)

    [Bench Press](../Exercises/Bench%20Press.md)     an exercise: a link to its note in
    W 100 R 5 RIR 2                                  Exercises/ (or plain text), then sets:
    W 100 R 5 RIR 0! (paused)                        W weight, R reps, RIR reps in reserve
                                                     (! = failed the last rep), D distance,
                                                     T time, in any order

Exercise names are resolved through Exercises/*.md: the file name is the canonical name and
its `aliases` property lists other spellings. Case, spaces and hyphens don't matter.

Old notes used E (effort) instead of RIR; it is still read and converted with E_TO_RIR.

What gets published per session: date, type, duration in minutes, and each exercise's sets
as numbers. Clock times, comments and anything else in the note stay private.
"""
import re
from pathlib import Path
from urllib.parse import unquote

DEFAULT_TYPE = "Full-Body"
# E (effort, the old scale) → (RIR, failed last rep). E 1–5 → 10 − E.
E_TO_RIR = {6: (4, False), 7: (2, False), 8: (1, False), 9: (0, False), 10: (0, True)}

HEADER = re.compile(r"^\s*(date|type|start|end)\b\s*:*\s*(.*)$", re.I)
SET_START = re.compile(r"^\s*(RIR|[WREDT])\s*-?\d", re.I)
RIR = re.compile(r"\bRIR\s*(\d+(?:[.,]\d+)?)\s*(!?)", re.I)
FIELD = re.compile(r"\b([WREDT])\s*(-?\d+(?:[.,]\d+)?(?::\d{1,2})?)", re.I)
MD_LINK = re.compile(r"^\s*\[[^\]]*\]\(([^)]+)\)")          # [Alias](../Exercises/Name.md)
WIKI_LINK = re.compile(r"^\s*\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")  # [[Name|Alias]]
DATE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
CLOCK = re.compile(r"^(\d{1,2})[:.](\d{2})$")


def name_key(name):
    return re.sub(r"[^a-z0-9°]", "", name.lower())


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
    """Exercise name from a line: the link target if it's a link, else the text sans (comments)."""
    link = MD_LINK.match(line)
    if link:
        return Path(unquote(link.group(1).split("#")[0])).stem.strip()
    link = WIKI_LINK.match(line)
    if link:
        return link.group(1).split("/")[-1].strip()
    name = re.sub(r"\[\[([^\]|]*\|)?([^\]]*)\]\]", r"\2", line)
    name = re.sub(r"^[#>\-*\s]+", "", name)
    name = re.sub(r"\s*\(.*?\)\s*", " ", name)
    return re.sub(r"\s+", " ", name).strip(" :")


def parse_set(line):
    fields = {}
    rir = RIR.search(line)
    if rir:
        fields["rir"] = number(rir.group(1))
        if rir.group(2):
            fields["f"] = 1
        line = line[:rir.start()] + " " + line[rir.end():]
    for k, v in FIELD.findall(line):
        fields[k.lower()] = number(v)
    e = fields.pop("e", None)
    if e is not None and "rir" not in fields:
        rir_value, failed = E_TO_RIR.get(round(e), (max(0, 10 - round(e)), False))
        fields["rir"] = rir_value
        if failed:
            fields["f"] = 1
    return fields


def parse_note(text):
    head, exercises, current = {}, [], None
    for line in text.splitlines():
        if not line.strip() or line.strip() == "---":
            continue
        h = HEADER.match(line)
        if h and not exercises:
            head[h.group(1).lower()] = h.group(2).strip()
        elif SET_START.match(line):
            if current is None:
                current = ["Unknown", []]
                exercises.append(current)
            current[1].append(parse_set(line))
        else:
            name = clean_name(line)
            if name:
                current = [name, []]
                exercises.append(current)
    return head, [e for e in exercises if e[1]]


def load(folder, aliases=None):
    """Return (sessions sorted by date, warnings).

    aliases: {any spelling: canonical name}, e.g. from Exercises/*.md; names not in it are kept
    as written and reported in warnings.
    """
    lookup = {name_key(k): v for k, v in (aliases or {}).items()}
    sessions, warnings, unknown = [], [], {}
    for path in sorted(Path(folder).glob("*.md")):
        head, exercises = parse_note(path.read_text(encoding="utf-8"))
        date = DATE.search(head.get("date", ""))
        if not date:
            warnings.append(f"{path.name}: no date, skipped")
            continue
        session = {"date": "%s-%02d-%02d" % (date.group(1), int(date.group(2)), int(date.group(3))),
                   "type": clean_name(head.get("type", "")) or DEFAULT_TYPE}
        start, end = clock_minutes(head.get("start", "")), clock_minutes(head.get("end", ""))
        if start is not None and end is not None:
            minutes = (end - start) % (24 * 60)
            if 0 < minutes <= 5 * 60:
                session["min"] = minutes
        if not exercises and "min" not in session:  # an unfilled template
            warnings.append(f"{path.name}: no sets, skipped")
            continue
        if lookup:
            for ex in exercises:
                canonical = lookup.get(name_key(ex[0]))
                if canonical:
                    ex[0] = canonical
                else:
                    unknown.setdefault(ex[0], path.name)
        session["ex"] = exercises
        sessions.append(session)
    warnings += [f"{note}: '{name}' has no note in Exercises/" for name, note in unknown.items()]
    sessions.sort(key=lambda s: s["date"])
    return sessions, warnings
