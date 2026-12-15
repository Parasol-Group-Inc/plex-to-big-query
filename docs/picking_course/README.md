# Picking tracker course

A bilingual (en / es) course for operating and maintaining the picking tracker (`deploy/picking_tracker/`):
16 lessons (part A on the floor, part B the code and its operation), a coverage review of the hub page
(https://claude.ai/artifact/CXF6aCCJk1SvDgwxSPzi3Z) and a 20-question final exam. Each lesson has narrated audio,
screen recordings of the real app on Plex TEST with captions, key points, code excerpts with current line numbers,
5 quiz questions, hands-on tasks and a teach-back. Progress is kept in the viewer's browser.

| File | What it is |
|---|---|
| `lessons_a.py`, `lessons_b.py` | All the content: lessons, coverage table, exam, video titles. Edit these. |
| `index.html` | The page; reads `course.json`. A JS port of `tracker.suggest` drives the rule simulator (lesson A3). |
| `record.py` | Records the videos with Playwright against a LOCAL app on Plex TEST (file store, Plex writes off). |
| `process.py` | webm → mp4 (dead waits cut, captions shifted), poster jpg, en/es VTT, `chapters.json`. |
| `build.py` | Code excerpts from the repo, narration mp3s (macOS `say` + `lame`), `dist/`. |

## When the app changes

Change the lesson in the same PR as the code (CLAUDE.md, picking tracker section). A code excerpt is found by its
`find` string: if the string disappears the build stops and names it. If the JS simulator's rule changes, change
`suggest()` in `index.html` too and re-run the comparison in the PR (300 random cases matched on 2026-12-11).

## Rebuild

1. Run the app locally on Plex TEST (`PICK_STORE=file`, `PICK_PLEX_WRITES=0`, port 8090; recipe in
   docs/PICKING_TRACKER.md, "Testing it locally"), with creator `creator@parasolgroupinc.com` bootstrapped.
2. `record.py [scene ...]` (seeds 5 picks once into `state.json`), then `process.py` → `media/`.
3. `python docs/picking_course/build.py --media docs/picking_course/media`
4. Publish `dist/` as files (artifacts `publish_files`, patch mode; split calls under 64 MiB). The live course:
   https://claude.ai/artifact/BZ1UcuYP8R2bw8JNhxSqzf (copy dist/ to a folder the session can read first).
