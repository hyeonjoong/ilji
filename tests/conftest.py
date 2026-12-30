import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from ilji.cli import main


def at(stamp: str) -> float:
    return datetime.fromisoformat(stamp + "+00:00").timestamp()


class World:
    """An invented home of Claude Code with an invented project."""

    def __init__(self, base: Path):
        self.base, self.claude, self.n = base, base / "claude", 0
        self.project = self.folder("shop")

    def folder(self, name: str) -> Path:
        p = self.base / "work" / name
        p.mkdir(parents=True)
        return p

    def session(self, name: str = "s1", cwd: Path | None = None, sub: str = "", **more) -> "Log":
        return Log(self, name, cwd or self.project, sub, more)

    def run(self, *args: str) -> int:
        return main([*args, "--claude-dir", str(self.claude), *([] if "--tz" in args else ["--tz", "UTC"])])


class Log:
    def __init__(self, world: World, name: str, cwd: Path, sub: str, more: dict):
        d = world.claude / "projects" / "p"
        self.file = d / name / "subagents" / f"{sub}.jsonl" if sub else d / f"{name}.jsonl"
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.world, self.name, self.cwd, self.more, self.sub = world, name, cwd, more, sub
        self.rows: list[dict] = []

    def add(self, kind: str, stamp: str, content, **more) -> dict:
        self.world.n += 1
        d = {"type": kind, "uuid": f"u{self.world.n}", "timestamp": stamp + ".000Z", "cwd": str(self.cwd), "sessionId": self.name, "message": {"role": kind, "content": content}, **self.more, **more}
        if self.sub:
            d["isSidechain"] = True
        self.put(d)
        return d

    def put(self, d: dict) -> None:
        self.rows.append(d)
        with self.file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(d) + "\n")

    def ask(self, stamp: str, text: str, **more) -> None:
        self.add("user", stamp, text, **more)

    def say(self, stamp: str, text: str = "Done.") -> None:
        self.add("assistant", stamp, [{"type": "text", "text": text}])

    def tool(self, stamp: str, name: str, given: dict, said: str = "ok", error: bool = False, **more) -> None:
        key = f"t{self.world.n}"
        self.add("assistant", stamp, [{"type": "tool_use", "id": key, "name": name, "input": given}])
        self.add("user", stamp, [{"type": "tool_result", "tool_use_id": key, "content": said, "is_error": error}], **more)

    def write(self, stamp: str, file: Path, text: str) -> None:
        """What the agent does with the Write tool: the file on disk and the record of it."""
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode())
        os.utime(file, (at(stamp), at(stamp)))
        self.tool(stamp, "Write", {"file_path": str(file), "content": text}, f"File created successfully at: {file}")


@pytest.fixture
def world(tmp_path):
    return World(tmp_path.resolve())


@pytest.fixture
def report(world, capsys):
    def get(*args: str) -> dict:
        assert world.run(*args, "--json") == 0
        return json.loads(capsys.readouterr().out)

    return get


@pytest.fixture
def text(world, capsys):
    def get(*args: str) -> str:
        assert world.run(*args) == 0
        return capsys.readouterr().out

    return get


@pytest.fixture
def git(world):
    def run(*args: str, when: str = "2026-03-02T10:00:00", cwd: Path | None = None) -> str:
        env = {**os.environ, "GIT_COMMITTER_DATE": when + "Z", "GIT_AUTHOR_DATE": when + "Z", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        r = subprocess.run(["git", *args], cwd=cwd or world.project, env=env, capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr
        return r.stdout

    run("init", "-b", "main")
    run("config", "user.email", "me@example.invalid")
    run("config", "user.name", "Me")
    return run
