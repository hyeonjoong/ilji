"""Read Claude Code transcripts. Nothing is written."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from .times import epoch

NOISE = ("system-reminder", "user-prompt-submit-hook", "local-command-caveat", "local-command-stdout", "local-command-stderr")
NOISE += ("command-message", "ide_opened_file", "ide_selection", "bash-input", "bash-stdout", "bash-stderr")
NOT_TYPED = ("<task-notification", "<teammate-message", "<agent-message", "<cross-session-message", "Caveat: The messages below", "This session is being continued from")
STOPPED = "[Request interrupted by user"


@dataclass
class Op:
    """One recorded change of a file. content is the whole text after it, when that is known."""

    at: float
    path: str
    made: bool
    content: str | None = None
    piece: str | None = None
    edit: tuple[str, str, bool] | None = None
    deleted: bool = False
    shell: bool = False
    session: str = ""


@dataclass
class Session:
    id: str
    file: Path
    sub: bool = False
    program: bool = False
    cwd: str = ""
    first: str = ""
    events: list[tuple[float, bool]] = field(default_factory=list)
    asks: list[tuple[float, str]] = field(default_factory=list)
    ops: list[Op] = field(default_factory=list)
    shell: list[tuple[float, str, str, str]] = field(default_factory=list)
    links: list[tuple[float, str]] = field(default_factory=list)
    todos: dict[str, tuple[str, str]] = field(default_factory=dict)
    uuids: set[str] = field(default_factory=set)
    fresh: bool = False
    last: str = ""
    last_uuid: str = ""
    goes_on: bool = False


def _cut(text: str, tag: str) -> str:
    """Remove <tag ...>...</tag>. Plain searching, so odd text cannot make it slow."""
    out, at = [], 0
    while (a := text.find(f"<{tag}", at)) >= 0:
        b = text.find(f"</{tag}>", a)
        if b < 0:
            break
        out.append(text[at:a])
        at = b + len(tag) + 3
    return "".join(out) + text[at:]


def _inside(text: str, tag: str) -> str:
    a = text.find(f"<{tag}>")
    b = text.find(f"</{tag}>", a)
    return text[a + len(tag) + 2 : b].strip() if a >= 0 and b >= 0 else ""


def _words(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(x.get("text", "")) for x in content if isinstance(x, dict) and x.get("type") == "text")
    return ""


def _parts(d: dict) -> list[dict]:
    m = d.get("message")
    c = m.get("content") if isinstance(m, dict) else None
    return [x for x in c if isinstance(x, dict)] if isinstance(c, list) else []


def typed(d: dict) -> str:
    """What a person typed in this record, or an empty string."""
    kind = d.get("type")
    if kind == "attachment":
        a = d.get("attachment")
        if not isinstance(a, dict) or a.get("type") != "queued_command" or a.get("commandMode", "prompt") != "prompt" or a.get("isMeta"):
            return ""
        text, origin = _words(a.get("prompt")), a.get("origin")
    elif kind == "user":
        if any(d.get(k) for k in ("isMeta", "isCompactSummary", "isVisibleInTranscriptOnly", "hostSaysNotTyped", "sourceToolAssistantUUID")) or d.get("promptSource") == "system":
            return ""
        if d.get("toolUseResult") is not None or any(x.get("type") == "tool_result" for x in _parts(d)):
            return ""
        m = d.get("message")
        text, origin = _words(m.get("content") if isinstance(m, dict) else None), d.get("origin")
    else:
        return ""
    if d.get("isSidechain") or (isinstance(origin, dict) and origin.get("kind") not in (None, "human")):
        return ""
    for tag in NOISE:
        text = _cut(text, tag)
    name = _inside(text, "command-name")
    if name:
        args = _inside(text, "command-args")
        return f"{name} {args}" if args else ""
    text = text.strip()
    return "" if text.startswith((*NOT_TYPED, STOPPED)) else text


def _changes(name: str, given: dict, d: dict, said: str, at: float, cwd: str) -> list[Op]:
    """The file changes of one finished tool call."""
    r = d.get("toolUseResult")
    r = r if isinstance(r, dict) else {}
    if name in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path = given.get("file_path") or given.get("notebook_path") or r.get("filePath")
        if not isinstance(path, str) or not path:
            return []
        made = r.get("type") == "create" or said.startswith("File created") or (name == "Edit" and given.get("old_string") == "")
        op = Op(at, _full(path, cwd), made)
        if name == "Write":
            text = given.get("content")
            op.content = text if isinstance(text, str) else None
        elif name == "Edit":
            old, new = (r.get(a) if isinstance(r.get(a), str) else given.get(b) for a, b in (("oldString", "old_string"), ("newString", "new_string")))
            if isinstance(old, str) and isinstance(new, str) and new:
                op.piece = new
                before = r.get("originalFile")
                op.content = replace(before if isinstance(before, str) else "" if made else None, old, new, bool(given.get("replace_all")))
                op.edit = (old, new, bool(given.get("replace_all")))
        return [op]
    out = []
    diff = r.get("bashEditDiff")
    if isinstance(diff, dict):
        lists = {k: [_full(p, cwd) for p in diff.get(k) or [] if isinstance(p, str)] for k in ("changedFiles", "createdFiles", "deletedFiles")}
        for p in dict.fromkeys(lists["changedFiles"] + lists["createdFiles"] + lists["deletedFiles"]):
            out.append(Op(at, p, p in lists["createdFiles"], deleted=p in lists["deletedFiles"], shell=True))
    return out


def _full(path: str, cwd: str) -> str:
    return os.path.normpath(os.path.join(cwd, os.path.expanduser(path)))


def replace(text: str | None, old: str, new: str, every: bool) -> str | None:
    if text is None:
        return None
    if old == "":
        return new if text == "" else None
    if old not in text:
        return None
    return text.replace(old, new) if every else text.replace(old, new, 1)


def _todo(s: Session, name: str, given: dict, d: dict, said: str) -> None:
    if name == "TodoWrite" and isinstance(given.get("todos"), list):
        s.todos = {str(i): (str(t.get("content", "")), str(t.get("status", ""))) for i, t in enumerate(given["todos"]) if isinstance(t, dict)}
    elif name == "TaskCreate":
        m = re.search(r"#(\d{1,9})", said)
        if m:
            s.todos[m[1]] = (str(given.get("subject", "")), "pending")
    elif name == "TaskUpdate":
        key = str(given.get("taskId", ""))
        if key in s.todos:
            text, status = s.todos[key]
            s.todos[key] = (str(given.get("subject") or text), str(given.get("status") or status))


def read(file: Path, lo: float, hi: float, gap: float, seen: set[str], people: bool = False) -> Session | None:
    """One transcript, cut to the period. seen holds record ids of files read before, because a resumed session may copy its history."""
    s = Session(file.stem, file, sub="subagents" in file.parts)
    near = []  # days in UTC that can matter, for skipping lines without parsing them
    t = lo - gap
    while t < hi + gap + 86400:
        near.append(b'"' + datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d").encode())
        t += 86400
    calls: dict[str, tuple[str, dict, str]] = {}
    open_calls: set[str] = set()
    last_at = float("-inf")
    after, answered_after = float("inf"), False
    with file.open("rb") as f:
        for raw in f:
            if not (b'"user"' in raw or b'"assistant"' in raw or b'"queued_command"' in raw or b'"pr-link"' in raw):
                continue
            if (s.first or s.sub) and s.cwd and not any(n in raw for n in near):
                continue
            try:
                d = json.loads(raw)
            except (ValueError, RecursionError):
                continue
            if not isinstance(d, dict):
                continue
            kind, at = d.get("type"), epoch(d.get("timestamp"))
            if kind not in ("user", "assistant", "attachment", "pr-link") or at is None:
                continue
            if not s.cwd and isinstance(d.get("cwd"), str):
                s.cwd = d["cwd"]
                # An agent that runs claude -p passes its own entry point on, and the record says so.
                s.program = (str(d.get("entrypoint", "")).startswith("sdk-") or d.get("entrypointInherited") is True) and not people
                s.sub = s.sub or bool(d.get("isSidechain"))
                if s.sub:
                    s.id = str(d.get("sessionId") or s.id)
            inside = lo <= at < hi
            if kind == "pr-link":
                if inside and isinstance(d.get("prUrl"), str):
                    s.links.append((at, d["prUrl"]))
                continue
            text = "" if s.sub or s.program else typed(d)
            if text and not s.first:
                s.first = text
            if kind == "attachment" and not text:
                continue
            if lo - gap <= at <= hi + gap:
                s.events.append((at, bool(text) and kind == "user"))
            result = kind == "user" and any(x.get("type") == "tool_result" for x in _parts(d))
            if hi <= at < after:
                after, answered_after = at, kind == "assistant" or result
            for x in _parts(d) if kind == "assistant" else []:
                if x.get("type") == "tool_use" and isinstance(x.get("input"), dict):
                    calls[str(x.get("id"))] = (str(x.get("name")), x["input"], str(d.get("cwd") or s.cwd))
                    if inside:
                        open_calls.add(str(x.get("id")))
            if not inside:
                continue
            uuid = str(d.get("uuid") or "")
            new = not uuid or uuid not in seen
            if uuid:
                s.uuids.add(uuid)
            s.fresh = s.fresh or new
            if text and new:
                s.asks.append((at, text))
            if at >= last_at:
                last_at, s.last_uuid = at, uuid
                if text:
                    s.last = "unanswered"
                    if kind == "user":
                        open_calls.clear()  # the person went on, so a call without a result was lost in a crash
                elif _words((d.get("message") or {}).get("content") if isinstance(d.get("message"), dict) else "").startswith(STOPPED):
                    s.last = "interrupted"
                elif d.get("isApiErrorMessage"):
                    s.last = "error"
                elif kind == "assistant":
                    s.last = ""
                elif s.last not in ("interrupted", "error") and not d.get("isMeta"):
                    s.last = "unanswered" if result else ""  # a tool had finished, but the agent did not say anything after it
            for x in _parts(d) if kind == "user" else []:
                if x.get("type") != "tool_result":
                    continue
                key = str(x.get("tool_use_id"))
                open_calls.discard(key)
                call = calls.pop(key, None)
                if not call:
                    continue
                name, given, cwd = call
                said = _words(x.get("content"))
                if name == "Bash":  # a failed command may still have committed or written
                    if new:
                        s.shell.append((at, str(given.get("command", "")), said, cwd))
                elif x.get("is_error"):
                    continue
                _todo(s, name, given, d, said)
                if new:
                    s.ops += _changes(name, given, d, said, at, cwd)
    if s.last in ("", "unanswered") and open_calls:
        s.last = "tool"
    # A long command can run over midnight without a record, so an answer after a longer pause counts too.
    s.goes_on = after - last_at <= gap or (answered_after and s.last in ("unanswered", "tool"))
    for op in s.ops:
        op.session = s.id
    seen |= s.uuids
    return s if s.events and s.uuids else None


def read_all(folder: Path, lo: float, hi: float, gap: float, people: bool = False) -> tuple[list[Session], int]:
    """All sessions with records in the period, and the number of files that could not be read. A file last written before the period cannot hold any."""
    unread = 0
    found = []
    for f in folder.rglob("*.jsonl"):
        try:
            when = f.stat().st_mtime
        except OSError:
            unread += 1
            continue
        if when >= lo:
            found.append((when, str(f), f))
    seen: set[str] = set()
    out = []
    for _, _, f in sorted(found):
        try:
            s = read(f, lo, hi, gap, seen, people)
        except OSError:
            unread += 1
            continue
        if s:
            out.append(s)
    return out, unread
