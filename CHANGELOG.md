# Changelog

## 0.1.1 (2026-12-30)

- A session that was resumed after a crash and then finished was listed as left unfinished, "ended in the middle of a tool call".
- A last message with a picture that got no answer was taken for finished, and its request was offered under "To ask again".
- The value after an option such as `--password` or `--api-key`, written with a space, was not hidden.
- A worktree that points to its repository with a relative path (possible since git 2.48) was shown as a project of its own with a wrong path.
- Shell commands you typed yourself with `!` were listed as requests, with their tags.
- A crash while adding to a diary left a lock file that had to be deleted by hand. The diary itself is now locked, and the system lets go of it when ilji ends. A `.ilji-lock` file left by 0.1.0 does no harm and can be deleted.
- When the disk was full, half an entry could stay in the diary, and the next run took the day for written. It is taken back now.

## 0.1.0 (2026-12-30)

First release: the diary of a day or week from Claude Code transcripts and git, files and commits checked against the disk, time with parallel work counted once, unfinished work, requests to reuse, English and Korean, JSON, adding to a diary file once, and a printed schedule line.
