#!/usr/bin/env python3
"""Read-only Markdown task and due-date auditor (standard library only)."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date
import json
from pathlib import Path
import re
import sys


TASK = re.compile(r"^[ \t]*(?:[-+*]|\d+[.)])[ \t]+\[([ xX])\](?:[ \t]+(.*)|[ \t]*)$")
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
DUE_MARKER = re.compile(r"(?<![\w@])@due\b")
DUE = re.compile(r"@due\(([0-9]{4}-[0-9]{2}-[0-9]{2})\)")
STRICT_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
STATUSES = ("overdue", "today", "upcoming", "later", "unscheduled", "done", "invalid")


@dataclass(frozen=True)
class Task:
    file: str
    line: int
    text: str
    due: str | None
    checked: bool
    status: str
    error: str | None


def parse_date(value: str) -> date:
    """Accept only a real calendar date in YYYY-MM-DD notation."""
    if not STRICT_DATE.fullmatch(value):
        raise ValueError("expected YYYY-MM-DD")
    return date.fromisoformat(value)


def parse_due(content: str) -> tuple[date | None, str | None]:
    markers = list(DUE_MARKER.finditer(content))
    if not markers:
        return None, None
    if len(markers) != 1:
        return None, "multiple @due markers"
    match = DUE.match(content, markers[0].start())
    if match is None:
        return None, "expected @due(YYYY-MM-DD)"
    try:
        return parse_date(match[1]), None
    except ValueError:
        return None, "invalid calendar date"


def categorize(due: date | None, checked: bool, error: str | None, today: date, days: int) -> str:
    if error:
        return "invalid"
    if checked:
        return "done"
    if due is None:
        return "unscheduled"
    delta = (due - today).days
    if delta < 0:
        return "overdue"
    if delta == 0:
        return "today"
    if delta <= days:
        return "upcoming"
    return "later"


def scan(markdown: str, filename: str, today: date, days: int) -> list[Task]:
    """Recognize a documented Markdown subset, excluding fenced code."""
    if days < 0:
        raise ValueError("days must be nonnegative")
    tasks = []
    fence: str | None = None
    for lineno, line in enumerate(markdown.splitlines(), 1):
        fence_match = FENCE.match(line)
        if fence is not None:
            if fence_match:
                marker, suffix = fence_match.groups()
                if marker[0] == fence[0] and len(marker) >= len(fence) and not suffix.strip():
                    fence = None
            continue
        if fence_match:
            fence = fence_match[1]
            continue
        match = TASK.match(line)
        if not match:
            continue
        checked = match[1].lower() == "x"
        content = (match[2] or "").strip()
        due, error = parse_due(content)
        status = categorize(due, checked, error, today, days)
        tasks.append(Task(filename, lineno, content, due.isoformat() if due else None,
                          checked, status, error))
    return tasks


def scan_files(files: list[Path], today: date, days: int) -> list[Task]:
    results = []
    seen: set[Path] = set()
    for path in files:
        if path.is_symlink() or not path.is_file():
            raise ValueError("inputs must be regular, nonsymlink files")
        resolved = path.resolve()
        if resolved in seen:
            raise ValueError("duplicate input file")
        seen.add(resolved)
        content = path.read_text(encoding="utf-8-sig")
        results.extend(scan(content, str(path), today, days))
    return results


def summary(tasks: list[Task]) -> dict[str, int]:
    counts = Counter(task.status for task in tasks)
    return {status: counts[status] for status in STATUSES}


def safe_display(value: str) -> str:
    """Escape non-printable characters to avoid injecting terminal controls."""
    return "".join(ch if ch.isprintable() else repr(ch)[1:-1] for ch in value)


def render(tasks: list[Task], today: date, days: int, fmt: str) -> str:
    counts = summary(tasks)
    if fmt == "json":
        return json.dumps({"today": today.isoformat(), "upcoming_days": days,
                           "summary": counts, "tasks": [asdict(task) for task in tasks]},
                          ensure_ascii=False, indent=2)
    lines = [f"Audit date: {today.isoformat()} | upcoming: {days} days",
             " | ".join(f"{key}={value}" for key, value in counts.items())]
    for task in tasks:
        location = f"{safe_display(task.file)}:{task.line}"
        suffix = f" ({task.error})" if task.error else ""
        lines.append(f"{task.status:11} {task.due or '----------'}  {location}  "
                     f"{safe_display(task.text)}{suffix}")
    return "\n".join(lines)


def nonnegative(value: str) -> int:
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected an integer") from error
    if number < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return number


def cli_date(value: str) -> date:
    try:
        return parse_date(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected a valid date YYYY-MM-DD") from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="explicit UTF-8 Markdown files")
    parser.add_argument("--today", type=cli_date, default=date.today(),
                        help="audit reference date, default: local calendar date")
    parser.add_argument("--days", type=nonnegative, default=7,
                        help="upcoming window, inclusive (default: 7)")
    parser.add_argument("--format", choices=("text", "json"), default="text", dest="fmt")
    parser.add_argument("--fail-overdue", action="store_true",
                        help="also return 1 if any open task is overdue")
    args = parser.parse_args(argv)
    try:
        tasks = scan_files(args.files, args.today, args.days)
        print(render(tasks, args.today, args.days, args.fmt))
    except (OSError, UnicodeError, ValueError):
        # Avoid echoing input filenames or potentially sensitive content in errors.
        print("markdown-task-audit: could not read input (regular UTF-8 file required; no duplicates)",
              file=sys.stderr)
        return 2
    if any(task.error for task in tasks):
        return 2
    if args.fail_overdue and any(task.status == "overdue" for task in tasks):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
