# YouTube context-aware transcripts

Turn a YouTube video into notes that include **what was on the screen**, not only what was said.

A normal transcript gives you "as you can see here, this number is the problem". It does not tell you which number. This setup gives Claude the captions and a set of frames from the video, so the notes can say what "this" is. It also uses the screen to correct mistakes in the captions.

## What the screen fixes

Real mistakes from YouTube's captions and from local speech-to-text, in market videos I have run through it:

| Automatic text | What was meant |
|---|---|
| 22 225 | 25,225 |
| 26 900 | 25,900 |
| 255 50 | 25,550 |

Each one looks believable. Without the screen, you would not know it was wrong.

## Examples

I use this mostly on market shows, because they are full of charts and numbers. The method works the same for a lecture, a product demo or a coding video.

- [A live show with charts and a spreadsheet](examples/market-show-chart-heavy.md): numbers the captions got wrong
- [A talk with slides](examples/slides-with-claims.md): which claims the screen supports, and which it does not

## How it works

```
YouTube link ─> ytgrab.py ─┬─> captions (by a person > automatic > local Whisper)
                           └─> frames ─> 2x2 sheets
                                             │
              Claude, following skill/SKILL.md ─> notes, corrections, unverified claims
```

**Four frames in one image.** Reading frames is the expensive part. Putting four in one image lets Claude see about four times as much of the video for a similar cost. The text is still readable at 720p.

**Screen beats captions** for numbers, names and spelling.

**Three kinds of fact stay apart:** what the speaker said, what the screen shows, and what was checked elsewhere.

## Set up

You need Python 3, `yt-dlp` and `ffmpeg`. YouTube also needs `deno`, which `yt-dlp` uses to read some videos. On a Mac:

```sh
brew install yt-dlp ffmpeg deno
git clone https://github.com/saga-of-thakar/youtube-context-transcripts
cd youtube-context-transcripts
python3 ytgrab.py "https://www.youtube.com/watch?v=..." --frames 24
```

To use it from Claude Code, copy `skill/` to `~/.claude/skills/youtube-context-transcript/` and replace `TOOL` with this folder. Then paste a link and ask for notes.

For videos with no captions: `python3 -m venv venv && venv/bin/pip install faster-whisper`

## Tests

```sh
python3 -m unittest discover -s tests    # needs ffmpeg, no internet
```

They cover caption parsing, paragraph grouping, frame sampling and the 2x2 sheets. They do not check the notes Claude writes.

## Limits

- Frames are evenly spaced, so a slide shown for a few seconds can be missed. Raise `--frames` for fast videos.
- Pure Hindi is weak with the small Whisper model. YouTube's own Hindi captions do better.
- YouTube limits how often you can ask for captions.
- Claude can still misread a small number. Check anything important against the video.

## Respect the creator

The tool saves captions and frames on your own machine, and deletes the video and audio files after use. Keep full transcripts private unless the creator agrees. The examples here are short notes in my own words, with links to the originals. Check YouTube's terms for your own use.

I am an operator, not a career developer. Claude Code wrote the code. I set the method, use it often, and correct it when the notes are wrong.

MIT licence, for the code in this repo.
