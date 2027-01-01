#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Do the documents still give one direction? Reads only, about a second.

    python3 tests/test_docs.py            checks the pages of the repository
    python3 tests/test_docs.py broken     breaks a copy of them in memory, one fault at a time: each one must be seen

One fact, one place (AGENTS.md, "The documents"): the work and its order in docs/PLAN.md, the state in docs/STATUS.md, the commands of a
trial in docs/guides/I29_TRIALS.md. Twice, by 2026-12-25, nine pages had grown an order of work of their own, and four of them named an
image that was no longer on the i29.
"""
import os
import posixpath
import re
import subprocess
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAN, STATUS, TRIALS = "docs/PLAN.md", "docs/STATUS.md", "docs/guides/I29_TRIALS.md"
NEXT, INDEX, OLD = "docs/AGENT_NEXT.md", "docs/README.md", "docs/history/"
BOARD, SERIES = "docs/grafana/tenda-i29-pro-dashboard.json", "src/i29prod/i29prod_prom.inc"
DATED = {"docs/reference/HW_FINDINGS_2026-12-20.md",
         "docs/reference/NETWORK_STOP_2026-12-23.md"}      # named in the code and in patches: they keep their names
# A heading that announces work. In another page than the plan it may only send the reader there.
ORDER = re.compile(r"order of work|in what order|next steps|left to do|what is left|remaining|roadmap", re.I)
# "the i29 runs image 14", "Le i29 a l'image 14": true for a week, then wrong for ever
# The first lines of a page of docs/history/ say that it is past, in a note
PAST = re.compile(r"^(?:> .*|)\*\*(?:Archived|Archiv\u00e9e|History|Historique|Past)\b", re.M)
RUNS = re.compile(r"\bi29 (?:now )?(?:runs|has) (?:trial )?image \d|\ble i29 a l.image \d|\bnow `[0-9a-f]{7}`", re.I)


def load():
    out = subprocess.run(["git", "-C", ROOT, "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True, encoding="utf-8")
    names = [f for f in out.stdout.split("\n") if f and os.path.exists(os.path.join(ROOT, f))]
    if len(names) < 100:
        sys.exit("git ls-files gives %d names: run this in a clone" % len(names))
    pages = {}
    for f in names:
        if f.endswith(".md") or f in (BOARD, SERIES):
            with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
                pages[f] = fh.read()
    return names, pages


def prose(text):
    """The lines outside the blocks of commands, with their numbers."""
    code = False
    for n, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith("```"):
            code = not code
        elif not code:
            yield n, line


def slug(head):
    head = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", head).replace("`", "").replace("*", "").strip().lower()
    return "".join(c for c in head if c.isalnum() or c in "-_ " or unicodedata.category(c).startswith("M")).replace(" ", "-")


def anchors(text):
    seen, out = {}, set(re.findall(r'<a (?:name|id)="([^"]+)"', text))
    for _, line in prose(text):
        m = re.match(r"#{1,6}\s+(.*?)\s*#*\s*$", line)
        if m:
            a = slug(m.group(1))
            out.add(a if a not in seen else "%s-%d" % (a, seen[a]))
            seen[a] = seen.get(a, 0) + 1
    return out


def links(names, pages):
    files, dirs, known = set(names), {"."}, {}
    for f in names:
        while "/" in f:
            f = f.rsplit("/", 1)[0]
            dirs.add(f)
    for f, text in pages.items():
        for n, line in prose(text):
            for t in re.findall(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", line):
                if re.match(r"[a-z]+:", t):
                    continue
                path, _, frag = t.partition("#")
                to = posixpath.normpath(posixpath.join(posixpath.dirname(f), path)) if path else f
                if to not in files and to not in dirs:
                    yield "%s:%d: no such file: %s" % (f, n, t)
                elif frag and to in pages and not re.match(r"L\d+", frag):
                    if frag not in known.setdefault(to, anchors(pages[to])):
                        yield "%s:%d: no such heading: %s" % (f, n, t)


def plan(names, pages):
    lines, cited = {}, set()
    for n, line in prose(pages[PLAN]):
        m = re.match(r"\| ((?:[A-Z]\d+[a-z]?)(?:, [A-Z]\d+[a-z]?)*) \|", line)
        for i in m.group(1).split(", ") if m else []:
            if i in lines:
                yield "%s:%d: %s has two lines, the first at %d" % (PLAN, n, i, lines[i])
            lines.setdefault(i, n)
        for a, b in re.findall(r"\bE(\d+)(?: to E(\d+))?", line):
            cited.update(range(int(a), int(b or a) + 1) if not b or int(b) - int(a) < 6 else (int(a), int(b)))
    known = {int(e) for e in re.findall(r"\bE(\d+)\b", pages[TRIALS])}
    for e in sorted(cited - known):
        yield "%s: E%d is not in %s" % (PLAN, e, TRIALS)
    for n, line in prose(pages[TRIALS]):
        m = re.match(r"\| \*\*(E\d+)\*\* \|.*\| ([^|]*) \|$", line)
        if m:
            ids = re.findall(r"\b[A-Z]\d+[a-z]?\b", m.group(2))
            if not any(i in lines or i[0] in "RD" for i in ids):
                yield "%s:%d: %s serves no line of the plan (%s)" % (TRIALS, n, m.group(1), m.group(2))
    # each trial has its place in the order of the trials, and the order names no other one (eight had none, 2027-01-01)
    order = re.search(r"^## In which order\n((?:(?!## ).*\n?)*)", pages[TRIALS], re.M)
    placed = set()
    for a, b in re.findall(r"\bE(\d+)(?: to E(\d+))?", order.group(1) if order else ""):
        placed.update(range(int(a), int(b or a) + 1))
    there = {int(e) for e in re.findall(r"^\| \*\*E(\d+)\*\* \|", pages[TRIALS], re.M)}
    for e in sorted(there ^ placed):
        yield "%s: E%d %s" % (TRIALS, e, "has no place in the order" if e in there else "is in the order, and has no line")
    # each line named by an objective or by the order exists
    head = pages[PLAN].split("## What is left")[0]
    for i in re.findall(r"\b[A-Z]\d+[a-z]?\b", " ".join(re.findall(r"\| ([^|]*) \|$", head, re.M))):
        if i not in lines and i[0] not in "RDETP":
            yield "%s: an objective names %s, which has no line" % (PLAN, i)


def one_place(names, pages):
    for f, text in pages.items():
        if f.startswith(OLD) or f.startswith("docs/raw/") or f in (PLAN, STATUS, "CHANGELOG.md"):
            continue
        for n, line in prose(text):
            if f not in DATED and RUNS.search(line):
                yield "%s:%d: the image of the i29 is said in %s only" % (f, n, STATUS)
        for m in re.finditer(r"^(#{2,3}) (.*)\n((?:(?!#{1,3} ).*\n?)*)", text, re.M):
            if f not in DATED and ORDER.search(m.group(2)) and "PLAN.md" not in m.group(3):
                yield "%s: \"%s\" is an order of work: it goes in %s" % (f, m.group(2), PLAN)
        base = posixpath.basename(f)
        if f.startswith("docs/") and re.search(r"20\d\d-\d\d-\d\d", base) and f not in DATED:
            yield "%s: a page with a date in its name goes to %s" % (f, OLD)


def index(names, pages):
    for f, text in pages.items():
        if re.match(r"docs/(guides|reference|history)/[^/]+\.md$", f) and not f.endswith("README.md"):
            where = OLD + "README.md" if f.startswith(OLD) else INDEX
            if posixpath.basename(f) not in pages[where]:
                yield "%s is not in %s" % (f, where)
        if f.startswith(OLD) and f != OLD + "README.md" and not PAST.search("\n".join(text.split("\n")[:12])):
            yield "%s: nothing at the top says that it is past" % f
    if pages[NEXT].count("\n") > 70:
        yield "%s has %d lines: it is one page" % (NEXT, pages[NEXT].count("\n"))


def series(names, pages):
    written = set(re.findall(r"# HELP (i29_\w+) ", pages[SERIES]))
    for name in sorted(set(re.findall(r"i29_\w+", " ".join(re.findall(r'"expr": "(.*?)", "legend', pages[BOARD])))) - written):
        yield "%s: %s, which i29prod does not write" % (BOARD, name)


def check(names, pages):
    text = {f: pages[f] for f in pages if f.endswith(".md")}
    return [x for part in (links, plan, one_place, index) for x in part(names, text)] + list(series(names, pages))


def broken(names, pages):
    def but(page, old, new):
        assert old in pages[page], (page, old)
        return dict(pages, **{page: pages[page].replace(old, new, 1)})
    plus = lambda page, text: dict(pages, **{page: pages.get(page, "") + "\n" + text + "\n"})
    # Lines leave the plan when their work is done: take those that are there
    line = re.search(r"^\| ([A-Z]\d+) \| P\d \|", pages[PLAN], re.M)[1]
    goal = re.search(r"^\| \*\*1\*\* \|.*(?= \|$)", pages[PLAN], re.M)[0]
    faults = [
        ("a link to a page that has moved", but(NEXT, "(PLAN.md)", "(PLAN_OLD.md)"), "no such file"),
        ("a link to a heading that has changed", but(NEXT, "(PLAN.md#the-goal)", "(PLAN.md#the-aim)"), "no such heading"),
        ("a second line for one piece of work", plus(PLAN, "| %s | P1 | again | E14 |" % line), line + " has two lines"),
        ("a trial that nobody wrote", plus(PLAN, "| Z9 | P1 | new | E999 |"), "E999 is not in"),
        ("a trial that serves nothing", plus(TRIALS, "| **E998** | something | Z8 |"), "E998 serves no line"),
        ("a trial without its place in the order", plus(TRIALS, "| **E997** | something | %s |" % line), "E997 has no place"),
        ("a trial of the order that has left the page", but(TRIALS, "| E1, E50,", "| E1, E996, E50,"), "E996 is in the order"),
        ("an objective without a line", but(PLAN, goal, goal + ", Z7"), "names Z7"),
        ("the image of the day in a guide", plus("docs/guides/HOME_ASSISTANT.md", "The i29 runs image 14."), "in %s only" % STATUS),
        ("an order of work in a reference page", plus("docs/reference/STEERING_6.12.md", "## Next steps\n\n1. Do this."), "is an order of work"),
        ("a report with a date in its name", dict(pages, **{"docs/reference/AUDIT_2026-12-31.md": "x"}), "with a date in its name"),
        ("a page that the index forgets", dict(pages, **{"docs/guides/NEW.md": "x"}), "is not in docs/README.md"),
        ("an old page that does not say so", dict(pages, **{OLD + "ROADMAP.md": "# The plan\n\nThe current state is this page.\n"}), "says that it is past"),
        ("a panel that would stay empty", but(BOARD, "i29_health_ok{", "i29_ppa_lan_enabled{"), "i29_ppa_lan_enabled, which"),
        ("a page for the agents that grows", plus(NEXT, "\n" * 60), "it is one page"),
    ]
    bad = 0
    for what, tree, word in faults:
        seen = any(word in x for x in check(names, tree))
        print(("  ok    " if seen else "  FAIL  ") + what)
        bad += not seen
    return bad


def main():
    names, pages = load()
    found = check(names, pages)
    for x in found:
        print("  FAIL  " + x)
    if sys.argv[1:] == ["broken"]:
        found += [1] * broken(names, pages)
    print("documents: %d pages, %s" % (sum(f.endswith(".md") for f in pages), "%d FAIL" % len(found) if found else "ALL OK"))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
