"""Look at the disk and at git now. Read only."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path

from .transcripts import Op, replace

BIG = 20_000_000
SLACK = 2.0  # seconds a file time may be later than the record of the write
SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", ".tox", "target"}
WALK_FILES, WALK_SECONDS = 20_000, 3.0


def project_root(cwd: str) -> str:
    """The repository a folder belongs to. A worktree counts as its main repository. Without one, the folder itself."""
    if not cwd:
        return ""  # not the folder ilji was started in
    p = Path(cwd)
    for d in (p, *p.parents):
        g = d / ".git"
        try:
            if g.is_dir():
                return str(d)
            if g.is_file():
                m = re.match(r"gitdir: (.+)", g.read_text(encoding="utf-8", errors="replace"))
                main = re.match(r"(.+)[/\\]\.git[/\\]worktrees[/\\]", m[1]) if m else None
                return os.path.normpath(d / main[1]) if main else str(d)
        except OSError:
            break
    return os.path.normpath(cwd)


def under(path: str, folder: str) -> bool:
    a, b = os.path.normcase(path), os.path.normcase(folder)
    return a == b or a.startswith(b.rstrip("/\\") + os.sep)


def is_temporary(path: str) -> bool:
    roots = {tempfile.gettempdir(), os.path.realpath(tempfile.gettempdir())}
    if os.name != "nt":
        roots |= {"/tmp", "/private/tmp", "/var/folders", "/private/var/folders", "/var/tmp"}
    return any(under(path, r) for r in roots)


def _text(path: str) -> str | None:
    """The text of a file with line ends and a byte order mark evened out, or None."""
    try:
        if os.path.getsize(path) > BIG:
            return None
        return _even(Path(path).read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):
        return None


def _even(text: str) -> str:
    return text.replace("\r\n", "\n").removeprefix("\ufeff")


def _written(path: str) -> float | None:
    """The file time, -1 when there is no such file, None when it cannot be known, such as in a folder that may not be read."""
    try:
        return max(0.0, os.path.getmtime(path))
    except (FileNotFoundError, NotADirectoryError):
        return -1.0
    except (OSError, ValueError):
        return None


def file_states(ops: list[Op]) -> list[dict]:
    """One row per file: what the records say the text should be, compared with what is there.

    state: same, changed, gone, removed or unknown (it could not be looked at).
    how: content (whole text compared), edit (only the last edit looked for), time (only the file time compared),
    differs (another text than recorded, but written at that moment) or there (removed that day, and there again).
    """
    rows: dict[str, dict] = {}
    for op in sorted(ops, key=lambda o: o.at):
        r = rows.setdefault(op.path, {"path": op.path, "made": op.made, "want": None, "sessions": []})
        content = op.content
        if content is None and op.edit and r["want"] is not None:
            content = replace(r["want"], *op.edit)
        r |= {"want": None if op.deleted else content, "piece": op.piece, "deleted": op.deleted, "at": op.at}
        if op.session not in r["sessions"]:
            r["sessions"].append(op.session)
    out = []
    for r in rows.values():
        want, piece = r["want"], r["piece"]
        how = "time"
        wrote = _written(r["path"])
        if wrote is None:
            state = "unknown"
        elif wrote < 0:
            state = "removed" if r["deleted"] else "gone"
        else:
            untouched = wrote <= r["at"] + SLACK
            now = _text(r["path"]) if want is not None or piece else None
            if r["deleted"]:
                state, how = "changed", "there"
            elif want is not None and now is not None:
                how = "content"
                state = "same" if now == _even(want) else "changed"
                # The tool may tidy text before writing it. A file time right at the write says it is still the agent's.
                if state == "changed" and r["at"] - 10 <= wrote <= r["at"] + SLACK:
                    state, how = "same", "differs"
            elif piece and now is not None and not untouched:
                how = "edit"
                state = "same" if _even(piece) in now else "changed"
            else:
                state = "same" if untouched else "changed"
        out.append({"path": r["path"], "made": r["made"], "state": state, "how": how, "want": want, "sessions": r["sessions"], "found_at": None})
    return out


def find_moved(rows: list[dict], root: str) -> None:
    """For files that are gone: is the same text now under another name in the project? Bounded in files and seconds."""
    lost: dict[int, list[dict]] = {}
    for r in rows:
        if r["state"] == "gone" and r["want"] and len(r["want"].strip()) >= 10:
            lost.setdefault(len(r["want"].encode("utf-8", "replace")), []).append(r)
    if not lost or not os.path.isdir(root):
        return
    count, stop = 0, time.monotonic() + WALK_SECONDS
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for name in sorted(files):
            count += 1
            if count > WALK_FILES or time.monotonic() > stop:
                return
            p = os.path.join(folder, name)
            try:
                hits = lost.get(os.path.getsize(p), [])
            except OSError:
                continue
            for r in hits:
                if r["found_at"] is None and _text(p) == _even(r["want"]):
                    r["found_at"] = p


def git(repo: str, *args: str) -> str | None:
    """A reading git command, or None when it fails. It may not fetch, start a file watcher or check signatures."""
    cmd = ["git", "-C", repo, "--no-pager", "-c", "core.fsmonitor=false", "-c", "log.showSignature=false", *args]
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")} | {"GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none"}
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=15, stdin=subprocess.DEVNULL, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


class Repo:
    """The commits of the period in one repository, as they are now."""

    def __init__(self, root: str, lo: float, hi: float):
        self.root = root
        self.me = (git(root, "config", "user.email") or "").strip()
        url = (git(root, "remote", "get-url", "origin") or "").strip()
        m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", url)
        self.web = f"https://github.com/{m[1]}" if m else ""
        self.remote = bool(url)
        window = (f"--since=@{int(lo)}", f"--until=@{int(hi)}", "--format=%H%x1f%ct%x1f%ae%x1f%s")
        self.commits = {}
        for line in (git(root, "log", "--branches", "--tags", "--remotes", "HEAD", *window) or git(root, "log", "--branches", "--tags", "--remotes", *window) or "").split("\n"):
            f = line.split("\x1f")
            if len(f) == 4 and lo <= int(f[1]) < hi:
                self.commits[f[0]] = {"at": float(f[1]), "mine": bool(self.me) and f[2].lower() == self.me.lower(), "subject": f[3]}
        self.pushed = set((git(root, "log", "--remotes", *window[:2], "--format=%H") or "").split())

    def find(self, short: str) -> tuple[str, str] | None:
        """(full hash, state) where state is branch or loose, or None when it is not here."""
        for h in self.commits:
            if h.startswith(short):
                return h, "branch"
        full = (git(self.root, "rev-parse", "--verify", "-q", short + "^{commit}") or "").strip()
        if not full:
            return None
        return full, "branch" if (git(self.root, "branch", "-a", "--contains", full) or "").strip() else "loose"

    def is_pushed(self, full: str) -> bool | None:
        if not self.remote:
            return None
        return full in self.pushed or bool((git(self.root, "branch", "-r", "--contains", full) or "").strip())

    def uncommitted(self) -> set[str]:
        parts = iter((git(self.root, "status", "--porcelain", "-z", "--untracked-files=all") or "").split("\0"))
        out = set()
        for p in parts:
            if len(p) > 3:
                out.add(os.path.normpath(os.path.join(self.root, p[3:])))
                if p[0] in "RC":
                    next(parts, None)
        return out


COMMITTED = re.compile(r"^\[([^\]\n]{1,200}?)(?: \(root-commit\))? ([0-9a-f]{7,40})\] ([^\n]{0,500})", re.M)
GIT_COMMIT = re.compile(r"\bgit\b[^\n;|&]{0,200}\bcommit\b")
MOVES = re.compile(r"(?:\bcd|\bgit -C) (\"[^\"\n]{1,500}\"|'[^'\n]{1,500}'|[^\s;&|\"']{1,500})")
CREATED = {"pr": re.compile(r"https://[\w.-]{1,100}/[\w.-]{1,100}/[\w.-]{1,100}/pull/\d{1,9}"), "release": re.compile(r"https://[\w.-]{1,100}/[\w.-]{1,100}/[\w.-]{1,100}/releases/tag/[^\s\"'<>)]{1,200}")}


def folders_of(command: str, cwd: str) -> list[str]:
    """Folders a command goes to with cd or git -C, and the one it starts in."""
    out = [cwd]
    for m in MOVES.finditer(command):
        out.append(os.path.normpath(os.path.join(out[-1], os.path.expanduser(m[1].strip("\"'")))))
    return list(dict.fromkeys(out))


def commits_in(command: str, output: str) -> list[tuple[str, str]]:
    return [(m[2], m[3]) for m in COMMITTED.finditer(output)] if GIT_COMMIT.search(command) else []


def links_in(command: str, output: str) -> list[tuple[str, str]]:
    out = []
    for kind, start in (("pr", "gh pr create"), ("release", "gh release create")):
        if start in command:
            out += [(kind, u) for u in dict.fromkeys(CREATED[kind].findall(output))]
    return out


def repos_of(paths: Iterable[str]) -> list[str]:
    out = []
    for p in paths:
        root = project_root(p)
        if root and root not in out and os.path.exists(os.path.join(root, ".git")):
            out.append(root)
    return out
