# A&O guides (since 2026-12-23)

Two Claude artifact pages built from markdown in this folder:

| Page | For | Source | Live |
|---|---|---|---|
| A&O walkthrough | Jennilyn, plain words | `walkthrough.md` | https://claude.ai/artifact/D3qoYxBrypwSW8vsKAEgjb |
| A&O study guide | Whoever runs the endpoint | `study.md` | https://claude.ai/artifact/8BoKbx3BSzU1Dr6PRWmwse |

**Change something:** edit the markdown, then
`uv run --no-project --with markdown python docs/ao_guides/build.py`, and republish `build/<page>/` (index.html plus
`img/`) to the same artifact with `publish_files`. Never edit the published page. Code excerpts in the study guide are
pulled from the repo; the build stops if the code they point at is gone.

**When the endpoint, a setting or an answer from Conperio changes, update both pages in the same PR.**

Pictures in `img/` come from a local copy (`AO_STORE=file`) fed by `scripts/ao_fake_sender.py`; the address and
storage labels were replaced to read like the test copy.
