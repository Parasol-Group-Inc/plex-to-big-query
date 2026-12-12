#!/usr/bin/env python3
"""Build the picking-app course page: dist/ = index.html + course.json + audio/ + media/.

    python docs/picking_course/build.py --media <folder with pk-*.mp4/.jpg/.vtt and chapters.json>

- Lessons come from lessons_a.py / lessons_b.py (bilingual). Code excerpts are read from the repo NOW, by a search
  string, so the line numbers shown are the current ones; a search string that no longer matches stops the build.
- Narration is read by macOS `say` (Samantha en, Paulina es) and encoded with lame (mono, 32 kbps). An mp3 is
  remade only when its text changed (audio/.hashes.json).
- Videos are recorded by docs/picking_course/record.py against a local app on Plex TEST (see README.md).
Then publish dist/ with the artifacts publish_files tool (README.md, "Publish").
"""
import argparse, hashlib, json, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from lessons_a import A  # noqa: E402
from lessons_b import B, C1, COVERAGE, EXAM, VTITLES  # noqa: E402

VOICE = {"en": ("Samantha", 185), "es": ("Paulina", 175)}


def excerpt(c):
    path = ROOT / c["file"]
    lines = path.read_text().splitlines()
    i = next((k for k, l in enumerate(lines) if c["find"] in l), None)
    if i is None:
        sys.exit(f"excerpt not found: {c['find']!r} in {c['file']} (update lessons)")
    j = i + c["n"]
    body = lines[i:j]
    while body and not body[-1].strip():
        body.pop()
    return {"file": c["file"], "line": i + 1, "end": i + len(body), "code": "\n".join(body), "note": c["note"]}


def mp3(text, lang, out, hashes):
    h = hashlib.sha256(f"{VOICE[lang]}|{text}".encode()).hexdigest()[:16]
    if out.exists() and hashes.get(out.name) == h:
        return
    voice, rate = VOICE[lang]
    with tempfile.TemporaryDirectory() as td:
        aiff = Path(td) / "a.aiff"
        subprocess.run(["say", "-v", voice, "-r", str(rate), "-o", str(aiff), text], check=True)
        subprocess.run(["lame", "--quiet", "-m", "m", "-b", "32", "--resample", "22.05", str(aiff), str(out)], check=True)
    hashes[out.name] = h


def secs(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return round(float(r.stdout.strip() or 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--media", required=True, help="folder with the recorded pk-*.mp4 and chapters.json")
    ap.add_argument("--out", default=str(HERE / "dist"))
    ap.add_argument("--no-audio", action="store_true")
    a = ap.parse_args()
    out, media = Path(a.out), Path(a.media)
    (out / "audio").mkdir(parents=True, exist_ok=True)
    (out / "media").mkdir(exist_ok=True)
    hp = out / "audio" / ".hashes.json"
    hashes = json.loads(hp.read_text()) if hp.exists() else {}

    chapters = json.loads((media / "chapters.json").read_text())
    lessons = A + B + [C1]
    for L in lessons:
        L["code"] = [excerpt(c) for c in L.get("code", [])]
        L["audio"] = {}
        L["vtitles"] = {v: VTITLES[v] for v in L["videos"]}
        for v in L["videos"]:
            if v not in chapters:
                sys.exit(f"{L['id']}: video {v} not recorded")
            for ext in (".mp4", ".jpg", ".en.vtt", ".es.vtt"):
                src = media / f"{v}{ext}"
                if not (out / "media" / src.name).exists() or src.stat().st_mtime > (out / "media" / src.name).stat().st_mtime:
                    shutil.copy2(src, out / "media" / src.name)
        if not a.no_audio:
            for lang in ("en", "es"):
                f = out / "audio" / f"{L['id']}.{lang}.mp3"
                mp3(L["title"][lang] + ". " + L["narration"][lang], lang, f, hashes)
                L["audio"][lang] = secs(f)
            print(L["id"], L["audio"], flush=True)
    if not a.no_audio:
        for lang in ("en", "es"):
            parts = [out / "audio" / f"{L['id']}.{lang}.mp3" for L in lessons]
            lst = out / "audio" / f"_{lang}.txt"
            lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                            str(out / "audio" / f"course.{lang}.mp3")], check=True, cwd=out / "audio")
            lst.unlink()
    hp.write_text(json.dumps(hashes, indent=1))

    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    data = {
        "built": sha, "lessons": lessons, "exam": EXAM,
        "coverage": [{"step": s, "hub": h, "course": c, "v": v} for s, h, c, v in COVERAGE],
        "videos": {k: {"duration_ms": v["duration_ms"], "cues": v["cues"]} for k, v in chapters.items()},
        "course_audio": {lang: secs(out / "audio" / f"course.{lang}.mp3") for lang in ("en", "es")
                         if (out / "audio" / f"course.{lang}.mp3").exists()},
    }
    (out / "course.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    shutil.copy2(HERE / "index.html", out / "index.html")
    total = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"built {out} ({total / 1048576:.1f} MiB), {len(lessons)} lessons, {sum(len(L['quiz']) for L in lessons)} quiz questions, "
          f"{len(EXAM)} exam questions, commit {sha}")


if __name__ == "__main__":
    main()
