# ilji

A work diary from Claude Code records and git, with every file and commit checked against the disk.

People who work with agents all day find it hard to say in the evening what was done, and a diary written by the agent repeats what the agent claimed. Such claims can be wrong: a study of two agent benchmarks found that agents often assert completion when the environment shows otherwise, in 45 to 48 percent of the failed runs in one group of tasks ([arXiv 2606.09863](https://arxiv.org/abs/2606.09863)).

ilji (일지, Korean for a work diary) reads the records Claude Code keeps on your computer and then looks at the disk and at git. It uses no model and no network.

This is the output for the invented day in `examples/demo.py`, with the folder path shortened. In the records the agent says "All done. Every file is in place."

````text
## Work diary, 2026-03-02 (Monday)

Time (estimate): 27 min in all. You 4 min, agents 23 min. Pauses over 10 min are left out, and work at the same time is counted once.
Files: 1 there with the same content, 1 changed since, 1 gone, 0 removed that day.
Checked against the disk at 2026-12-30 09:14.

### shop-api

`~/dev/shop-api`. Time (estimate): 27 min (you 4 min, agents 23 min)

Asked (2):

- 09:00 "Add a retry with backoff to the payment webhook. Three tries at most."
- 09:25 "Write the waiting times to the log, but never the card number."

Files made or changed (3):

- made `retry.py`: there, changed since, not committed
- made `test_retry.py`: there, same content
- made `notes.md`: gone, the same content is now at `docs/backoff.md`

Commits (1):

- 4af4325f4 Add retry with backoff: in the repository

To ask again:

```text
Add a retry with backoff to the payment webhook. Three tries at most.

Also, from what I said later:
- Write the waiting times to the log, but never the card number.
```
````

[한국어 안내](https://github.com/hyeonjoong/ilji/blob/main/README.ko.md) | [Design notes (Korean)](https://github.com/hyeonjoong/ilji/blob/main/docs/planning.ko.md)

## Start

```bash
pip install git+https://github.com/hyeonjoong/ilji
```

```bash
ilji today
ilji yesterday --lang ko
ilji 2026-03-01 --json
ilji week
ilji yesterday --append ~/diary.md
```

- `--append FILE` adds the entry once. If the entry for that day is there, nothing happens. Existing text is not rewritten, and a copy of the file as it was is kept next to it as `FILE.before-ilji`.
- An entry is never updated, so append `yesterday` rather than `today`.
- `--exclude NAME_OR_PATH` leaves out a project with its files and time. `client-*` works too.
- `ilji schedule --append ~/diary.md` prints a cron line that writes the day before at 00:10. With `--launchd` it prints a launchd file for macOS. ilji installs nothing.
- `ilji week` covers Monday to Sunday of this week, `ilji week 2026-03-04` the week of that date.
- `ilji --help` lists the rest.

## How it works

| line in the diary | where it comes from | checked against |
|---|---|---|
| asked | your own messages, shortened, not reworded | nothing |
| files | successful Write and Edit calls, and file changes Claude Code noted for shell commands | the file on the disk: whole text where the records hold it, else the last edit, else only the file time, and the diary says which |
| commits | the output of `git commit` in the records, plus commits with your git address that only git knows. They are listed under the project of their repository, or where the work was done if that has no entry | the repository: on a branch, on no branch, or not found. Pushed or not, as far as this computer knows |
| pull requests, releases | the output of `gh pr create` and `gh release create`, and links Claude Code noted | nothing, there is no network |
| left unfinished | a last message without a finished answer (also when a tool finished and nothing was said after it), a stop by you, an API error, an open tool call, open items on the task list | nothing |
| to ask again | the first message of a session that ended normally and left a file, commit, pull request or release, with what you added later | nothing |

The wording says which check was made. "Same content" is a comparison of the whole text. "The last edit is still in it, the rest not compared" and "not written to since by its file time, content not compared" are weaker, and such files are counted on a line of their own, not as the same. Files made by shell commands can only be judged by their time.

Time is an estimate. The time before one of your messages is yours, up to the pause limit (`--gap`, 10 minutes). All other time between two records is the agent's, under the same limit. Sessions and subagents that run together are counted once. The day begins and ends at midnight in your time zone, and days with a clock change have 23 or 25 hours.

Prompts written by a program (`claude -p`, the SDK) are not shown as yours. `--programs` shows them.

Keys, tokens and passwords of common forms are replaced with `[hidden]` before anything is shortened or printed.

## What was tested

- 71 tests on macOS with Python 3.14. The time sums were worked out by hand: pauses, midnight, both clock changes of New York in 2026, two sessions at once, a resumed session with copied history, subagents.
- Files that were kept, changed, deleted, renamed, or edited without the records holding the whole text. Commits that were amended away, never existed, were made outside the records, by someone else, or in another project.
- Three processes adding the same day to one diary at the same moment, 12 times: one entry each time, and the text before it untouched.
- One real run: a Claude Haiku agent wrote three files and committed them. Then one file was changed and one renamed by hand, and the diary showed both. The run also uncovered two bugs, a commit shown under the wrong project and short files not recognised after a rename. Both have tests now.

## Limits

- It can tell that a file is there with the same text. It cannot tell whether the text is right.
- "Changed since" does not say who changed it. A shell command of the agent may have done it if Claude Code did not note the change.
- Reading while the agent works, and thinking away from the keyboard, are not measured as your time. Do not use the numbers for billing without a look.
- Claude Code deletes old transcripts, by default after 30 days. Days before that cannot be written later.
- Masking works by pattern. A secret in an ordinary sentence can get through, and file paths are printed as they are. Read the entry before you share it.
- Commits that only git knows are matched by the `user.email` set for the repository. Without one, none are listed.
- Renames are looked for in the project folder only, up to 20,000 files or 3 seconds.
- Only Claude Code transcripts are read. Commits are found in repositories the day's work touched.

## Similar tools

[agentlog](https://github.com/iselur/agentlog) is the closest one found. It gives a daily log for Claude Code and Codex without a model, and at a terminal a brief written by one. It counts parallel time once and marks work as done only with a receipt in the transcript. [ccstory](https://pypi.org/project/ccstory/) also counts parallel time once. [wdid](https://github.com/splitbrain/wdid) lists the sessions of a day, [clerk](https://github.com/vulcanshen/clerk) has a model write summaries, and [claude-code-worklog](https://github.com/moldspoon/claude-code-worklog) makes time sheets as CSV. Their descriptions do not mention comparing file contents with the disk, which is what ilji adds. Their code was not read. If you want Codex support or a written brief, use agentlog.

## Development

```bash
pip install -e ".[test]"
pytest -n 2
```

MIT license.
