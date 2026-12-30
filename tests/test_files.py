import os

DAY = "2026-03-02"


def states(d):
    return {os.path.basename(f["path"]): (f["state"], f["how"]) for p in d["projects"] for f in p["files"]}


def test_same_changed_gone_and_renamed(world, report, text):
    s, p = world.session(), world.project
    s.ask(f"{DAY}T09:00:00", "Make four files for me")
    for i, name in enumerate(("same.py", "changed.py", "gone.py", "old.py")):
        s.write(f"{DAY}T09:0{i + 1}:00", p / name, f"value = {i}  # a line long enough to be known again\n")
    s.say(f"{DAY}T09:06:00", "All four files are there and correct.")
    (p / "changed.py").write_text("value = 100\n", encoding="utf-8")
    (p / "gone.py").unlink()
    (p / "src").mkdir()
    (p / "old.py").rename(p / "src" / "new.py")
    d = report(DAY)
    assert states(d) == {"same.py": ("same", "content"), "changed.py": ("changed", "content"), "gone.py": ("gone", "time"), "old.py": ("gone", "time")}
    assert d["files"] == {"same": 1, "changed": 1, "gone": 2, "removed": 0, "unknown": 0, "weak": 0}
    out = text(DAY)
    assert "Files: 1 there with the same content, 1 changed since, 2 gone, 0 removed that day.\nChecked" in out
    assert "- made `same.py`: there, same content\n" in out
    assert "- made `changed.py`: there, changed since\n" in out
    assert "- made `gone.py`: gone\n" in out
    assert "- made `old.py`: gone, the same content is now at `src/new.py`\n" in out


def test_a_short_file_is_known_again(world, report):
    s = world.session()
    s.write(f"{DAY}T09:01:00", world.project / "sizes.txt", "small\nmedium\nlarge")
    (world.project / "sizes.txt").rename(world.project / "measures.txt")
    assert report(DAY)["projects"][0]["files"][0]["found_at"] == str(world.project / "measures.txt")


def test_edits_are_replayed(world, report):
    s, p = world.session(), world.project
    f = p / "a.txt"
    s.write(f"{DAY}T09:01:00", f, "one\ntwo\n")
    s.tool(f"{DAY}T09:02:00", "Edit", {"file_path": str(f), "old_string": "two", "new_string": "three"})
    f.write_bytes(b"one\r\nthree\r\n")  # other line ends are not another content
    assert states(report(DAY)) == {"a.txt": ("same", "content")}
    f.write_bytes(b"one\nthree\nfour\n")
    assert states(report(DAY)) == {"a.txt": ("changed", "content")}


def test_edit_of_a_file_not_seen_whole(world, report, text):
    s, f = world.session(), world.project / "long.txt"
    f.write_text("start\nnew words\nend\n", encoding="utf-8")
    s.tool(f"{DAY}T09:02:00", "Edit", {"file_path": str(f), "old_string": "old words", "new_string": "new words"})
    assert states(report(DAY)) == {"long.txt": ("same", "edit")}
    assert "- changed `long.txt`: there, the last edit is still in it, the rest not compared" in text(DAY)
    f.write_text("start\nend\n", encoding="utf-8")
    assert states(report(DAY)) == {"long.txt": ("changed", "edit")}


def test_refused_and_failed_writes_are_not_listed(world, report):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "Write the file please")
    s.tool(f"{DAY}T09:01:00", "Write", {"file_path": str(world.project / "no.txt"), "content": "x"}, "The user refused", error=True)
    assert report(DAY)["projects"][0]["files"] == []


def test_files_changed_by_commands(world, report, text):
    s, p = world.session(), world.project
    for name in ("made.csv", "late.csv"):
        (p / name).write_text("1,2\n", encoding="utf-8")
    from conftest import at

    os.utime(p / "made.csv", (at(f"{DAY}T09:00:30"),) * 2)
    diff = {"changedFiles": ["made.csv", "late.csv", "tmp.csv"], "createdFiles": ["made.csv", "late.csv", "tmp.csv"], "deletedFiles": []}
    s.tool(f"{DAY}T09:01:00", "Bash", {"command": "python make.py"}, toolUseResult={"stdout": "", "bashEditDiff": diff})
    s.tool(f"{DAY}T09:02:00", "Bash", {"command": "rm tmp.csv"}, toolUseResult={"stdout": "", "bashEditDiff": {"deletedFiles": ["tmp.csv"]}})
    d = report(DAY)
    assert states(d) == {"made.csv": ("same", "time"), "late.csv": ("changed", "time")}
    assert d["projects"][0]["brief"] == 1
    # Judged by the file time alone, so the diary must not count them as same or changed content.
    assert d["files"] == {"same": 0, "changed": 0, "gone": 0, "removed": 0, "unknown": 0, "weak": 2}
    out = text(DAY)
    assert "0 there with the same content, 0 changed since" in out
    assert "Not compared as a whole: 2 there, judged by the last edit or the file time only.\n" in out
    assert "- made `made.csv`: there, not written to since by its file time, content not compared\n" in out
    assert "- made `late.csv`: there, written to since by its file time, content not compared\n" in out
    assert "전체 내용을 비교하지 못한 파일: 2개." in text(DAY, "--lang", "ko")


def test_subagent_files_belong_to_the_project_of_the_session(world, report):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "Have someone write the page")
    sub = world.session("s1", cwd=world.folder("elsewhere"), sub="agent-1")
    sub.write(f"{DAY}T09:03:00", world.project / "page.html", "<p>a page</p>\n")
    s.say(f"{DAY}T09:05:00")
    d = report(DAY)
    assert len(d["projects"]) == 1 and states(d) == {"page.html": ("same", "content")}
    assert d["projects"][0]["again"] == [{"first": "Have someone write the page", "later": [], "more": 0}]


def test_last_write_wins_and_old_days_stay_true(world, report):
    s, f = world.session(), world.project / "plan.md"
    s.write("2026-03-01T09:01:00", f, "first plan, written on Sunday\n")
    s.write("2026-03-02T09:01:00", f, "second plan, written on Monday\n")
    assert states(report("2026-03-01")) == {"plan.md": ("changed", "content")}
    assert states(report("2026-03-02")) == {"plan.md": ("same", "content")}


def test_other_text_written_at_that_moment_is_not_called_the_same(world, report, text):
    """A formatter that runs right after the write."""
    from conftest import at

    s, f = world.session(), world.project / "a.py"
    s.write(f"{DAY}T09:01:00", f, "x=1  # as the agent wrote it\n")
    f.write_text("x = 1  # as the agent wrote it\n", encoding="utf-8")
    os.utime(f, (at(f"{DAY}T09:01:01"),) * 2)
    d = report(DAY)
    assert states(d) == {"a.py": ("same", "differs")} and (d["files"]["same"], d["files"]["weak"]) == (0, 1)
    assert "- made `a.py`: there, not written to since by its file time, but the text is not the recorded one" in text(DAY)


def test_a_file_that_cannot_be_looked_at_is_not_called_gone(world, report, text, monkeypatch):
    s, f = world.session(), world.project / "a.txt"
    s.write(f"{DAY}T09:01:00", f, "some words in a file\n")
    real = os.path.getmtime

    def refuse(p):
        if str(p) == str(f):
            raise PermissionError(p)
        return real(p)

    monkeypatch.setattr(os.path, "getmtime", refuse)
    d = report(DAY)
    assert states(d)["a.txt"][0] == "unknown" and d["files"]["gone"] == 0
    assert "Could not be looked at: 1." in text(DAY)
