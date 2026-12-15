#!/usr/bin/env python3
"""Scope check: keep another company's people, apps and systems out of this repo.

Parasol Group serves several companies (Vox Nutrition, PCS, Kaya, QSM, ODF, Ship Central,
SC Logistics). On 2026-12-15 the PCS costing docs were found to hold Vox picking-app
requirements and to name a Vox employee as a PCS decision owner: a session had filed
material from a meeting that covered both companies. This check blocks a commit that ADDS
a line naming something listed as another company's in `.scope.json`.

    python3 scripts/scope_check.py            # staged changes (the pre-commit hook)
    python3 scripts/scope_check.py --all      # every tracked file (an audit)

A line that is about the other company on purpose passes if it carries the allow marker
(default "[other company]"), e.g. "Diego (Vox) [other company]: not a PCS owner".
Paths in `allow_paths` (globs) are skipped. To commit anyway, set
SCOPE_OVERRIDE="<why>" for that one commit; the reason is printed.

The company roster is ~/.claude/company-roster.md (who works where, which system is
whose). Update it and `.scope.json` together.
"""
import fnmatch
import json
import os
import re
import subprocess
import sys

ROOT = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip() or "."
CONFIG = os.path.join(ROOT, ".scope.json")


def load():
    if not os.path.exists(CONFIG):
        return None
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    rules = []
    for t in cfg.get("foreign_terms", []):
        pat = t.get("pattern") or r"\b" + re.escape(t["term"]) + r"\b"
        rules.append((re.compile(pat, 0 if t.get("case_sensitive") else re.I), t.get("label") or t.get("term") or t["pattern"],
                      t.get("belongs_to", "another company")))
    return cfg, rules


def skipped(path, cfg):
    if path in (".scope.json", "scripts/scope_check.py"):
        return True
    return any(fnmatch.fnmatch(path, g) for g in cfg.get("allow_paths", []))


def staged_lines():
    out = subprocess.run(["git", "diff", "--cached", "-U0", "--no-color", "--diff-filter=ACMR"],
                         capture_output=True, text=True, cwd=ROOT, errors="replace").stdout
    path, n = None, 0
    for line in out.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            n = int(m.group(1)) if m else 0
        elif line.startswith("+") and path:
            yield path, n, line[1:]
            n += 1


def all_lines():
    files = subprocess.run(["git", "ls-files"], capture_output=True, text=True, cwd=ROOT).stdout.splitlines()
    for path in files:
        try:
            with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    yield path, i, line.rstrip("\n")
        except (UnicodeDecodeError, OSError):
            continue


def main():
    loaded = load()
    if not loaded:
        return 0
    cfg, rules = loaded
    marker = cfg.get("allow_marker", "[other company]")
    hits = []
    for path, n, text in (all_lines() if "--all" in sys.argv else staged_lines()):
        if skipped(path, cfg) or marker in text:
            continue
        for rx, term, owner in rules:
            if rx.search(text):
                hits.append((path, n, term, owner, text.strip()[:140]))
    if not hits:
        return 0
    print(f"scope check: this repo serves {cfg.get('company', '?')}. These lines name another company's people or systems:",
          file=sys.stderr)
    for path, n, term, owner, text in hits:
        print(f"  {path}:{n}  '{term}' belongs to {owner}:  {text}", file=sys.stderr)
    print(f"Fix: take it out, or if it is about the other company on purpose, add {marker} to the line.\n"
          "Who works where: ~/.claude/company-roster.md.", file=sys.stderr)
    if "--all" in sys.argv:
        return 1
    reason = os.environ.get("SCOPE_OVERRIDE", "").strip()
    if reason:
        print(f"SCOPE_OVERRIDE set ({reason}): committing anyway.", file=sys.stderr)
        return 0
    print('To commit anyway (the user asked for it): SCOPE_OVERRIDE="<why>" git commit ...', file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
