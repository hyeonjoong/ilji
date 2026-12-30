from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import __version__
from .diary import build
from .keep import KeepError, append, schedule
from .render import markdown


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ilji", description="A work diary from Claude Code records and git, checked against the disk. No network, no model.")
    p.add_argument("when", nargs="?", default="today", help="today, yesterday, a date such as 2026-03-01, week, or schedule (prints a cron line or launchd file)")
    p.add_argument("day", nargs="?", help="with week: a date in the week you want (weeks start on Monday)")
    p.add_argument("--lang", choices=("en", "ko"), default="en")
    p.add_argument("--append", metavar="FILE", help="add the entry to this file, once")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    p.add_argument("--exclude", action="append", default=[], metavar="NAME_OR_PATH", help="leave out a project, by folder name (* works) or path. Can be given more than once")
    p.add_argument("--gap", type=float, default=10, metavar="MINUTES", help="pauses longer than this are not work (default 10)")
    p.add_argument("--max", type=int, default=12, metavar="N", help="rows shown per list, 0 for all (default 12)")
    p.add_argument("--tz", help="time zone such as Asia/Seoul (default: this computer's)")
    p.add_argument("--claude-dir", metavar="DIR", help="default: CLAUDE_CONFIG_DIR or ~/.claude")
    p.add_argument("--programs", action="store_true", help="also take prompts of runs started by a program (claude -p, SDK) as yours")
    p.add_argument("--at", default="00:10", help="with schedule: the time of day (default 00:10, for the day before)")
    p.add_argument("--launchd", action="store_true", help="with schedule: print a launchd file for macOS")
    p.add_argument("--version", action="version", version=__version__)
    return p


def _day(text: str, p: argparse.ArgumentParser) -> date:
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            raise ValueError
        day = date.fromisoformat(text)
        if day.year < 2000:  # no records are that old, and some computers cannot reckon with such dates
            raise ValueError
        return day
    except ValueError:
        p.error(f"{text!r} is not a date like 2026-03-01, nor today, yesterday, week or schedule")


def _schedule(a: argparse.Namespace, p: argparse.ArgumentParser) -> str:
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", a.at)
    if not m:
        p.error(f"--at {a.at!r} is not a time like 00:10")
    if not a.append:
        p.error("schedule needs --append FILE, the diary to write to")
    args = ["yesterday", "--append", os.path.abspath(os.path.expanduser(a.append)), "--lang", a.lang, "--gap", f"{a.gap:g}", "--max", str(a.max)]
    args += [x for e in a.exclude for x in ("--exclude", os.path.abspath(os.path.expanduser(e)) if "/" in e or "\\" in e else e)]
    claude = a.claude_dir or os.environ.get("CLAUDE_CONFIG_DIR")  # cron does not know the variables of this shell
    for flag, value in (("--tz", a.tz), ("--claude-dir", claude and os.path.abspath(os.path.expanduser(claude)))):
        args += [flag, value] if value else []
    return schedule(args + (["--programs"] if a.programs else []), int(m[1]), int(m[2]), a.launchd)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = _parser()
    a = p.parse_args(argv)
    if not 0 < a.gap <= 1440:
        p.error("--gap must be more than 0 and at most 1440 minutes")
    if a.max < 0:
        p.error("--max must be 0 or more")
    if a.json and a.append:
        p.error("--json prints and --append writes Markdown, so use one of them")
    if a.when == "schedule":
        print(_schedule(a, p), end="")
        print("Nothing was installed. Add the line with crontab -e, or save the launchd file in ~/Library/LaunchAgents and load it with launchctl.", file=sys.stderr)
        return 0
    if a.day and a.when != "week":
        p.error("a second date goes only with week")
    try:
        tz = ZoneInfo(a.tz) if a.tz else None
    except (KeyError, ValueError, OSError):
        p.error(f"unknown time zone {a.tz!r}. On Windows, pip install tzdata may be needed")
    today = datetime.now(tz).date()
    if a.when == "week":
        day = _day(a.day, p) if a.day else today
        first = day - timedelta(days=day.weekday())
        last = first + timedelta(days=6)
        key = f"week {first}"
    else:
        first = last = {"today": today, "yesterday": today - timedelta(days=1)}.get(a.when) or _day(a.when, p)
        key = str(first)
    if first > today:
        p.error(f"{first} has not come yet")
    folder = Path(a.claude_dir or os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser() / "projects"
    if not folder.is_dir():
        print(f"No Claude Code records: {folder} does not exist. Name the folder that holds projects with --claude-dir.", file=sys.stderr)
        return 1
    report = build(first, last, tz, folder, a.gap * 60, a.exclude, a.programs)
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return 0
    text = markdown(report, a.lang, tz, a.max)
    if not a.append:
        print(text, end="")
        return 0
    file = Path(a.append).expanduser()
    try:
        done = append(file, key, text)
    except (KeepError, OSError) as e:
        print(f"Nothing was added. {e}", file=sys.stderr)
        return 1
    if done is False:
        print(f"The entry for {key} is already in {file}. Nothing was added.")
    else:
        print(f"Added the entry for {key} to {file}." + (f" The file as it was: {done}" if done else ""))
        if report["partial"]:
            print("The period is not over, and an entry is never updated. Work done later will be missing from it.")
    return 0
