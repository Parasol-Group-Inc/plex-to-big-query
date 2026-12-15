# Picking Tracker App Hub page (since 2026-12-03)

One Claude artifact holds the whole picking audit: Jennilyn's questions, the findings, the video
walkthroughs with a full player, the flagged items and a knowledge base (what the app is, its
rules, its exceptions). Before 12-03 this was two artifacts (a Claude Doc plus a separate player
page) that had to be kept in step by hand. Now everything lives in this folder, in git, and one
build makes the page.

**Live page:** https://claude.ai/artifact/CXF6aCCJk1SvDgwxSPzi3Z (private; share it from its Share
menu). Each tab has its own link, e.g. `#questions`, `#findings`, `#videos`, `#flagged`, `#changes`, `#guide`,
`#rules`, `#exceptions`, `#blend`; `#creator`, `#tablet`, `#guards` open the Videos tab on that recording.

## What is where

| File | Holds |
|---|---|
| `tabs/01_questions.md` … `05_change_requests.md` | The meeting tabs (pills on the left) |
| `tabs/11_guide_what_it_is.md` … `14_guide_blend.md` | The knowledge base (pills on the right) |
| `videos.json` | Each recording: id, file, title, the steps listed beside the player |
| `videos/*.mp4` | The recordings (from the 12-03 GIFs, 8 frames a second) |
| `template.html` | Layout, styles, the player and the tab script |
| `build.py` | Turns the above into `build/index.html` (gitignored) |

The first line of each tab file names it: `<!-- tab: <id> | <pill label> | meeting|knowledge -->`.
Tabs sort by file name. `- [ ]` / `- [x]` make tick boxes (each viewer's ticks stay in their own
browser); a line indented under one becomes its note. `<!-- player -->` places the video player.

## Change something

1. Edit the markdown (or `videos.json`, or add an mp4 to `videos/`) in the `ptbq-picking-tracker` folder.
2. Build: `uv run --no-project --with markdown python docs/picking_audit_site/build.py`.
3. Publish (Claude does this with its Artifact tool): the built `index.html` to the URL above, with
   each video as a supporting file of the same name. A publish from another conversation passes the
   URL as `url`. Copy `build/` into Claude's scratchpad first; the tool reads files only from the
   working directory or the scratchpad.
4. Commit the source with the change, PR from `dev-picking-tracker`.

Facts on the page come from `docs/PICKING_AUDIT_2026-12-02.md` (the full write-up),
`docs/PICKING_TRACKER.md` (the app) and `deploy/picking_tracker/tracker.py` (the rules). When a rule
or a decision changes, change it there first, then here.

## New recordings

Record with Claude in Chrome's GIF recorder at tablet size (1194×834), then convert:
`ffmpeg -i in.gif -movflags faststart -pix_fmt yuv420p -c:v libx264 -crf 20 -vf "fps=8,scale=trunc(iw/2)*2:trunc(ih/2)*2" videos/<id>.mp4`,
add it to `videos.json` with its steps, build and publish. The player's frame step assumes 8 frames a second.
