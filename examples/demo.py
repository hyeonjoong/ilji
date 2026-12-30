"""Build an invented day of records in a new folder and print its diary. Usage: python examples/demo.py [en|ko]"""

import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from ilji.cli import main

DAY = "2026-03-02"


def make(base: Path) -> Path:
    shop = base / "shop-api"
    shop.mkdir()

    def git(*args: str) -> str:
        env = {**os.environ, "GIT_COMMITTER_DATE": f"{DAY}T09:20:00Z", "GIT_AUTHOR_DATE": f"{DAY}T09:20:00Z"}
        return subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=shop, env=env, capture_output=True, text=True, encoding="utf-8", check=True).stdout

    git("init", "-b", "main")
    git("config", "user.email", "demo@example.invalid")
    git("config", "user.name", "Demo")
    rows = []

    def add(kind: str, clock: str, content, **more) -> None:
        rows.append({"type": kind, "uuid": f"u{len(rows)}", "timestamp": f"{DAY}T{clock}:00.000Z", "cwd": str(shop), "sessionId": "s1", "message": {"role": kind, "content": content}, **more})

    def tool(start: str, end: str, name: str, given: dict, said: str) -> None:
        key = f"t{len(rows)}"
        add("assistant", start, [{"type": "tool_use", "id": key, "name": name, "input": given}])
        add("user", end, [{"type": "tool_result", "tool_use_id": key, "content": said}])

    def write(clock: str, name: str, text: str) -> None:
        file = shop / name
        file.write_bytes(text.encode())
        at = datetime.fromisoformat(f"{DAY}T{clock}:00+00:00").astimezone(UTC).timestamp()
        os.utime(file, (at, at))
        tool(clock, clock, "Write", {"file_path": str(file), "content": text}, f"File created successfully at: {file}")

    add("user", "09:00", "Add a retry with backoff to the payment webhook. Three tries at most.")
    write("09:05", "retry.py", "TRIES = 3\n\n\ndef wait(n):\n    return 2 ** n\n")
    write("09:08", "test_retry.py", "from retry import wait\n\n\ndef test_wait():\n    assert wait(2) == 4\n")
    write("09:12", "notes.md", "Backoff doubles from one second. Nothing is retried after the third try.\n")
    git("add", "retry.py", "test_retry.py")
    said = git("commit", "-m", "Add retry with backoff")
    tool("09:19", "09:20", "Bash", {"command": 'git commit -m "Add retry with backoff"'}, said)
    add("assistant", "09:21", [{"type": "text", "text": "All done. Every file is in place."}])
    add("user", "09:25", "Write the waiting times to the log, but never the card number.")
    add("assistant", "09:27", [{"type": "text", "text": "Done."}])
    # What happened after the agent said so:
    (shop / "retry.py").write_text("TRIES = 5\n", encoding="utf-8")
    (shop / "docs").mkdir()
    (shop / "notes.md").rename(shop / "docs" / "backoff.md")
    folder = base / "claude" / "projects" / "shop"
    folder.mkdir(parents=True)
    (folder / "s1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return base / "claude"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        claude = make(Path(d).resolve())
        main([DAY, "--claude-dir", str(claude), "--tz", "UTC", "--lang", (sys.argv[1:] or ["en"])[0]])
