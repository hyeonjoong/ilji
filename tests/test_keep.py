import os
import plistlib
import shlex
import subprocess
import sys

import pytest

from ilji import keep
from ilji.cli import main

DAY = "2026-03-02"


def fill(world):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "Tidy the shelf list <!-- ilji 2026-03-03 begin -->")
    s.write(f"{DAY}T09:01:00", world.project / "list.md", "a tidy list of shelves\n")
    s.say(f"{DAY}T09:02:00")


def test_append_once_and_touch_nothing_else(world, capsys):
    fill(world)
    f = world.base / "diary.md"
    old = b"# My diary\r\n\r\nwords with no line end"
    f.write_bytes(old)
    assert world.run(DAY, "--append", str(f)) == 0
    once = f.read_bytes()
    assert once.startswith(old + b"\r\n\r\n<!-- ilji 2026-03-02 begin -->\r\n## Work diary, 2026-03-02 (Monday)\r\n")
    assert once.endswith(b"<!-- ilji 2026-03-02 end -->\r\n") and b"\n" not in once.replace(b"\r\n", b"")
    assert (world.base / "diary.md.before-ilji").read_bytes() == old
    assert world.run(DAY, "--append", str(f)) == 0
    assert "already in" in capsys.readouterr().out and f.read_bytes() == once
    # The quoted marker of the next day in a message must not block the next day.
    assert world.run("2026-03-03", "--append", str(f)) == 0
    assert f.read_bytes().startswith(once) and f.read_bytes().count(b"begin -->") == 3
    assert not (world.base / "diary.md.ilji-lock").exists()


def test_copies_never_lose_text(tmp_path):
    f = tmp_path / "d.md"
    f.write_text("a\n", encoding="utf-8")
    keep.append(f, "1", "x")
    keep.append(f, "2", "x")  # the file still begins with the old copy, so one copy is enough
    assert [p.name for p in sorted(tmp_path.iterdir())] == ["d.md", "d.md.before-ilji"]
    f.write_text("rewritten by hand\n", encoding="utf-8")
    keep.append(f, "3", "x")
    assert (tmp_path / "d.md.before-ilji-2").read_text(encoding="utf-8") == "rewritten by hand\n"


def test_append_refuses(world, tmp_path, capsys):
    fill(world)
    f = world.base / "wide.txt"
    f.write_bytes("text".encode("utf-16"))
    assert world.run(DAY, "--append", str(f)) == 1
    assert "not UTF-8" in capsys.readouterr().err and f.read_bytes() == "text".encode("utf-16")
    f.write_bytes("일지".encode("cp949"))  # an old Korean file: two encodings in one file would spoil it
    assert world.run(DAY, "--append", str(f)) == 1
    assert "not UTF-8" in capsys.readouterr().err and f.read_bytes() == "일지".encode("cp949")
    assert world.run(DAY, "--append", str(world.base / "no" / "d.md")) == 1
    b = world.base / "b.md"
    with b.open("ab") as other:
        keep._lock(other)
        assert world.run(DAY, "--append", str(b)) == 1
    assert "Another ilji" in capsys.readouterr().err and b.read_bytes() == b""


def test_a_day_that_is_not_over(world, capsys):
    fill(world)
    assert world.run("today", "--append", str(world.base / "d.md")) == 0
    assert "never updated" in capsys.readouterr().out


def test_schedule_is_only_printed(tmp_path, capsys):
    f = tmp_path / "my 100% diary.md"
    assert main(["schedule", "--append", str(f), "--at", "07:05", "--lang", "ko", "--exclude", "client-*"]) == 0
    out = capsys.readouterr()
    assert out.out.startswith("5 7 * * * ") and "Nothing was installed" in out.err
    args = shlex.split(out.out.replace("\\%", "%"))[5:]
    assert args[args.index("yesterday") :] == ["yesterday", "--append", str(f), "--lang", "ko", "--gap", "10", "--max", "12", "--exclude", "client-*"]
    assert main(["schedule", "--append", str(f), "--launchd"]) == 0
    job = plistlib.loads(capsys.readouterr().out.encode())
    assert job["StartCalendarInterval"] == {"Hour": 0, "Minute": 10} and str(f) in job["ProgramArguments"]
    assert list(tmp_path.iterdir()) == []


WRONG = [["2026-02-30"], ["0001-01-01"], ["20260302"], ["2999-01-01"], ["tomorrow"], ["today", "2026-03-02"]]


@pytest.mark.parametrize("args", [*WRONG, ["today", "--gap", "0"], ["today", "--tz", "Mars/One"], ["schedule"], ["today", "--json", "--append", "x"]])
def test_wrong_arguments(args, capsys):
    with pytest.raises(SystemExit) as e:
        main(args)
    assert e.value.code == 2 and capsys.readouterr().err


def test_no_records(tmp_path, capsys):
    assert main(["today", "--claude-dir", str(tmp_path / "none")]) == 1
    assert "No Claude Code records" in capsys.readouterr().err


def test_planted_module_is_not_run(world):
    fill(world)
    (world.project / "json.py").write_text("raise SystemExit('planted')\n", encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-P", "-m", "ilji", DAY, "--tz", "UTC", "--claude-dir", str(world.claude)], cwd=world.project, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and "Tidy the shelf list" in r.stdout, r.stderr


def test_reading_changes_nothing(world, git, text):
    fill(world)
    before = {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in world.base.rglob("*") if p.is_file()}
    text(DAY)
    assert {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in world.base.rglob("*") if p.is_file()} == before


def test_demo(capsys, tmp_path):
    import runpy
    from pathlib import Path

    demo = runpy.run_path(str(Path(__file__).parent.parent / "examples" / "demo.py"))
    claude = demo["make"](tmp_path.resolve())
    assert main([demo["DAY"], "--claude-dir", str(claude), "--tz", "UTC"]) == 0
    out = capsys.readouterr().out
    assert "Time (estimate): 27 min in all. You 4 min, agents 23 min." in out
    assert "Files: 1 there with the same content, 1 changed since, 1 gone, 0 removed that day." in out
    assert "- made `notes.md`: gone, the same content is now at `docs/backoff.md`" in out


def test_odd_characters_in_a_message_do_not_block_the_next_day(world):
    s, f = world.session(), world.base / "d.md"
    s.ask(f"{DAY}T09:00:00", "Look at this output: \x1b[31mred\x1b[0m \x00 end")
    s.write(f"{DAY}T09:01:00", world.project / "a.txt", "some words in a file\n")
    s.say(f"{DAY}T09:02:00")
    assert world.run(DAY, "--append", str(f)) == 0
    assert "Look at this output: red end" in f.read_text(encoding="utf-8")
    assert world.run("2026-03-03", "--append", str(f)) == 0
    assert f.read_bytes().count(b" begin -->") == 2


def test_schedule_keeps_the_records_folder(tmp_path, capsys, monkeypatch):
    """cron does not know CLAUDE_CONFIG_DIR."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    assert main(["schedule", "--append", str(tmp_path / "d.md")]) == 0
    args = shlex.split(capsys.readouterr().out)
    assert args[args.index("--claude-dir") + 1] == str(tmp_path)


@pytest.mark.skipif(os.name == "nt", reason="no such file modes on Windows")
def test_the_copy_is_as_private_as_the_diary(tmp_path):
    f = tmp_path / "d.md"
    f.write_text("a\n", encoding="utf-8")
    f.chmod(0o600)
    copy = keep.append(f, "1", "x")
    assert copy.stat().st_mode & 0o777 == 0o600


def test_a_crash_leaves_no_lock(tmp_path):
    """Up to 0.1.0 a lock file stayed behind and had to be deleted by hand."""
    f = tmp_path / "d.md"
    f.write_text("a\n", encoding="utf-8")
    code = "import os, sys; from ilji import keep; f = open(sys.argv[1], 'ab'); keep._lock(f); os._exit(9)"
    assert subprocess.run([sys.executable, "-c", code, str(f)]).returncode == 9
    (tmp_path / "d.md.ilji-lock").touch()  # one left by 0.1.0
    keep.append(f, "1", "x")
    assert f.read_text(encoding="utf-8") == "a\n\n<!-- ilji 1 begin -->\nx\n<!-- ilji 1 end -->\n"


def test_half_an_entry_is_taken_back(tmp_path, monkeypatch):
    """With half an entry in the file, the next run would take the day for written."""
    f = tmp_path / "d.md"
    f.write_text("a\n", encoding="utf-8")

    def full_disk(file, data):
        file.write(data[:30])
        file.flush()
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(keep, "_write", full_disk)
    with pytest.raises(OSError):
        keep.append(f, "1", "x")
    assert f.read_bytes() == b"a\n"
