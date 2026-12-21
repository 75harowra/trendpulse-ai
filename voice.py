
import os
import json
import asyncio
import shutil
import subprocess
import tempfile
from pathlib import Path

import edge_tts

VERSION = "3.1 Cinematic Sync"
MODE = os.getenv("UPLOAD_MODE", "long").strip()

VOICE = "en-US-GuyNeural"
RATE = "+5%" if MODE == "short" else "-5%"
PITCH = "-8Hz"
MAX_RETRIES = 3

AUDIO = Path("audio")
SUBTITLES = Path("subtitles")

AUDIO.mkdir(exist_ok=True)
SUBTITLES.mkdir(exist_ok=True)


def ffmpeg(*args):
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error"]
        + list(args),
        check=True,
        timeout=300
    )


def duration(path):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1",
        str(path)
    ], timeout=30))


def timestamp(seconds):
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


async def generate_scene(text, target):

    for attempt in range(1, MAX_RETRIES + 1):

        words = []
        target.unlink(missing_ok=True)

        try:
            communicate = edge_tts.Communicate(
                text=text,
                voice=VOICE,
                rate=RATE,
                pitch=PITCH,
                boundary="WordBoundary"
            )

            async with asyncio.timeout(120):

                with target.open("wb") as file:

                    async for chunk in communicate.stream():

                        if chunk["type"] == "audio":
                            file.write(chunk["data"])

                        elif chunk["type"] == "WordBoundary":

                            start = chunk["offset"] / 10000000

                            end = start + (
                                chunk["duration"] / 10000000
                            )

                            words.append({
                                "text": chunk["text"],
                                "start": start,
                                "end": end
                            })

            if target.stat().st_size < 1024:
                raise RuntimeError("Incomplete audio")

            if not words:
                raise RuntimeError("Missing word timing")

            if duration(target) <= 0:
                raise RuntimeError("Invalid audio")

            return words

        except Exception as error:

            print(
                "Voice error:",
                attempt,
                str(error),
                flush=True
            )

            target.unlink(missing_ok=True)

            if attempt < MAX_RETRIES:
                await asyncio.sleep(attempt * 5)

    raise RuntimeError(
        "Voice generation failed: " + target.name
    )


def make_captions(words, offset, limit):

    captions = []
    group = []
    maximum = 7 if MODE == "short" else 10

    def flush():

        if not group:
            return

        start = min(
            limit,
            offset + group[0]["start"]
        )

        end = min(
            limit,
            offset + group[-1]["end"]
        )

        if end > start:

            captions.append({
                "start": start,
                "end": end,
                "text": " ".join(
                    w["text"] for w in group
                )
            })

        group.clear()

    for word in words:

        if group and (
            len(group) >= maximum
            or word["end"] - group[0]["start"] > 3.8
            or word["start"] - group[-1]["end"] > 0.6
            or len(" ".join(w["text"] for w in group) + " " + word["text"]) > (40 if MODE == "short" else 65)
        ):
            flush()

        group.append(word)

        if word["text"].endswith((".", "!", "?")):
            flush()

    flush()

    return captions


def save_srt(captions, target):

    blocks = []

    for i, caption in enumerate(captions, 1):

        start = timestamp(caption["start"])
        end = timestamp(caption["end"])
        text = caption["text"]

        blocks.append(
            f"{i}\n{start} --> {end}\n{text}\n"
        )

    target.write_text(
        "\n".join(blocks),
        encoding="utf-8"
    )


async def render_topic(item, index):

    short = MODE == "short"

    prefix = "short" if short else "video"
    name = f"{prefix}_{index}"

    scene_key = "short_scenes" if short else "scenes"

    scenes = item.get(scene_key, [])

    if not isinstance(scenes, list) or not scenes:
        raise RuntimeError("Missing writer scenes")

    final_audio = AUDIO / f"{name}.mp3"
    final_srt = SUBTITLES / f"{name}.srt"
    audio_srt = AUDIO / f"{name}.srt"
    timing_file = AUDIO / f"{name}_timing.json"

    for path in (
        final_audio,
        final_srt,
        audio_srt,
        timing_file
    ):
        path.unlink(missing_ok=True)

    captions = []
    timeline = []
    offset = 0.0

    with tempfile.TemporaryDirectory() as tmp:

        folder = Path(tmp)
        tracks = []

        for i, scene in enumerate(scenes, 1):

            text = scene.get("narration", "").strip()

            if not text:
                raise RuntimeError(f"Empty scene {i}")

            raw = folder / f"raw_{i:02d}.mp3"
            wav = folder / f"scene_{i:02d}.wav"

            words = await generate_scene(text, raw)

            pause = 0.18 if short else 0.30

            ffmpeg(
                "-i", str(raw),
                "-af", f"apad=pad_dur={pause}",
                "-ar", "48000",
                "-ac", "1",
                "-c:a", "pcm_s16le",
                str(wav)
            )

            length = duration(wav)

            start = offset
            end = offset + length

            captions.extend(
                make_captions(words, offset, end)
            )

            timeline.append({
                "scene_id": i,
                "start_seconds": round(start, 6),
                "end_seconds": round(end, 6),
                "duration_seconds": round(length, 6),
                "narration": text,
                "visual_description": scene.get(
                    "visual_description", ""
                ),
                "search_queries": scene.get(
                    "search_queries", []
                ),
                "overlay_text": scene.get(
                    "overlay_text", ""
                )
            })

            tracks.append(wav)
            offset = end

            print(
                f"Scene {i}: {length:.2f} seconds",
                flush=True
            )

        concat = folder / "concat.txt"

        concat.write_text(
            "\n".join(
                f"file '{p.as_posix()}'"
                for p in tracks
            ),
            encoding="utf-8"
        )

        merged = folder / "final.mp3"

        ffmpeg(
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat),
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            "-ar", "48000",
            str(merged)
        )

        total = duration(merged)

        if total <= 0:
            raise RuntimeError("Invalid audio")

        if abs(total - offset) > 0.25:
            raise RuntimeError("Timing mismatch")

        if short and total > 180:
            raise RuntimeError("Short too long")

        if not captions:
            raise RuntimeError("Missing captions")

        shutil.copyfile(merged, final_audio)

        save_srt(captions, final_srt)

        shutil.copyfile(final_srt, audio_srt)

        timing_file.write_text(
            json.dumps({
                "version": VERSION,
                "mode": MODE,
                "voice": VOICE,
                "rate": RATE,
                "pitch": PITCH,
                "audio_file": str(final_audio),
                "duration_seconds": round(total, 6),
                "scene_count": len(timeline),
                "timing_method": "actual_audio_duration",
                "scenes": timeline
            }, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    print("SUCCESS:", final_audio)
    print("SUBTITLES:", final_srt)
    print("TIMELINE:", timing_file)


async def main():

    if MODE not in ("long", "short"):
        raise RuntimeError("Invalid UPLOAD_MODE")

    data = json.loads(
        Path("scripts.json").read_text(
            encoding="utf-8"
        )
    )

    topics = data.get("selected_topics", [])

    if not topics:
        raise RuntimeError("No topics available")

    print("TrendPulse Global Voice", VERSION)
    print("Mode:", MODE)
    print("Voice:", VOICE)

    for index, item in enumerate(topics, 1):

        await render_topic(item, index)

    print("ALL AUDIO GENERATED SUCCESSFULLY")


if __name__ == "__main__":
    asyncio.run(main())
