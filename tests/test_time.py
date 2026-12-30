"""Every number here was worked out by hand."""

DAY = "2026-03-02"


def seconds(d):
    s = d["seconds"]
    return s["person"] // 60, s["agent"] // 60, s["either"] // 60


def test_hand_sum_and_pause(world, report, text):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "Build the report page")
    s.say(f"{DAY}T09:06:00")  # agent 6
    s.ask(f"{DAY}T09:09:00", "Make the title shorter")  # person 3
    s.say(f"{DAY}T09:11:00")  # agent 2
    s.ask(f"{DAY}T09:41:00", "And the footer too")  # 30 min away: nothing
    s.say(f"{DAY}T09:45:00")  # agent 4
    assert seconds(report(DAY)) == (3, 12, 15)
    assert seconds(report(DAY, "--gap", "30")) == (33, 12, 45)  # exactly the limit still counts
    assert "15 min in all. You 3 min, agents 12 min. Pauses over 10 min" in text(DAY)


def test_parallel_sessions_count_once(world, report, text):
    other = world.folder("docs")
    a, b = world.session("a"), world.session("b", other)
    for s, start, end in ((a, "09:00", "09:08"), (b, "09:05", "09:14")):
        s.ask(f"{DAY}T{start}:00", "Work on this part please")
        s.say(f"{DAY}T{end}:00")
    d = report(DAY)
    assert seconds(d) == (0, 14, 14)  # 8 + 9 minus 3 shared
    assert sorted(p["seconds"]["either"] // 60 for p in d["projects"]) == [8, 9]


def test_person_in_one_session_while_an_agent_works_in_another(world, report, text):
    a, b = world.session("a"), world.session("b")
    a.ask(f"{DAY}T09:00:00", "Start the long job")
    a.say(f"{DAY}T09:10:00")
    b.say(f"{DAY}T09:02:00")
    b.ask(f"{DAY}T09:07:00", "Another question here")
    b.say(f"{DAY}T09:08:00")
    assert seconds(report(DAY)) == (5, 10, 10)
    assert "the two do not add up to the total" in text(DAY)


def test_midnight_is_cut(world, report):
    s = world.session()
    s.ask("2026-03-01T23:55:00", "Work through the night")
    s.say("2026-03-02T00:04:00")
    s.say("2026-03-02T00:10:00")
    first, second = report("2026-03-01"), report("2026-03-02")
    assert (seconds(first), seconds(second)) == ((0, 5, 5), (0, 10, 10))
    assert [u["kind"] for u in first["projects"][0]["unfinished"]] == ["went_on"]
    assert len(first["projects"][0]["asks"]) == 1
    assert second["projects"] == [] and second["quiet"] == 1


def test_time_zone_moves_the_day(world, report):
    s = world.session()
    s.ask("2026-03-01T15:30:00", "Half past midnight in Seoul")
    s.say("2026-03-01T15:32:00")
    assert seconds(report("2026-03-02", "--tz", "Asia/Seoul")) == (0, 2, 2)
    assert seconds(report("2026-03-01", "--tz", "Asia/Seoul")) == (0, 0, 0)


def test_clock_changes(world, report, text):
    """New York, 2026: 8 March has 23 hours (2:00 becomes 3:00), 1 November has 25."""
    s = world.session()
    s.ask("2026-03-08T06:58:00", "Before the clock jumps")  # 01:58 EST
    s.say("2026-03-08T07:03:00")  # 03:03 EDT, five minutes later
    s.ask("2026-03-09T03:59:00", "Last minute of the day")  # 23:59 EDT
    s.say("2026-03-09T04:01:00")  # 00:01 the next day
    ny = ("--tz", "America/New_York")
    assert seconds(report("2026-03-08", *ny)) == (0, 6, 6)
    assert seconds(report("2026-03-09", *ny)) == (0, 1, 1)
    assert '01:58 "Before the clock jumps"' in text("2026-03-08", *ny)
    f = world.session("fall")
    f.ask("2026-11-01T04:00:00", "First minute of the long day")  # 00:00 EDT
    f.say("2026-11-01T04:01:00")
    f.ask("2026-11-02T04:58:00", "Last minutes of the long day")  # 23:58 EST, 25 hours in
    f.say("2026-11-02T05:03:00")  # 00:03 the next day
    assert seconds(report("2026-11-01", *ny)) == (0, 3, 3)


def test_subagents_add_agent_time_only(world, report):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "Look into both questions")
    s.say(f"{DAY}T09:01:00")
    for name in ("agent-1", "agent-2"):
        sub = world.session("s1", sub=name)
        sub.ask(f"{DAY}T09:01:00", "A task the agent wrote, not the person")
        sub.say(f"{DAY}T09:09:00")
    d = report(DAY)
    assert seconds(d) == (0, 9, 9)
    p = d["projects"][0]
    assert [a["text"] for a in p["asks"]] == ["Look into both questions"] and p["sessions"] == 1


def test_resumed_session_with_copied_history(world, report):
    a = world.session("a")
    a.ask(f"{DAY}T09:00:00", "Write the import script")
    a.write(f"{DAY}T09:04:00", world.project / "load.py", "print('load the file')\n")
    a.ask(f"{DAY}T09:06:00", "Now add a dry run")  # no answer in this file
    b = world.session("b")
    for r in a.rows:
        b.put({**r, "sessionId": "b"})
    b.say(f"{DAY}T09:09:00")
    d = report(DAY)
    p = d["projects"][0]
    assert seconds(d) == (2, 7, 9)
    assert [x["text"] for x in p["asks"]] == ["Write the import script", "Now add a dry run"]
    assert len(p["files"]) == 1 and p["unfinished"] == []


def test_week_has_a_row_per_day(world, report, text):
    s = world.session()
    s.ask("2026-03-02T09:00:00", "Monday work on the page")
    s.say("2026-03-02T09:05:00")
    s.ask("2026-03-08T23:58:00", "Sunday work on the page")
    s.say("2026-03-09T00:03:00")
    d = report("week", "2026-03-04")
    assert (d["first"], d["last"]) == ("2026-03-02", "2026-03-08")
    assert [x["seconds"] // 60 for x in d["days"]] == [5, 0, 0, 0, 0, 0, 2]
    assert seconds(d) == (0, 7, 7)
    assert "- 2026-03-08: 2 min" in text("week", "2026-03-04")


def test_a_long_command_over_midnight_went_on(world, report):
    s = world.session()
    s.ask("2026-03-01T23:50:00", "Run the whole simulation")
    s.say("2026-03-02T00:20:00", "Finished.")  # 30 min without a record: no time is counted, but it was answered
    d = report("2026-03-01")
    assert seconds(d) == (0, 0, 0) and [u["kind"] for u in d["projects"][0]["unfinished"]] == ["went_on"]
