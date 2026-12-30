"""Put the records, the disk and git together into one report, a plain dict."""

from __future__ import annotations

import fnmatch
import os
import time
from datetime import date, timedelta, tzinfo
from pathlib import Path

from . import check
from .mask import mask, short
from .times import bounds, local, spans, total
from .transcripts import Session, read_all

FIRST_WORDS, LATER_WORDS, LATER_COUNT = 900, 240, 6
TOO_SHORT = 8  # characters: "yes", "go on" and the like do not help next time


def is_left_out(path: str, exclude: list[str]) -> bool:
    """An entry is a folder path, or a name pattern for any folder on the way."""
    for e in exclude:
        if "/" in e or "\\" in e or e.startswith("~"):
            if check.under(path, os.path.abspath(os.path.expanduser(e))):
                return True
        elif any(fnmatch.fnmatchcase(part.lower(), e.lower()) for part in Path(path).parts):
            return True
    return False


def next_request(s: Session, hi: float) -> dict:
    """The first message of the session and what the person added later, in their words."""
    first = mask(s.first).strip()
    later = []
    for at, text in s.asks:
        t = short(mask(text), LATER_WORDS)
        if at < hi and text != s.first and len(t) >= TOO_SHORT and t not in later and not t.startswith("/"):
            later.append(t)
    cut = len(first) > FIRST_WORDS
    return {"first": first[:FIRST_WORDS].rstrip() + (" ..." if cut else ""), "later": later[:LATER_COUNT], "more": max(0, len(later) - LATER_COUNT)}


def unfinished_of(s: Session, now: float, gap: float) -> list[dict]:
    out = []
    if s.goes_on:
        out.append({"kind": "went_on", "text": ""})
    elif s.last and now - max(t for t, _ in s.events) <= gap:
        out.append({"kind": "running", "text": ""})
    elif s.last:
        out.append({"kind": s.last, "text": short(mask(s.asks[-1][1]), 120) if s.asks else ""})
    out += [{"kind": "todo", "text": short(mask(text), 160)} for text, status in s.todos.values() if text and status not in ("completed", "deleted")]
    return out


def weak(f: dict) -> bool:
    """There, but the whole text was not found to be the same nor different: only the last edit or the file time speaks for it."""
    return f["how"] in ("time", "differs") and f["state"] in ("same", "changed") or f["how"] == "edit" and f["state"] == "same"


def commit_row(at: float, full: str, subject: str, state: str, pushed: bool | None, web: str, seen: bool) -> dict:
    return {"at": at, "hash": full[:9], "subject": mask(subject), "state": state, "pushed": pushed, "url": f"{web}/commit/{full}" if pushed and web else "", "seen": seen}


def build(first: date, last: date, tz: tzinfo | None, folder: Path, gap: float = 600, exclude: list[str] | None = None, people: bool = False, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    exclude = exclude or []
    lo, hi = bounds(first, last, tz)
    sessions, unread = read_all(folder, lo, hi, gap, people)
    parents = {s.id: s for s in sessions if not s.sub}
    roots: dict[str, str] = {}

    def root_of(s: Session) -> str:
        cwd = parents[s.id].cwd if s.sub and s.id in parents else s.cwd
        if cwd not in roots:
            roots[cwd] = check.project_root(cwd)
        return roots[cwd]

    groups: dict[str, list[Session]] = {}
    left_out = set()
    for s in sessions:
        root = root_of(s)
        if is_left_out(root, exclude) or is_left_out(s.cwd, exclude):
            left_out.add(root)
        else:
            groups.setdefault(root, []).append(s)

    # Files: one row per path over the whole period, shown in the project that touched it last.
    ops = [o for group in groups.values() for s in group for o in s.ops if lo <= o.at < hi and not is_left_out(o.path, exclude)]
    home_of = {path: root for _, path, root in sorted((o.at, o.path, root) for root, group in groups.items() for s in group for o in s.ops)}
    rows = check.file_states(ops)
    repos: dict[str, check.Repo] = {}
    first_user: dict[str, str] = {}
    known: set[str] = set()
    projects = []
    quiet = 0
    all_person: list = []
    all_agent: list = []
    for root, group in groups.items():
        person, agent = [], []
        for s in group:
            p, a = spans(s.events, gap, lo, hi)
            person += p
            agent += a
        all_person += person
        all_agent += agent
        mine = [r for r in rows if home_of.get(r["path"]) == root]
        scratch = [r for r in mine if check.is_temporary(r["path"]) and not check.under(r["path"], root)]
        brief = [r for r in mine if r["made"] and r["state"] == "removed"]  # made and removed again, such as test output
        files = [r for r in mine if r not in scratch and r not in brief]
        check.find_moved(files, root)

        # Commits: first those the transcript shows, then others of the same author that only git knows.
        shell = [(at, cmd, out, cwd, s) for s in group for at, cmd, out, cwd in s.shell if not any(is_left_out(f, exclude) for f in check.folders_of(cmd, cwd))]
        places = [root] + [f for _, cmd, _, cwd, _ in shell if "git" in cmd for f in check.folders_of(cmd, cwd)] + [os.path.dirname(r["path"]) for r in files]
        here = [r for r in check.repos_of(dict.fromkeys(places)) if not is_left_out(r, exclude)]
        for r in here:
            if r not in repos:
                repos[r] = check.Repo(r, lo, hi)
                first_user[r] = root
        commits, links, made_by = [], [], set()
        for at, cmd, out, _, s in shell:
            for h, subject in check.commits_in(cmd, out):
                hit = next(((repos[r], f) for r in here if (f := repos[r].find(h))), None)
                full, state = hit[1] if hit else (h, "missing")
                if full in known:
                    continue
                known.add(full)
                made_by.add(s.id) if state == "branch" else None
                pushed = hit[0].is_pushed(full) if hit and state == "branch" else None
                commits.append({**commit_row(at, full, subject, state, pushed, hit[0].web if hit else "", True), "_repo": hit[0].root if hit else ""})
            for kind, url in check.links_in(cmd, out):
                links.append({"at": at, "kind": kind, "url": url})
                made_by.add(s.id)
        for s in group:
            links += [{"at": at, "kind": "linked", "url": u} for at, u in s.links]
        links = list({x["url"]: x for x in sorted(links, key=lambda x: (x["kind"] != "linked", -x["at"]))}.values())
        links = [{**x, "url": mask(x["url"])} for x in sorted(links, key=lambda x: x["at"])]
        loose = set().union(*(repos[r].uncommitted() for r in here)) if files and here else set()
        for r in files:
            r["uncommitted"] = r["state"] in ("same", "changed") and os.path.normpath(r["path"]) in loose

        # What was asked, what is open, what can be asked again.
        real = [s for s in group if not s.sub and not s.program and s.fresh]
        asks = [{"at": at, "text": short(mask(t), 160)} for at, t in sorted({x for s in group for x in s.asks})]
        unfinished, again = [], []
        for s in real:
            if s.last_uuid and any(o is not s and s.last_uuid in o.uuids and max(o.events) > max(s.events) for o in group):
                continue  # the work went on in a resumed copy of this session
            left = unfinished_of(s, now, gap)
            unfinished += [x for x in left if x not in unfinished]
            kept = any(s.id in r["sessions"] and r["state"] in ("same", "changed") for r in files)
            if s.first and not left and (kept or s.id in made_by):
                request = next_request(s, hi)
                if request not in again:
                    again.append(request)
        projects.append({
            "root": root, "asks": asks, "sessions": len(real), "programs": sum(s.program and not s.sub for s in group), "_time": (person, agent),
            "files": [{k: r[k] for k in ("path", "made", "state", "how", "found_at", "uncommitted")} for r in files], "scratch": len([r for r in scratch if r not in brief]), "brief": len(brief),
            "commits": commits, "links": links, "unfinished": unfinished, "again": again,
        })  # fmt: skip

    # A commit goes to the project of its repository, when that project is in the diary too.
    by_root = {p["root"]: p for p in projects}
    for p in projects:
        rows, p["commits"] = p["commits"], []
        for c in rows:
            c["_home"] = by_root.get(c.pop("_repo"), p)
        p["_rows"] = rows
    for c in [c for p in projects for c in p.pop("_rows")]:
        c.pop("_home")["commits"].append(c)

    # Commits made outside the transcripts go to the project of their repository, or to the first project that touched it.
    for root, repo in repos.items():
        home = next((p for p in projects if p["root"] == root), None) or next(p for p in projects if p["root"] == first_user[root])
        for h, c in repo.commits.items():
            if h not in known and c["mine"]:
                known.add(h)
                home["commits"].append(commit_row(c["at"], h, c["subject"], "branch", repo.is_pushed(h), repo.web, False))
    kept = []
    for p in projects:
        p["commits"].sort(key=lambda c: c["at"])
        person, agent = p.pop("_time")
        p["seconds"] = {"person": round(total(person)), "agent": round(total(agent)), "either": round(total(person + agent))}
        trial = p["programs"] and not p["sessions"] and check.is_temporary(p["root"])  # a run some program started in a temporary folder
        if not trial and (p["asks"] or p["files"] or p["commits"] or p["links"] or p["unfinished"]):
            kept.append(p)
        else:
            quiet += 1
    kept.sort(key=lambda p: (-p["seconds"]["either"], p["root"]))
    days = []
    day = first
    while day <= last:
        a, b = bounds(day, day, tz)
        clip = [(max(x, a), min(y, b)) for x, y in all_person + all_agent if x < b and y > a]
        days.append({"date": day.isoformat(), "seconds": round(total(clip))})
        day += timedelta(days=1)
    listed = [f for p in kept for f in p["files"]]
    return {
        "first": first.isoformat(), "last": last.isoformat(), "checked_at": local(now, tz).isoformat(timespec="minutes"), "partial": now < hi,
        "gap_minutes": gap / 60, "seconds": {"person": round(total(all_person)), "agent": round(total(all_agent)), "either": round(total(all_person + all_agent))}, "days": days,
        "files": {**{k: sum(f["state"] == k and not weak(f) for f in listed) for k in ("same", "changed", "gone", "removed", "unknown")}, "weak": sum(map(weak, listed))},
        "projects": kept, "quiet": quiet, "left_out": len(left_out), "unread": unread,
    }  # fmt: skip
