#!/usr/bin/env python3
"""Whisper fallback: transcribe audio to timestamped transcript.txt.
Usage: python transcribe.py <audio> <out.txt> [model] [seconds_limit] [prompt]
Needs: pip install faster-whisper. Models are stored in models/ next to this script."""
import os, sys, time
os.environ.setdefault("HF_HOME", os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "hf_home"))
from faster_whisper import WhisperModel

HERE = os.path.dirname(os.path.abspath(__file__))
audio, out = sys.argv[1], sys.argv[2]
model_name = sys.argv[3] if len(sys.argv) > 3 else "small"
limit = float(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] != "0" else None
prompt = sys.argv[5] if len(sys.argv) > 5 else None


# A Hinglish sentence nudges Whisper to keep Hindi in Roman script. For better names and terms,
# pass your own prompt with words from the video's topic.
HINGLISH_PROMPT = ("Haan toh aaj hum kya dekhenge? So basically the first step is simple, "
                   "lekin dhyan se karna padega.")


def ts(s):
    s = int(s); return f"{s//3600}:{s%3600//60:02}:{s%60:02}" if s >= 3600 else f"{s//60:02}:{s%60:02}"


m = WhisperModel(model_name, device="cpu", compute_type="int8",
                 download_root=os.path.join(HERE, "models"), cpu_threads=os.cpu_count())
t0 = time.time()
clip = [0, limit] if limit else None
# Hindi+English (Hinglish): no forced language, re-detect per segment so Hindi isn't
# translated to English and English isn't forced into Devanagari.
segs, info = m.transcribe(audio, language=os.environ.get("WHISPER_LANG") or None, multilingual=not os.environ.get("WHISPER_LANG"), task="transcribe",
                          vad_filter=True, initial_prompt=prompt or HINGLISH_PROMPT,
                          clip_timestamps=clip or "0", beam_size=1, condition_on_previous_text=False)
with open(out, "w") as f:
    f.write(f"[transcript: whisper {model_name}]\n\n")
    last = 0
    for s in segs:
        f.write(f"[{ts(s.start)}] {s.text.strip()}\n")
        f.flush()
        last = s.end
el = time.time() - t0
print(f"audio {last:.0f}s in {el:.0f}s  -> realtime factor {el/max(last,1):.2f}")
