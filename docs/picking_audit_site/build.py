#!/usr/bin/env python3
"""Build the Picking Tracker App Hub page (one Claude artifact) from this folder (since 2026-12-03).

    uv run --no-project --with markdown python docs/picking_audit_site/build.py

Source of truth, all in git:
  tabs/NN_name.md   one tab each; the first line names it: <!-- tab: <id> | <pill label> | meeting|knowledge -->
                    tabs are ordered by file name; meeting pills sit left, knowledge-base pills right.
                    "- [ ]" / "- [x]" become tick boxes (kept per viewer in the browser);
                    an indented line under a tick-box item becomes its note. <!-- player --> places the player.
  videos.json       the recordings: id (also a #link), file in videos/, title, the steps shown beside it
  videos/*.mp4      the recordings (8 frames a second; the player starts at 0.5x)
  template.html     page layout, styles and script

Writes build/index.html (gitignored) and copies the videos next to it. Publish: README.md.
"""
import datetime as dt
import html
import json
import re
import shutil
import subprocess
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
OUT = HERE / "build"
HEAD = re.compile(r"<!--\s*tab:\s*([a-z0-9-]+)\s*\|\s*([^|]+?)\s*\|\s*(meeting|knowledge)\s*-->")


def tasks(body: str, tab: str) -> str:
    """<li>[ ] text\\nnote</li> -> a tick box with the text and its note."""
    n = 0

    def one(m):
        nonlocal n
        n += 1
        done, inner = m.group(1).lower() == "x", m.group(2).strip()
        first, _, rest = inner.partition("\n")
        note = f'<div class="tasknote">{rest.strip()}</div>' if rest.strip() else ""
        key = f"{tab}-{n}"
        return (f'<li class="task{" done" if done else ""}"><input type="checkbox" data-key="{key}" '
                f'aria-label="Done"{" checked" if done else ""}><div>{first}{note}</div></li>')
    return re.sub(r"<li>\s*\[([ xX])\]\s*(.*?)</li>", one, body, flags=re.S)


def build() -> Path:
    md = markdown.Markdown(extensions=["tables", "sane_lists"])
    sections, nav = [], {"meeting": [], "knowledge": []}
    for f in sorted((HERE / "tabs").glob("*.md")):
        text = f.read_text()
        m = HEAD.search(text.splitlines()[0])
        if not m:
            raise SystemExit(f"{f.name}: first line must be <!-- tab: id | label | meeting|knowledge -->")
        tab, label, group = m.groups()
        body = md.reset().convert(text)
        body = tasks(body, tab)
        body = re.sub(r"<table>", '<div class="tablewrap"><table>', body).replace("</table>", "</table></div>")
        body = body.replace("<!-- player -->", '<div data-player></div>')
        sections.append(f'<section class="tab" id="{tab}" aria-label="{html.escape(label)}">\n{body}\n</section>')
        nav[group].append(f'<a href="#{tab}">{html.escape(label)}</a>')

    videos = json.loads((HERE / "videos.json").read_text())
    for v in videos:
        if not (HERE / "videos" / v["file"]).exists():
            raise SystemExit(f"videos.json names {v['file']}, which is not in videos/")
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE, capture_output=True,
                                text=True, check=True).stdout.strip()
    except Exception:
        commit = "unknown"
    page = (HERE / "template.html").read_text()
    for k, val in {"{{NAV_MEETING}}": "".join(nav["meeting"]), "{{NAV_KB}}": "".join(nav["knowledge"]),
                   "{{SECTIONS}}": "\n".join(sections), "{{VIDEOS_JSON}}": json.dumps(videos, ensure_ascii=False),
                   "{{ASOF}}": dt.date.today().strftime("%Y-%m-%d"), "{{COMMIT}}": commit}.items():
        page = page.replace(k, val)
    if "{{" in page:
        raise SystemExit("template placeholder left unfilled: " + re.search(r"\{\{\w+\}\}", page).group(0))
    OUT.mkdir(exist_ok=True)
    (OUT / "index.html").write_text(page)
    for v in videos:
        shutil.copy2(HERE / "videos" / v["file"], OUT / v["file"])
    print(f"built {OUT / 'index.html'}: {len(sections)} tabs, {len(videos)} videos ({len(page) // 1024} KB)")
    return OUT


if __name__ == "__main__":
    build()
