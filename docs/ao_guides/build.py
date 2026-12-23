#!/usr/bin/env python3
"""Build the two A&O guide pages (Claude artifacts) from this folder (since 2026-12-23). README.md says how to publish.

    uv run --no-project --with markdown python docs/ao_guides/build.py

walkthrough.md  for Jennilyn, plain words          study.md  for whoever runs it: flow, code, deploy, checks
First line: <!-- page: <id> | <title> -->. "## " headings become the section links. <!-- lead --> marks the intro line,
<!-- strip --> the drawing. <!-- code: <path> | <text on the first line> | <lines> --> pulls code from the repo, so an
excerpt can't go stale: the build stops when the text is gone. "- [ ]" makes a tick box.
Writes build/<id>/index.html (gitignored) with the pictures it uses next to it.
"""
import datetime as dt
import html
import re
import shutil
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SEARCH = {
    "walkthrough": "Plain-language walkthrough of the A&O machine data connection: what the machines send, a tour of the "
                   "test settings page with screenshots, the open questions, and where the numbers land. A how-to guide.",
    "study": "Study guide for running the A&O machine data endpoint: message flow, code tour, changing and undoing "
             "settings, deploying, made-up data, checks and known limits, with self-check questions. A runbook.",
}
# Made-up machine "SIM Bottling Line 2", 2026-12-14, from sandbox.ao_status_periods: (minutes after 6:00, status)
PERIODS = [(0, "Running"), (26, "Down"), (52, "Running"), (80, "Idle"), (110, None)]


def strip():
    end = PERIODS[-1][0]
    colour = {"Running": "var(--run)", "Down": "var(--down)", "Idle": "var(--idle)"}
    changes = [m for m, s in PERIODS[:-1]]
    ticks = "".join(f'<i class="c" style="left:{m / end * 100:.1f}%"></i>' for m in changes)
    ticks += "".join(f'<i style="left:{m / end * 100:.1f}%"></i>' for m in range(15, end, 15)
                     if all(abs(m - c) > 3 for c in changes))
    bars = "".join(f'<b style="left:{a / end * 100:.2f}%;width:{(b - a) / end * 100:.2f}%;background:{colour[s]}">'
                   f"{s}<br>{b - a} min</b>" for (a, s), (b, _) in zip(PERIODS, PERIODS[1:]))
    hours = "".join(f'<span style="left:{h * 60 / end * 100:.1f}%">{6 + h}:00</span>' for h in range(2))
    return (f'<div class="strip"><p>What A&amp;O sends: a message at each change (solid) and every 15 minutes (hollow)</p>'
            f'<div class="ticks">{ticks}</div><p>What we rebuild: how long each status lasted</p>'
            f'<div class="bars" style="margin-top:0">{bars}</div><div class="hrs">{hours}</div>'
            f"<small>Made-up machine SIM Bottling Line 2, morning of December 14.</small></div>")


def code_block(text):
    return f'<div class="code"><pre><code>{html.escape(text)}</code></pre><button class="copy" type="button">Copy</button></div>'


def excerpt(m):
    path, find, n = (x.strip() for x in m.group(1).rsplit("|", 2))
    lines = (REPO / path).read_text(encoding="utf-8").splitlines()
    at = next((i for i, x in enumerate(lines) if find in x), None)
    if at is None:
        raise SystemExit(f"code excerpt not found: {find!r} in {path}")
    part = lines[at:at + int(n)]
    pad = min(len(x) - len(x.lstrip()) for x in part if x.strip())
    return f'<p class="src">{html.escape(path)}, line {at + 1}</p>\n' + code_block("\n".join(x[pad:] for x in part))


def table(m):
    cols = m.group(0).count("<th")
    heads = re.findall(r"<th[^>]*>(.*?)</th>", m.group(0), re.S)
    if cols > 4:
        return f'<div class="scroll">{m.group(0)}</div>'

    def row(r):
        it = iter(heads)
        return re.sub(r"<td", lambda _: f'<td data-l="{html.escape(re.sub("<.*?>", "", next(it)))}"', r.group(0))
    return re.sub(r"<tr>.*?</tr>", row, m.group(0), flags=re.S).replace("<table>", '<table class="stack">')


def build(src):
    text = src.read_text(encoding="utf-8")
    page, title = re.match(r"<!-- page: (\S+) \| (.+?) -->\n", text).groups()
    text = text.split("\n", 1)[1]
    text = re.sub(r"<!-- code: (.+?) -->", excerpt, text)
    text = re.sub(r"<details>", '<details markdown="1">', text)
    body = markdown.markdown(text, extensions=["tables", "sane_lists", "fenced_code", "md_in_html"])
    body = re.sub(r'<pre><code(?: class="[^"]*")?>((?:(?!</code></pre>).)*)</code></pre>(?!<button)',
                  lambda m: code_block(html.unescape(m.group(1)).rstrip()), body, flags=re.S)
    body = re.sub(r"<table>.*?</table>", table, body, flags=re.S)
    n = iter(range(1, 999))
    body = re.sub(r"<li>\s*(?:<p>)?\[ \]\s*(.*?)(?:</p>)?\s*</li>", lambda m: (
        lambda i: f'<li class="task"><input type="checkbox" id="ao-{page}-{i}"><label for="ao-{page}-{i}">{m.group(1)}</label></li>'
    )(next(n)), body, flags=re.S)
    nav = []

    def head(m):
        ident = re.sub(r"[^a-z0-9]+", "-", re.sub(r"<.*?>|&amp;", "", m.group(1)).lower()).strip("-")
        nav.append(f'<a href="#{ident}">{m.group(1)}</a>')
        return f'<h2 id="{ident}">{m.group(1)}</h2>'
    body = re.sub(r"<h2>(.*?)</h2>", head, body)
    top, _, rest = body.partition("<!-- strip -->")
    top = re.sub(r"<!-- lead -->\s*<p>", '<p class="lead">', top)
    out = HERE / "build" / page
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for rel in set(re.findall(r'src="(img/[^"]+)"', rest)):
        (out / "img").mkdir(exist_ok=True)
        shutil.copy2(HERE / rel, out / rel)
    html_out = (HERE / "template.html").read_text(encoding="utf-8")
    for k, v in {"TITLE": html.escape(title), "SEARCH": html.escape(SEARCH[page]), "PAGE": page, "NAV": "".join(nav),
                 "HEAD": top + strip(), "BODY": rest, "ASOF": dt.date.today().isoformat()}.items():
        html_out = html_out.replace("{{" + k + "}}", v)
    (out / "index.html").write_text(html_out, encoding="utf-8")
    print(f"built {out / 'index.html'} ({len(nav)} sections)")


if __name__ == "__main__":
    for name in ("walkthrough.md", "study.md"):
        build(HERE / name)
