import re
import time

import pytest

from ilji import check, mask, transcripts

DAY = "2026-03-02"
FAKE = "gh" + "p_" + "a1B2c3D4e5F6g7H8i9J0k1L2"


def test_only_the_person_is_quoted(world, report):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "<system-reminder>be nice</system-reminder>Sort the table by name")
    s.ask(f"{DAY}T09:01:00", "A note of the program", isMeta=True)
    s.ask(f"{DAY}T09:02:00", "<task-notification>job done</task-notification>", origin={"kind": "task-notification"})
    s.ask(f"{DAY}T09:03:00", "A summary of what came before", isCompactSummary=True)
    s.ask(f"{DAY}T09:04:00", "<command-name>/review</command-name><command-message>x</command-message><command-args>the last change</command-args>")
    s.ask(f"{DAY}T09:05:00", "<command-name>/clear</command-name><command-args></command-args>")
    s.put({"type": "attachment", "uuid": "q1", "timestamp": f"{DAY}T09:06:00Z", "attachment": {"type": "queued_command", "prompt": "Typed while it worked", "commandMode": "prompt"}})
    s.put({"type": "attachment", "uuid": "q2", "timestamp": f"{DAY}T09:06:00Z", "attachment": {"type": "queued_command", "prompt": "From a job", "commandMode": "task-notification"}})
    s.say(f"{DAY}T09:07:00")
    assert [a["text"] for a in report(DAY)["projects"][0]["asks"]] == ["Sort the table by name", "/review the last change", "Typed while it worked"]


@pytest.mark.parametrize("mark", [{"entrypoint": "sdk-cli"}, {"entrypoint": "claude-desktop", "entrypointInherited": True}])
def test_runs_of_programs(world, report, mark):
    s = world.session(**mark)
    s.ask(f"{DAY}T09:00:00", "A prompt from a script")
    s.write(f"{DAY}T09:03:00", world.project / "out.txt", "written in a trial run\n")
    d = report(DAY)
    assert d["projects"] == [] and d["files"]["same"] == 0 and d["quiet"] == 1 and d["seconds"] == {"person": 0, "agent": 180, "either": 180}
    assert report(DAY, "--programs")["projects"][0]["asks"][0]["text"] == "A prompt from a script"


@pytest.mark.parametrize(
    ("end", "kind"),
    [("ask", "unanswered"), ("stop", "interrupted"), ("tool", "tool"), ("result", "unanswered"), ("error", "error"), ("say", None)],
)
def test_unfinished(world, report, end, kind):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "Draw the chart of the month")
    s.write(f"{DAY}T09:01:00", world.project / "chart.svg", "<svg></svg>\n")
    if end == "ask":
        s.ask(f"{DAY}T09:02:00", "And the legend as well")
    elif end == "stop":
        s.ask(f"{DAY}T09:02:00", [{"type": "text", "text": "[Request interrupted by user]"}])
    elif end == "tool":
        s.add("assistant", f"{DAY}T09:02:00", [{"type": "tool_use", "id": "open", "name": "Bash", "input": {"command": "sleep 9"}}])
    elif end == "result":  # the tool finished, then nothing more was said
        s.tool(f"{DAY}T09:02:00", "Bash", {"command": "ls"})
    elif end == "error":
        s.add("assistant", f"{DAY}T09:02:00", [{"type": "text", "text": "API Error"}], isApiErrorMessage=True)
    else:
        s.say(f"{DAY}T09:02:00")
    p = report(DAY)["projects"][0]
    assert [u["kind"] for u in p["unfinished"]] == ([kind] if kind else [])
    assert len(p["again"]) == (0 if kind else 1)  # a request is offered again only when its work was finished


def test_open_tasks(world, text):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "Do the three tasks")
    s.tool(f"{DAY}T09:01:00", "TaskCreate", {"subject": "Write the parser"}, "Task #1 created successfully")
    s.tool(f"{DAY}T09:01:30", "TaskCreate", {"subject": "Test the parser"}, "Task #2 created successfully")
    s.tool(f"{DAY}T09:02:00", "TaskUpdate", {"taskId": "1", "status": "completed"})
    s.say(f"{DAY}T09:03:00")
    out = text(DAY)
    assert "- on the task list, not done: Test the parser\n" in out and "Write the parser" not in out


def test_request_for_next_time(world, text):
    s = world.session()
    s.ask("2026-03-01T09:00:00", "Make the monthly report from sales.csv.\nUse two decimals.")
    s.say("2026-03-01T09:02:00")
    s.ask(f"{DAY}T09:00:00", "ok")
    s.write(f"{DAY}T09:01:00", world.project / "report.md", "# Report of the month\n")
    s.ask(f"{DAY}T09:02:00", "Put the total in the first line")
    s.say(f"{DAY}T09:03:00")
    want = "To ask again:\n\n```text\nMake the monthly report from sales.csv.\nUse two decimals.\n\nAlso, from what I said later:\n- Put the total in the first line\n```\n"
    assert want in text(DAY)


def test_secrets_never_come_out(world, text):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", f"Use {FAKE} and password: hunter2go, 비밀번호는 abcd1234 " + "x " * 60 + "sk-" + "Zz9" * 12)
    s.write(f"{DAY}T09:01:00", world.project / "a.txt", "text without secrets here\n")
    s.say(f"{DAY}T09:02:00")
    for args in ([], ["--json"]):
        out = text(DAY, *args)
        assert not any(x in out for x in (FAKE, FAKE[:12], "hunter2", "abcd1234", "Zz9"))
    assert "[hidden]" in out


def test_mask_leaves_plain_words():
    assert mask.mask("the token is missing, the password is wrong") == "the token is missing, the password is wrong"
    assert mask.mask("token is abc123xyz") == "token is [hidden]"
    key = "-----BEGIN RSA " + "PRIVATE KEY-----\nabc\n-----END RSA " + "PRIVATE KEY-----"
    assert mask.mask(f"a {key} b") == "a [hidden] b"
    assert mask.mask("postgres://bob:" + "pw@db/x") == "postgres://[hidden]@db/x"


def test_mask_hides_the_whole_secret():
    long = "aB3" * 100
    assert mask.mask(f"token={long}") == "token=[hidden]"
    assert mask.mask("password: 'correct horse battery', next") == "password: '[hidden]', next"
    assert mask.mask("DB_PASSWORD=ab'cd;ef pw: hunter22") == "DB_PASSWORD=[hidden] pw: [hidden]"
    assert mask.mask('{"password":"abcd","x":1}') == '{"password":"[hidden]","x":1}'
    assert mask.mask("키" + FAKE) == "키[hidden]"  # no space before the key
    assert mask.mask("비밀번호가 abcd1234") == "비밀번호가 [hidden]"
    assert mask.mask("redis://:" + "s3cret@h/0") == "redis://[hidden]@h/0"
    pair = "-----BEGIN CERTIFICATE-----\nx\n-----END CERTIFICATE-----\n-----BEGIN " + "PRIVATE KEY-----\nabc\n-----END " + "PRIVATE KEY-----"
    assert mask.mask(pair).endswith("-----END CERTIFICATE-----\n[hidden]")
    for plain in ("basic understanding of basic authentication", "토큰은 200만개쯤 썼다", "the token is 200k"):
        assert mask.mask(plain) == plain


def test_leave_out_projects(world, report, text):
    secret = world.folder("client-x")
    for name, cwd in (("a", world.project), ("b", secret)):
        s = world.session(name, cwd)
        s.ask(f"{DAY}T09:00:00", f"Work in {name} for a while")
        s.write(f"{DAY}T09:05:00", secret / f"{name}.txt", "some words in a file\n")
    for rule in ("client-*", secret.as_posix()):
        d = report(DAY, "--exclude", rule)
        assert [p["root"] for p in d["projects"]] == [str(world.project)] and d["left_out"] == 1
        assert d["projects"][0]["files"] == []
        assert "client-x" not in text(DAY, "--exclude", rule)


def test_korean_page_has_plain_punctuation(world, text):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "\u201c표\u201d를 정리해줘 \u2014 이름\u00b7날짜 순서로\u2026 \U0001f600 <b>")
    s.write(f"{DAY}T09:01:00", world.project / "표.md", "이름, 날짜 순서로 정리한 표\n")
    s.say(f"{DAY}T09:03:00")
    out = text(DAY, "--lang", "ko")
    assert '- 09:00 ""표"를 정리해줘 - 이름, 날짜 순서로... \\<b>"' in out
    assert "시간(추정): 모두 3분. 사람 0분, 에이전트 3분." in out
    assert "- 만듦 `표.md`: 있음, 내용 같음\n" in out
    assert not re.search("[^\\x00-\\x7f\uac00-\ud7a3]", out)


def test_special_characters_become_keyboard_ones():
    given = "\u2460 \u300c\ud45c\u300d\u318d\uadf8\ub9bc\u3000\u2015 \u25cf \uff08a\uff09 1\ufe0f\u20e3 \u200b\u202ex\r\ny \u00b15"
    assert mask.plain(given) == "(1) '\ud45c', \uadf8\ub9bc -  (a) 1 x\ny \u00b15"


def test_text_of_hooks_is_not_quoted(world, report):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "<user-prompt-submit-hook>remember the rules</user-prompt-submit-hook>Tidy the shelf")
    s.ask(f"{DAY}T09:01:00", "Stop hook feedback: run the tests", isMeta=True)
    s.say(f"{DAY}T09:02:00")
    d = report(DAY)
    assert [a["text"] for a in d["projects"][0]["asks"]] == ["Tidy the shelf"] and d["seconds"] == {"person": 0, "agent": 120, "either": 120}


def test_broken_records_do_not_stop_it(world, report):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "A good line among bad ones")
    with s.file.open("ab") as f:
        f.write(b'{"type":"user"\n\xff\xfe"user"\n[1,"user"]\n{"type":"user","timestamp":5}\n{"type":"user","timestamp":"2026-03-02T09:00:10Z","message":null}\n')
        f.write(b'{"type":"assistant","timestamp":"2026-03-02T09:01:00Z","message":{"content":[null,{"type":"tool_use"}]}}\n{"type":"assistant","timest')
    d = report(DAY)
    assert d["seconds"]["either"] == 60 and len(d["projects"][0]["asks"]) == 1


def test_hostile_text_is_fast():
    n = 300_000
    texts = ["\n" * n, " " * n, "a" * n, "1:2 " * (n // 4), "[main " * (n // 6), "<system-reminder>" * (n // 17), "cd " * (n // 3), "git " * (n // 4), "-----BEGIN PRIVATE KEY" * (n // 22)]
    texts += ["token=" * (n // 6), "token=\"" * (n // 7), "password " * (n // 9), "basic " * (n // 6), "\x1b[" * (n // 2)]
    texts += ["eyJ" * (n // 3), "://a:" * (n // 5), "--token " * (n // 8), "-" * n, "--password \"" * (n // 12)]
    start = time.perf_counter()
    for t in texts:
        mask.mask(t)
        mask.plain(t)
        transcripts.typed({"type": "user", "message": {"content": t}})
        check.commits_in("git commit", t)
        check.commits_in(t, t)
        check.folders_of(t, "x") if len(t) < 1000 else list(check.MOVES.finditer(t))
        check.links_in("gh pr create gh release create", t)
    assert time.perf_counter() - start < 10


def test_work_that_went_on_after_a_lost_tool_call_is_finished(world, report):
    """A crash can leave a tool call without a result. The session was resumed and answered, so nothing is open."""
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "Draw the chart of the month")
    s.add("assistant", f"{DAY}T09:01:00", [{"type": "tool_use", "id": "lost", "name": "Bash", "input": {"command": "sleep 9"}}])
    s.ask(f"{DAY}T09:05:00", "Please go on with the chart")
    s.write(f"{DAY}T09:06:00", world.project / "chart.svg", "<svg></svg>\n")
    s.say(f"{DAY}T09:07:00")
    p = report(DAY)["projects"][0]
    assert p["unfinished"] == [] and len(p["again"]) == 1


def test_a_note_of_the_program_is_not_an_answer(world, report):
    """Claude Code adds such a record right after a message with a picture."""
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "Draw the chart like this picture")
    s.write(f"{DAY}T09:01:00", world.project / "chart.svg", "<svg></svg>\n")
    s.say(f"{DAY}T09:02:00")
    s.ask(f"{DAY}T09:03:00", "And the legend like this one")
    s.ask(f"{DAY}T09:03:00", "[Image: source: legend.png]", isMeta=True)
    p = report(DAY)["projects"][0]
    assert [(u["kind"], u["text"]) for u in p["unfinished"]] == [("unanswered", "And the legend like this one")] and p["again"] == []


def test_shell_commands_typed_by_the_person_are_not_requests(world, report):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "<bash-input>git status</bash-input>")
    s.ask(f"{DAY}T09:00:01", "<bash-stdout>clean</bash-stdout><bash-stderr></bash-stderr>")
    s.ask(f"{DAY}T09:01:00", "Sort the table by name")
    s.say(f"{DAY}T09:02:00")
    p = report(DAY)["projects"][0]
    assert [a["text"] for a in p["asks"]] == ["Sort the table by name"] and p["unfinished"] == []


def test_mask_hides_values_of_command_options():
    assert mask.mask("mysql --password hunter2xyz --host db") == "mysql --password [hidden] --host db"
    assert mask.mask("run --api-key 'two words' --db-token abcdefgh") == "run --api-key '[hidden]' --db-token [hidden]"
    for plain in ("use --password --verbose", "a password manager", "--password-file notes.txt"):
        assert mask.mask(plain) == plain
