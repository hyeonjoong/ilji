DAY = "2026-03-02"


def test_commits_checked_in_the_repository(world, git, report, text):
    s, p = world.session(), world.project
    s.ask(f"{DAY}T09:50:00", "Commit the work in steps")
    s.write(f"{DAY}T09:51:00", p / "a.txt", "first version of the text\n")
    git("add", ".")
    s.tool(f"{DAY}T10:00:00", "Bash", {"command": "git commit -m one"}, git("commit", "-m", "Add the text"))
    git("commit", "--allow-empty", "-m", "Second step", when=f"{DAY}T10:01:00")
    lost = git("commit", "--allow-empty", "-m", "Worng spelling", when=f"{DAY}T10:02:00")
    s.tool(f"{DAY}T10:02:00", "Bash", {"command": "git commit -m x"}, lost)
    git("commit", "--amend", "--allow-empty", "-m", "Right spelling", when=f"{DAY}T10:03:00")
    s.tool(f"{DAY}T10:04:00", "Bash", {"command": "git commit -m y"}, "[main 1234567] A commit that never was\n 1 file changed\n")
    git("-c", "user.email=other@example.invalid", "commit", "--allow-empty", "-m", "Work of a colleague", when=f"{DAY}T10:05:00")
    git("commit", "--allow-empty", "-m", "The next day", when="2026-03-03T00:00:00")
    s.write(f"{DAY}T10:06:00", p / "b.txt", "a file nobody committed\n")
    s.say(f"{DAY}T10:07:00")
    rows = {c["subject"]: (c["state"], c["seen"], c["pushed"]) for c in report(DAY)["projects"][0]["commits"]}
    assert rows == {
        "Add the text": ("branch", True, None),
        "Second step": ("branch", False, None),
        "Worng spelling": ("loose", True, None),
        "Right spelling": ("branch", False, None),
        "A commit that never was": ("missing", True, None),
    }
    out = text(DAY)
    assert "Add the text: in the repository\n" in out
    assert "Second step: in the repository, found in git only\n" in out
    assert "Worng spelling: in the repository but on no branch, amended or dropped\n" in out
    assert "1234567 A commit that never was: not found in the repositories on this disk\n" in out
    assert "- made `a.txt`: there, same content\n" in out
    assert "- made `b.txt`: there, same content, not committed\n" in out


def test_pushed_commits_get_a_link(world, git, text):
    remote = world.base / "remote.git"
    git("init", "--bare", str(remote))
    git("remote", "add", "origin", str(remote))
    git("commit", "--allow-empty", "-m", "Pushed work")
    git("push", "origin", "main")
    git("remote", "set-url", "origin", "https://user:" + "pw12345@github.com/example/shop.git")
    git("commit", "--allow-empty", "-m", "Local work", when=f"{DAY}T10:01:00")
    world.session().ask(f"{DAY}T09:50:00", "Push the first part only")
    out = text(DAY)
    full = git("rev-parse", "HEAD~1").strip()
    assert f"{full[:9]} Pushed work: in the repository, pushed, found in git only, https://github.com/example/shop/commit/{full}\n" in out
    assert "Local work: in the repository, not pushed, found in git only\n" in out
    assert "pw12345" not in out


def test_commit_in_another_folder(world, git, report):
    s = world.session(cwd=world.folder("start"))
    s.tool(f"{DAY}T10:00:00", "Bash", {"command": f'cd "{world.project.as_posix()}" && git commit -m z'}, git("commit", "--allow-empty", "-m", "Made from outside"))
    assert [(c["subject"], c["state"]) for c in report(DAY)["projects"][0]["commits"]] == [("Made from outside", "branch")]


def test_a_commit_only_git_knows_goes_to_the_project_that_used_the_repository(world, git, report):
    """Found in a real trial: such commits were shown under whichever project came last."""
    git("commit", "--allow-empty", "-m", "Made by a script")
    a = world.session("a", cwd=world.folder("start"))
    a.ask(f"{DAY}T09:00:00", "Run the release script")
    a.tool(f"{DAY}T10:00:00", "Bash", {"command": f'cd "{world.project.as_posix()}" && git log'}, "")
    b = world.session("b", cwd=world.folder("other"))
    b.ask(f"{DAY}T09:00:00", "Something else entirely")
    b.say(f"{DAY}T09:09:00")
    assert {p["root"].replace("\\", "/").split("/")[-1]: len(p["commits"]) for p in report(DAY)["projects"]} == {"start": 1, "other": 0}


def test_pull_requests_and_releases(world, text):
    s = world.session()
    s.ask(f"{DAY}T09:00:00", "Open the pull request")
    s.tool(f"{DAY}T09:01:00", "Bash", {"command": "gh pr create --fill"}, "https://github.com/example/shop/pull/7\n")
    s.tool(f"{DAY}T09:02:00", "Bash", {"command": "gh release create v1.2.0"}, "https://github.com/example/shop/releases/tag/v1.2.0\n")
    s.tool(f"{DAY}T09:03:00", "Bash", {"command": "cat notes.md"}, "see https://github.com/example/shop/pull/99\n")
    s.put({"type": "pr-link", "prUrl": "https://github.com/example/shop/pull/7", "timestamp": f"{DAY}T09:01:01Z", "sessionId": "s1"})
    s.say(f"{DAY}T09:04:00")
    out = text(DAY)
    assert "not checked online:\n\n- pull request opened: https://github.com/example/shop/pull/7\n- release made: https://github.com/example/shop/releases/tag/v1.2.0\n" in out
    assert "pull/99" not in out and out.count("pull/7") == 1


def test_worktree_counts_as_its_repository(world, git, report):
    git("commit", "--allow-empty", "-m", "Start")
    tree = world.base / "tree"
    git("worktree", "add", str(tree), "-b", "side")
    world.session("a", cwd=tree).ask(f"{DAY}T09:00:00", "Work in the side branch")
    assert [p["root"] for p in report(DAY)["projects"]] == [str(world.project)]


def test_a_commit_goes_to_the_project_of_its_repository(world, git, report):
    a = world.session("a", cwd=world.folder("start"))
    a.ask(f"{DAY}T09:00:00", "Commit over there")
    a.tool(f"{DAY}T10:00:00", "Bash", {"command": f'cd "{world.project.as_posix()}" && git commit -m z'}, git("commit", "--allow-empty", "-m", "Made from outside"))
    b = world.session("b")
    b.ask(f"{DAY}T09:00:00", "Work in the shop itself")
    b.say(f"{DAY}T09:09:00")
    d = report(DAY)
    assert {p["root"].replace("\\", "/").split("/")[-1]: [c["subject"] for c in p["commits"]] for p in d["projects"]} == {"start": [], "shop": ["Made from outside"]}


def test_without_an_address_no_commit_is_taken_for_yours(world, git, report, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(world.base / "none"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    git("commit", "--allow-empty", "-m", "Work of a colleague")
    git("config", "--unset", "user.email")
    world.session().ask(f"{DAY}T09:00:00", "Look at the history")
    assert report(DAY)["projects"][0]["commits"] == []


def test_commits_in_a_project_left_out_are_not_mentioned(world, git, text):
    secret = world.project.as_posix()
    s = world.session(cwd=world.folder("start"))
    s.ask(f"{DAY}T09:00:00", "Work in two places")
    s.tool(f"{DAY}T10:00:00", "Bash", {"command": f'cd "{secret}" && git commit -m z'}, git("commit", "--allow-empty", "-m", "Quiet words"))
    assert "Quiet words" in text(DAY) and "Quiet words" not in text(DAY, "--exclude", "shop")


def test_worktree_with_a_relative_link(world, git, report):
    """git 2.48 can write the way to the main repository as a relative path."""
    git("commit", "--allow-empty", "-m", "Start")
    tree = world.base / "tree"
    git("worktree", "add", str(tree), "-b", "side")
    (tree / ".git").write_text("gitdir: ../work/shop/.git/worktrees/tree\n", encoding="utf-8")
    world.session("a", cwd=tree).ask(f"{DAY}T09:00:00", "Work in the side branch")
    assert [p["root"] for p in report(DAY)["projects"]] == [str(world.project)]
