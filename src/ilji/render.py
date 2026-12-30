"""The report as Markdown, in English or Korean."""

from __future__ import annotations

import os
from datetime import date, tzinfo
from pathlib import Path

from .mask import UNSEEN, plain
from .times import local

EN = {
    "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "title": "Work diary, {day}", "week": "Work diary, week of {first} to {last}",
    "checked": "Checked against the disk at {at}.", "partial": "The period is not over yet.",
    "time": "Time (estimate): {either} in all. You {person}, agents {agent}. Pauses over {gap} min are left out, and work at the same time is counted once.",
    "overlap": "You and the agents worked at the same time for part of it, so the two do not add up to the total.",
    "files_sum": "Files: {same} there with the same content, {changed} changed since, {gone} gone, {removed} removed that day.",
    "weak": "Not compared as a whole: {weak} there, judged by the last edit or the file time only.", "unknown_sum": "Could not be looked at: {unknown}.",
    "none": "No work found in the records.", "ptime": "Time (estimate): {either} (you {person}, agents {agent})",
    "asked": "Asked ({n})", "files": "Files made or changed ({n})", "commits": "Commits ({n})", "links": "Pull requests and releases, as seen in the transcript, not checked online",
    "open": "Left unfinished", "again": "To ask again",
    "made": "made", "edited": "changed", "same": "there, same content", "same_edit": "there, the last edit is still in it, the rest not compared",
    "same_time": "there, not written to since by its file time, content not compared", "same_differs": "there, not written to since by its file time, but the text is not the recorded one",
    "changed_time": "there, written to since by its file time, content not compared", "unknown": "could not be looked at",
    "changed_x": "there, changed since", "gone": "gone", "gone_at": "gone, the same content is now at {path}", "removed": "removed that day", "uncommitted": "not committed",
    "branch": "in the repository", "loose": "in the repository but on no branch, amended or dropped", "missing": "not found in the repositories on this disk",
    "pushed": "pushed", "unpushed": "not pushed", "outside": "found in git only",
    "pr": "pull request opened", "release": "release made", "linked": "pull request linked to the session",
    "unanswered": 'the last message got no finished answer: "{text}"', "interrupted": 'you stopped the agent: "{text}"', "error": 'ended in an API error: "{text}"',
    "tool": 'ended in the middle of a tool call: "{text}"', "running": "a session is still running", "went_on": "work went on after midnight, see the next day",
    "todo": "on the task list, not done: {text}",
    "later": "Also, from what I said later:", "more": "and {n} more (--max 0 lists all)", "scratch": "{n} files in temporary folders are not listed",
    "brief": "{n} files were made and removed again, not listed",
    "quiet": "{n} folders with nothing to list, such as runs a program started in a temporary folder, are counted in the time only.",
    "left_out": "{n} projects were left out on request, with their time.",
    "unread": "{n} transcript files could not be read.", "h": "{h} h {m} min", "m": "{m} min", "less": "under 1 min", "day_time": "Time per day",
}  # fmt: skip
KO = {
    "days": ["월", "화", "수", "목", "금", "토", "일"],
    "title": "작업 일지 {day}", "week": "작업 일지 {first}부터 {last}까지",
    "checked": "디스크와 대조한 시각: {at}.", "partial": "아직 끝나지 않은 기간이다.",
    "time": "시간(추정): 모두 {either}. 사람 {person}, 에이전트 {agent}. {gap}분 넘게 쉰 시간은 빼고, 동시에 한 일은 한 번만 셌다.",
    "overlap": "사람과 에이전트가 동시에 일한 시간이 있어 둘을 더한 값은 합계와 다르다.",
    "files_sum": "파일: 같은 내용으로 있음 {same}개, 그 뒤 바뀜 {changed}개, 없음 {gone}개, 그날 지움 {removed}개",
    "weak": "전체 내용을 비교하지 못한 파일: {weak}개. 있기는 하며, 마지막 수정이나 파일 시각만 보고 판단했다.", "unknown_sum": "확인하지 못한 파일: {unknown}개",
    "none": "기록에서 찾은 작업이 없다.", "ptime": "시간(추정): {either} (사람 {person}, 에이전트 {agent})",
    "asked": "부탁한 일 ({n})", "files": "만들거나 고친 파일 ({n})", "commits": "커밋 ({n})", "links": "PR과 릴리스 (대화 기록에서 본 것, 온라인 확인은 안 함)",
    "open": "끝나지 않은 일", "again": "다음에 다시 시킬 때",
    "made": "만듦", "edited": "고침", "same": "있음, 내용 같음", "same_edit": "있음, 마지막 수정이 남아 있음(나머지는 비교 못 함)",
    "same_time": "있음, 파일 시각으로는 그 뒤 바뀌지 않음(내용은 비교 못 함)", "same_differs": "있음, 파일 시각으로는 그 뒤 바뀌지 않았으나 기록과 내용이 다름",
    "changed_time": "있음, 파일 시각으로는 그 뒤 바뀜(내용은 비교 못 함)", "unknown": "확인하지 못함",
    "changed_x": "있음, 그 뒤 바뀜", "gone": "없음", "gone_at": "없음, 같은 내용이 {path}에 있음", "removed": "그날 지움", "uncommitted": "커밋 안 됨",
    "branch": "저장소에 있음", "loose": "저장소에 있으나 어느 브랜치에도 없음(고쳐 썼거나 버림)", "missing": "이 디스크의 저장소에서 찾지 못함",
    "pushed": "푸시됨", "unpushed": "푸시 안 됨", "outside": "git에서만 찾음",
    "pr": "PR 올림", "release": "릴리스 냄", "linked": "세션에 연결된 PR",
    "unanswered": '마지막 말에 답이 끝나지 않음: "{text}"', "interrupted": '사람이 멈춤: "{text}"', "error": 'API 오류로 끝남: "{text}"',
    "tool": '도구를 쓰던 중에 끝남: "{text}"', "running": "아직 돌고 있는 세션이 있음", "went_on": "자정을 넘겨 이어짐, 다음 날 일지 참고", "todo": "할 일 목록에 남음: {text}",
    "later": "나중에 덧붙인 말:", "more": "그 밖에 {n}개 (--max 0이면 모두 표시)", "scratch": "임시 폴더의 파일 {n}개는 적지 않음", "brief": "만들었다가 다시 지운 파일 {n}개는 적지 않음",
    "quiet": "적을 내용이 없는 폴더 {n}개(프로그램이 임시 폴더에서 시작한 실행 등)는 시간에만 넣었다.", "left_out": "요청에 따라 프로젝트 {n}개를 시간까지 뺐다.",
    "unread": "읽지 못한 대화 기록 파일이 {n}개 있다.", "h": "{h}시간 {m}분", "m": "{m}분", "less": "1분 미만", "day_time": "날짜별 시간",
}  # fmt: skip


def span(seconds: float, t: dict) -> str:
    minutes = int(seconds / 60 + 0.5)
    if minutes == 0:
        return t["less"] if seconds > 0 else t["m"].format(m=0)
    return t["h"].format(h=minutes // 60, m=minutes % 60) if minutes >= 60 else t["m"].format(m=minutes)


def _safe(text: str) -> str:
    """Text from the records must not turn into headings, comments or HTML in the diary."""
    return " ".join(plain(text).split()).replace("<", "\\<").replace("`", "'")


def _path(path: str, root: str = "") -> str:
    p = Path(path)
    if root and p != Path(root) and p.is_relative_to(root):
        text = p.relative_to(root).as_posix()
    elif p.is_relative_to(Path.home()):
        text = ("~/" + p.relative_to(Path.home()).as_posix()).removesuffix("/.")
    else:
        text = p.as_posix()
    return "`" + UNSEEN.sub("", " ".join(text.replace("`", "'").split("\n"))) + "`"


def _file(f: dict, root: str, t: dict) -> str:
    if f["state"] == "gone" and f["found_at"]:
        state = t["gone_at"].format(path=_path(f["found_at"], root))
    elif f["state"] == "same":
        state = t[{"content": "same", "edit": "same_edit", "time": "same_time", "differs": "same_differs"}[f["how"]]]
    elif f["state"] == "changed" and f["how"] == "time":
        state = t["changed_time"]
    else:
        state = t["changed_x" if f["state"] == "changed" else f["state"]]
    return f"{t['made'] if f['made'] else t['edited']} {_path(f['path'], root)}: {state}" + (f", {t['uncommitted']}" if f["uncommitted"] else "")


def _commit(c: dict, t: dict) -> str:
    notes = [t[c["state"]]] + ([] if c["pushed"] is None else [t["pushed" if c["pushed"] else "unpushed"]]) + ([] if c["seen"] else [t["outside"]])
    return f"{c['hash']} {_safe(c['subject'])}: {', '.join(notes)}" + (f", {c['url']}" if c["url"] else "")


def _request(r: dict, t: dict) -> list[str]:
    text = r["first"]
    if r["later"]:
        text += "\n\n" + t["later"] + "\n" + "\n".join(f"- {x}" for x in r["later"])
    text = plain(text).replace("<!--", "< !--")
    fence = "```"
    while fence in text:
        fence += "`"
    return [f"{fence}text", *text.split("\n"), fence, ""]


def markdown(d: dict, lang: str, tz: tzinfo | None, most: int = 12) -> str:
    t = KO if lang == "ko" else EN
    one = d["first"] == d["last"]
    weekday = t["days"][date.fromisoformat(d["first"]).weekday()]
    out = [f"## {t['title'].format(day=d['first'] + f' ({weekday})') if one else t['week'].format(first=d['first'], last=d['last'])}", ""]

    def when(at: float) -> str:
        return local(at, tz).strftime("%H:%M" if one else "%m-%d %H:%M")

    def section(title: str, rows: list[str], extra: tuple[str, ...] = ()) -> None:
        if not rows and not extra:
            return
        shown = rows if most == 0 else rows[:most]
        out.extend([title + ":", "", *(f"- {r}" for r in shown)])
        if len(rows) > len(shown):
            out.append("- " + t["more"].format(n=len(rows) - len(shown)))
        out.extend(f"- {x}" for x in extra)
        out.append("")

    s = d["seconds"]
    times = {k: span(v, t) for k, v in s.items()}
    if d["projects"] or s["either"]:
        out.append(t["time"].format(gap=f"{d['gap_minutes']:g}", **times))
        if s["person"] + s["agent"] - s["either"] >= 60:
            out.append(t["overlap"])
        if any(d["files"].values()):
            out.append(t["files_sum"].format(**d["files"]))
            out += [t[text].format(**d["files"]) for k, text in (("weak", "weak"), ("unknown", "unknown_sum")) if d["files"][k]]
    else:
        out.append(t["none"])
    for k in ("quiet", "left_out", "unread"):
        if d[k]:
            out.append(t[k].format(n=d[k]))
    out.append(t["checked"].format(at=d["checked_at"][:16].replace("T", " ")) + (" " + t["partial"] if d["partial"] else ""))
    out.append("")
    if not one:
        section(t["day_time"], [f"{x['date']}: {span(x['seconds'], t)}" for x in d["days"]])
    names = [Path(p["root"]).name for p in d["projects"]]
    for p, name in zip(d["projects"], names, strict=True):
        out += [f"### {_safe(name) or os.sep}", "", f"{_path(p['root'])}. " + t["ptime"].format(**{k: span(v, t) for k, v in p["seconds"].items()}), ""]
        section(t["asked"].format(n=len(p["asks"])), [f'{when(a["at"])} "{_safe(a["text"])}"' for a in p["asks"]])
        section(t["files"].format(n=len(p["files"])), [_file(f, p["root"], t) for f in p["files"]], tuple(t[k].format(n=p[k]) for k in ("scratch", "brief") if p[k]))
        section(t["commits"].format(n=len(p["commits"])), [_commit(c, t) for c in p["commits"]])
        section(t["links"], [f"{t[x['kind']]}: {_safe(x['url'])}" for x in p["links"]])
        section(t["open"], [t[u["kind"]].format(text=_safe(u["text"])) for u in p["unfinished"]])
        if p["again"]:
            out += [t["again"] + ":", ""]
            for r in p["again"] if most == 0 else p["again"][:most]:
                out += _request(r, t)
    return "\n".join(out).rstrip() + "\n"
