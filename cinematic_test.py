
import os
import asyncio
import json
import hashlib
import subprocess
import requests
import edge_tts
from pathlib import Path

VERSION = "CNC Cinematic Test 1.0"

OUT = Path("cinematic_output")
OUT.mkdir(exist_ok=True)

KEY = os.getenv("PIXABAY_API_KEY", "").strip()
VOICE = "en-US-GuyNeural"
FPS = 30

SESSION = requests.Session()
USED = set()
HASHES = set()
CREDITS = []

SCENES = [
    (
        ["cnc machine", "cnc machining"],
        "How do CNC machines achieve such incredible precision?"
    ),
    (
        ["cnc milling", "metal milling"],
        "Computer instructions control the movement of cutting tools."
    ),
    (
        ["cnc cutting", "cnc milling machine"],
        "Rotating tools remove material in carefully controlled steps."
    ),
    (
        ["cnc lathe", "metal lathe"],
        "Precise movements create complex shapes from solid metal."
    ),
    (
        ["cnc machining", "cnc metalworking"],
        "Accurate positioning helps reduce errors during manufacturing."
    ),
    (
        ["cnc manufacturing", "cnc machine"],
        "This is how modern engineering turns digital designs into reality."
    )
]


def ffmpeg(args):
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error"] + args,
        check=True,
        timeout=180
    )


def probe(path):
    result = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_streams", "-show_format",
        "-of", "json", str(path)
    ], timeout=30)

    return json.loads(result)


def duration(path):
    return float(probe(path)["format"]["duration"])


def save_report(status, error=None):
    report = {
        "version": VERSION,
        "status": status,
        "error": error,
        "scenes_found": len(CREDITS),
        "resolution": "1920x1080",
        "target_duration": 30,
        "paid_api_cost": 0,
        "automatic_publishing": False,
        "visual_review_required": True,
        "rights_review_required": True,
        "credits": CREDITS
    }

    (OUT / "production_report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )


def find_video(queries, index):

    for query in queries:

        print(f"Searching scene {index}: {query}")

        response = SESSION.get(
            "https://pixabay.com/api/videos/",
            params={
                "key": KEY,
                "q": query,
                "video_type": "film",
                "per_page": 50,
                "safesearch": "true"
            },
            timeout=30
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"Pixabay HTTP {response.status_code}"
            )

        hits = response.json().get("hits", [])

        for hit in hits:

            vid = hit.get("id")

            if not vid or vid in USED:
                continue

            tags = hit.get("tags", "").lower()

            if not any(term in tags for term in [
                "cnc", "milling", "lathe", "machining"
            ]):
                continue

            if hit.get("duration", 0) < 5:
                continue

            videos = hit.get("videos", {})

            variants = sorted(
                videos.values(),
                key=lambda v: (
                    v.get("width", 0) == 1920,
                    v.get("width", 0)
                ),
                reverse=True
            )

            for variant in variants:

                width = variant.get("width", 0)
                height = variant.get("height", 0)
                size = variant.get("size", 0)
                url = variant.get("url")

                if not url or width < 1280:
                    continue

                if height <= 0 or width / height < 1.5:
                    continue

                if size > 100 * 1024 * 1024:
                    continue

                path = OUT / f"source_{index:02d}.mp4"

                try:
                    with SESSION.get(
                        url, stream=True, timeout=(10, 40)
                    ) as download:

                        download.raise_for_status()

                        total = 0

                        with path.open("wb") as file:
                            for chunk in download.iter_content(
                                chunk_size=1024 * 1024
                            ):
                                total += len(chunk)

                                if total > 100 * 1024 * 1024:
                                    raise ValueError("File too large")

                                file.write(chunk)

                    digest = hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()

                    if digest in HASHES:
                        path.unlink(missing_ok=True)
                        continue

                    info = probe(path)

                    streams = [
                        s for s in info["streams"]
                        if s.get("codec_type") == "video"
                    ]

                    if not streams or duration(path) < 5:
                        path.unlink(missing_ok=True)
                        continue

                    USED.add(vid)
                    HASHES.add(digest)

                    CREDITS.append({
                        "scene": index,
                        "id": vid,
                        "query": query,
                        "tags": tags,
                        "author": hit.get("user"),
                        "source": hit.get("pageURL"),
                        "width": width,
                        "height": height
                    })

                    print(f"Scene {index}: video found")
                    save_report("searching")

                    return path

                except Exception as exc:
                    print(
                        f"Rejected clip {vid}: "
                        f"{type(exc).__name__}"
                    )
                    path.unlink(missing_ok=True)

    raise RuntimeError(
        f"No suitable video for scene {index}: {queries}"
    )


async def voiceover(text, index):

    path = OUT / f"voice_{index:02d}.mp3"

    for attempt in range(3):
        try:
            speech = edge_tts.Communicate(
                text,
                VOICE,
                rate="+5%",
                pitch="-5Hz"
            )

            await asyncio.wait_for(
                speech.save(str(path)),
                timeout=60
            )

            return path

        except Exception:
            if attempt == 2:
                raise
            await asyncio.sleep(2)


def make_scene(video, audio, index):

    output = OUT / f"scene_{index:02d}.mp4"

    audio_duration = duration(audio)

    speed = max(1.0, audio_duration / 4.85)

    if speed > 1.35:
        raise RuntimeError(
            f"Voice too long in scene {index}"
        )

    vf = (
        "scale=1920:1080:"
        "force_original_aspect_ratio=increase,"
        "crop=1920:1080,"
        "setsar=1,"
        "fps=30,"
        "eq=contrast=1.04:saturation=1.03"
    )

    af = (
        f"atempo={speed:.5f},"
        "loudnorm=I=-16:TP=-1.5:LRA=7,"
        "apad"
    )

    ffmpeg([
        "-i", str(video),
        "-i", str(audio),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf", vf,
        "-af", af,
        "-t", "5",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "19",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "48000",
        "-ac", "2",
        str(output)
    ])

    return output


async def main():

    print(VERSION)

    if not KEY:
        raise RuntimeError("Missing PIXABAY_API_KEY")

    sources = []
    clips = []

    print("STAGE 1: Finding six unique videos")

    for index, (queries, text) in enumerate(SCENES, 1):
        sources.append(find_video(queries, index))

    print("STAGE 2: Producing narration and scenes")

    for index, (_, text) in enumerate(SCENES, 1):

        print(f"Rendering scene {index}/6")

        audio = await voiceover(text, index)

        clip = make_scene(
            sources[index - 1],
            audio,
            index
        )

        clips.append(clip)

    print("STAGE 3: Final assembly")

    concat = OUT / "concat.txt"

    concat.write_text(
        "\n".join(
            f"file '{clip.resolve()}'"
            for clip in clips
        ),
        encoding="utf-8"
    )

    final = OUT / "cinematic_test.mp4"

    ffmpeg([
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat),
        "-c", "copy",
        "-movflags", "+faststart",
        str(final)
    ])

    seconds = duration(final)

    if not 29.5 <= seconds <= 30.5:
        raise RuntimeError(
            f"Unexpected final duration: {seconds}"
        )

    save_report("completed")

    print("CINEMATIC TEST COMPLETED")
    print(f"Duration: {seconds:.2f} seconds")
    print(final)


if __name__ == "__main__":
    try:
        asyncio.run(main())

    except Exception as exc:
        save_report("failed", str(exc))
        raise
