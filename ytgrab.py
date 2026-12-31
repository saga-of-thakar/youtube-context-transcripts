#!/usr/bin/env python3
"""Fetch a YouTube video's metadata, captions and sampled frames for Claude to read.

Usage: python3 ytgrab.py <url> [--frames N] [--whisper] [--out DIR]
  --frames N  default 30, 0 = transcript only
  --whisper   skip YouTube captions, transcribe audio (Hindi+English)
  --out DIR   default: videos/ next to this script
Needs yt-dlp and ffmpeg, on PATH or in bin/ next to this script.
Output: <out>/<id>/  ->  meta.md, transcript.txt, frames/*.jpg, sheets/*.jpg (2x2 tiles)
"""
import json, os, shutil, subprocess, sys, glob, re

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "bin")
WHISPER_MODEL = "small"  # use "base" for ~3x faster, lower Hindi accuracy
ENV = dict(os.environ, PATH=BIN + os.pathsep + os.environ["PATH"])


def run(cmd, **kw):
    return subprocess.run(cmd, env=ENV, check=True, **kw)


def ts(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02}:{s:02}" if h else f"{m:02}:{s:02}"


def parse_json3(path):
    """Return [(start_sec, text)] with rolling-caption duplicates removed."""
    data = json.load(open(path))
    out = []
    for ev in data.get("events", []):
        segs = ev.get("segs")
        if not segs:
            continue
        text = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
        if text:
            out.append((ev.get("tStartMs", 0) / 1000, text))
    return out


def parse_vtt(path):
    out, seen = [], set()
    for b in open(path).read().split("\n\n"):
        m = re.search(r"(\d\d):(\d\d):(\d\d)\.\d+ -->", b)
        if not m:
            continue
        t = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
        for l in b.split("\n")[1:]:
            l = re.sub(r"<[^>]+>", "", l).strip()
            if l and l not in seen:
                seen.add(l)
                out.append((t, l))
    return out


def group(lines, every=30):
    """Merge caption fragments into ~30s paragraphs."""
    paras, cur, start = [], [], None
    for t, txt in lines:
        if start is None:
            start = t
        cur.append(txt)
        if t - start >= every and re.search(r"[.?!]$", txt) or t - start >= every * 2:
            paras.append((start, " ".join(cur)))
            cur, start = [], None
    if cur:
        paras.append((start, " ".join(cur)))
    return paras


def sample_frames(vpath, fdir, dur, nframes):
    """Evenly spaced frames, named by time: 00754_12-34.jpg"""
    os.makedirs(fdir, exist_ok=True)
    step = max(dur / nframes, 2)
    for i in range(nframes):
        t = i * step + step / 2
        if t >= dur:
            break
        run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", str(t), "-i", vpath, "-frames:v", "1",
             "-vf", "scale=1280:-2", "-q:v", "4", os.path.join(fdir, f"{int(t):05d}_{ts(t).replace(':', '-')}.jpg")])


def contact_sheets(fdir, sdir):
    """2x2 tiles (reading order TL, TR, BL, BR); the file name lists the 4 timestamps."""
    os.makedirs(sdir, exist_ok=True)
    fs = sorted(glob.glob(os.path.join(fdir, "*.jpg")))
    for i in range(0, len(fs), 4):
        g = fs[i:i + 4]
        stamps = "_".join(os.path.basename(f).split("_", 1)[1][:-4] for f in g)
        g += [g[-1]] * (4 - len(g))
        inputs = sum([["-i", f] for f in g], [])
        flt = "".join(f"[{k}]scale=960:-2[v{k}];" for k in range(4))
        flt += "[v0][v1][v2][v3]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0"
        run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *inputs, "-filter_complex", flt, "-q:v", "4",
             os.path.join(sdir, f"sheet{i // 4:02d}__{stamps}.jpg")])


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    url = args[0]
    force_whisper = "--whisper" in args
    nframes = int(args[args.index("--frames") + 1]) if "--frames" in args else 30

    root = os.path.expanduser(args[args.index("--out") + 1]) if "--out" in args else os.path.join(HERE, "videos")
    for tool in ("yt-dlp", "ffmpeg"):
        if not shutil.which(tool, path=ENV["PATH"]):
            sys.exit(f"{tool} not found. Install it (brew install {tool}) or put it in {BIN}")

    info = json.loads(run(["yt-dlp", "-J", "--no-warnings", url], capture_output=True, text=True).stdout)
    vid = info["id"]
    out = os.path.join(root, vid)
    os.makedirs(out, exist_ok=True)

    # metadata
    with open(os.path.join(out, "meta.md"), "w") as f:
        f.write(f"# {info.get('title')}\n\nChannel: {info.get('channel')}  \nURL: {info.get('webpage_url')}  \n"
                f"Duration: {ts(info.get('duration') or 0)}  \nUploaded: {info.get('upload_date')}\n\n")
        if info.get("chapters"):
            f.write("## Chapters\n")
            for c in info["chapters"]:
                f.write(f"- {ts(c['start_time'])} {c['title']}\n")
            f.write("\n")
        f.write("## Description\n" + (info.get("description") or "") + "\n")

    # captions: prefer manual, then YouTube auto (original-language track), then Whisper
    subs, autos = info.get("subtitles") or {}, info.get("automatic_captions") or {}
    manual = sorted([k for k in subs if k.split("-")[0] in ("en", "hi")], key=lambda k: not k.startswith((info.get("language") or "en")[:2]))
    order = ("hi-orig", "hi", "en-orig", "en") if (info.get("language") or "").startswith("hi") else ("en-orig", "hi-orig", "en", "hi")
    auto = [k for k in order if k in autos]
    lines, source = [], "none"
    for kind, langs in (() if force_whisper else (("manual", manual[:1]), ("auto-generated", auto[:1]))):
        for lang in langs:
            for fmt in ("json3", "vtt"):
                for f in glob.glob(os.path.join(out, "cap*")):
                    os.remove(f)
                r = subprocess.run(["yt-dlp", "--skip-download", "--no-warnings", "-q",
                                    "--write-subs" if kind == "manual" else "--write-auto-subs",
                                    "--sub-langs", lang, "--sub-format", fmt, "-o", os.path.join(out, "cap"), url],
                                   env=ENV)
                files = glob.glob(os.path.join(out, "cap*." + fmt))
                if r.returncode == 0 and files:
                    lines = parse_json3(files[0]) if fmt == "json3" else parse_vtt(files[0])
                    if lines:
                        source = f"{kind} ({lang})"
                        break
            if lines:
                break
        if lines:
            break
    if lines:
        with open(os.path.join(out, "transcript.txt"), "w") as f:
            f.write(f"[captions: {source}]\n\n")
            for t, txt in group(lines):
                f.write(f"[{ts(t)}] {txt}\n\n")
    else:
        source = "whisper"
        print("No captions (missing or rate-limited) - transcribing with Whisper (Hindi+English), this is slow...")
        apath = os.path.join(out, "audio.m4a")
        run(["yt-dlp", "-q", "--no-warnings", "-f", "bestaudio[ext=m4a]/bestaudio", "-o", apath, url])
        venv_py = os.path.join(HERE, "venv", "bin", "python")
        run([venv_py if os.path.exists(venv_py) else sys.executable, os.path.join(HERE, "transcribe.py"),
             apath, os.path.join(out, "transcript.txt"), WHISPER_MODEL])
        os.remove(apath)

    # frames: 720p so on-screen text/numbers are readable, evenly sampled
    if nframes:
        vpath = os.path.join(out, "video.mp4")
        if not os.path.exists(vpath):
            run(["yt-dlp", "-q", "--no-warnings", "-f", "bestvideo[height<=720][ext=mp4]/best[height<=720]",
                 "-o", vpath, url])
        fdir = os.path.join(out, "frames")
        sample_frames(vpath, fdir, info.get("duration") or 60, nframes)
        os.remove(vpath)
        contact_sheets(fdir, os.path.join(out, "sheets"))

    print(f"OK {out}  captions={source}  title={info.get('title')!r}")


if __name__ == "__main__":
    main()
