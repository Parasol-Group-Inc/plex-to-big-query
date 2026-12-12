"""raw/<stem>/*.webm + cues/<stem>.json -> media/<stem>.mp4, .jpg, .en.vtt, .es.vtt and media/chapters.json"""
import json, subprocess, sys
from pathlib import Path
HERE = Path(__file__).parent
RAW, CUES, OUT = HERE / "raw", HERE / "cues", HERE / "media"
OUT.mkdir(exist_ok=True)

def ts(ms):
    ms = max(0, int(ms)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"

def shift(t, cuts):
    return t - sum(min(max(t - a, 0), b - a) for a, b in cuts)

def one(stem):
    c = json.loads((CUES / f"{stem}.json").read_text())
    src = next((RAW / stem).glob("*.webm"))
    cuts = [x for x in c.get("cuts", []) if x[1] > x[0]]
    dur = shift(c["duration_ms"], cuts)
    sel = "+".join(f"between(t,{a/1000:.3f},{b/1000:.3f})" for a, b in cuts)
    vf = "fps=12" + (f",select='not({sel})',setpts=N/12/TB" if sel else "")
    mp4 = OUT / f"{stem}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", vf, "-an", "-c:v", "libx264",
                    "-crf", "30", "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)], check=True)
    secs = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)],
                                capture_output=True, text=True).stdout.strip() or 0)
    cues = [{"t": shift(x["t"], cuts), "en": x["en"], "es": x["es"]} for x in c["cues"]]
    end = int(secs * 1000)
    for lang in ("en", "es"):
        lines = ["WEBVTT", ""]
        for i, x in enumerate(cues):
            e = cues[i + 1]["t"] if i + 1 < len(cues) else end
            lines += [f"{ts(x['t'])} --> {ts(e)}", x[lang], ""]
        (OUT / f"{stem}.{lang}.vtt").write_text("\n".join(lines))
    mid = cues[len(cues) // 2]["t"] / 1000 + 1.5 if cues else 1
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{min(mid, secs - 0.5):.2f}", "-i", str(mp4),
                    "-frames:v", "1", "-vf", "scale=960:-2", "-q:v", "5", str(OUT / f"{stem}.jpg")], check=True)
    print(f"{stem}: {c['duration_ms']/1000:.0f}s raw -> {secs:.0f}s, {len(cuts)} cuts, {mp4.stat().st_size//1024} KiB")
    return {"stem": stem, "duration_ms": end, "cues": cues}

if __name__ == "__main__":
    stems = sys.argv[1:] or sorted(p.stem for p in CUES.glob("pk-*.json"))
    meta = json.loads((OUT / "chapters.json").read_text()) if (OUT / "chapters.json").exists() else {}
    for s in stems:
        meta[s] = one(s)
    (OUT / "chapters.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
