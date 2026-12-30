"""Add an entry to a diary file once, and print a schedule line. Existing text is never rewritten."""

from __future__ import annotations

import os
import plistlib
import shlex
import shutil
import sys
from pathlib import Path
from typing import BinaryIO

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class KeepError(Exception):
    pass


def _copy(file: Path, old: bytes) -> Path:
    """Keep the file as it was. An older copy is replaced only when the file still begins with it, so nothing in it is lost."""
    n = 1
    while True:
        copy = file.with_name(f"{file.name}.before-ilji" + ("" if n == 1 else f"-{n}"))
        if not copy.exists() or old.startswith(copy.read_bytes()):
            copy.touch()
            shutil.copymode(file, copy)  # a private diary keeps a private copy
            copy.write_bytes(old)
            return copy
        n += 1


def _lock(f: BinaryIO) -> bool:
    """Hold the diary until it is closed. The system lets go by itself after a crash. False when another process holds it."""
    if os.name == "nt":
        f.seek(2**30)  # a locked byte cannot be read by others, so take one far behind the text
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    except OSError:
        pass  # some network folders have no locks
    return True


def _write(f: BinaryIO, data: bytes) -> None:
    while data:  # an unbuffered write may take only a part
        data = data[f.write(data) :]


def append(file: Path, key: str, text: str) -> Path | None | bool:
    """False when the entry is already there, else the path of the copy, or None for a new file."""
    begin, end = f"<!-- ilji {key} begin -->", f"<!-- ilji {key} end -->"
    if not file.parent.is_dir():
        raise KeepError(f"The folder {file.parent} does not exist.")
    with file.open("ab", buffering=0) as f:
        if not _lock(f):
            raise KeepError(f"Another ilji is writing to {file}. Try again in a moment.")
        old = file.read_bytes()
        try:
            old.decode("utf-8")
        except UnicodeDecodeError:
            raise KeepError(f"{file} is not UTF-8 text.") from None
        if b"\0" in old:
            raise KeepError(f"{file} is not UTF-8 text.")
        if begin.encode() in old:
            return False
        copy = _copy(file, old) if old else None
        entry = f"{begin}\n{text.rstrip()}\n{end}\n"
        if old:
            entry = ("\n" if old.endswith(b"\n") else "\n\n") + entry
        if b"\r\n" in old:
            entry = entry.replace("\n", "\r\n")
        try:
            _write(f, entry.encode("utf-8", "replace"))
        except OSError:
            f.truncate(len(old))  # half an entry would be taken for a whole one next time
            raise
        return copy


def program() -> list[str]:
    found = shutil.which("ilji")
    # -P keeps Python from importing files of the folder it is started in.
    return [found] if found else [sys.executable, "-P", "-m", "ilji"]


def schedule(args: list[str], hour: int, minute: int, launchd: bool) -> str:
    cmd = program() + args
    if launchd:
        job = {"Label": "ilji.diary", "ProgramArguments": cmd, "StartCalendarInterval": {"Hour": hour, "Minute": minute}}
        return plistlib.dumps(job).decode("utf-8")
    return f"{minute} {hour} * * * " + shlex.join(cmd).replace("%", "\\%") + "\n"
