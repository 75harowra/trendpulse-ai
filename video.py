import os
import json
import math
import re
import hashlib
import requests
import subprocess
import tempfile
import textwrap
from pathlib import Path

VERSION = "5.0 Anti-Repeat"
KEY = os.getenv("PIXABAY_API_KEY", "").strip()
MODE = os.getenv("UPLOAD_MODE", "long")

FPS = 25
SCENE_TIME = 5
MAX_MEDIA = 100

OUT = Path("videos")
OUT.mkdir(exist_ok=True)

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

SESSION = requests.Session()
USED = set()
HASHES = set()


def ffmpeg(args):
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error"]
        + args,
        check=True
    )


def duration(path):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1",
        str(path)
    ]).strip())


def search(query, kind):

    endpoint = "https://pixabay.com/api/"

    if kind == "video":
        endpoint += "videos/"

    params = {
        "key": KEY,
        "q": query,
        "per_page": 50,
        "safesearch": "true"
    }

    if kind == "image":
        params["image_type"] = "photo"

    response = SESSION.get(
        endpoint,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    return response.json().get("hits", [])


def download(url, path):

    with SESSION.get(
        url, stream=True, timeout=45
    ) as response:

        response.raise_for_status()
        size = 0

        with path.open("wb") as file:

            for chunk in response.iter_content(65536):

                size += len(chunk)

                if size > 45 * 1024 * 1024:
                    raise ValueError("Media too large")

                file.write(chunk)


def collect(item, folder, count):

    files = []
    credits = []

    queries = item.get("visual_keywords", [])
    queries = list(dict.fromkeys(queries))

    for kind in ["video", "image"]:

        for query in queries:

            try:
                hits = search(query, kind)
            except Exception:
                continue

            added = 0

            for hit in hits:

                if len(files) >= count:
                    return files, credits

                identity = (kind, hit.get("id"))

                if identity in USED:
                    continue

                tags = hit.get("tags", "").lower()

                words = re.findall(
                    r"[a-z0-9]+", query.lower()
                )

                words = [
                    w for w in words if len(w) > 2
                ]

                if not words or not all(
                    w in tags for w in words
                ):
                    continue

                if kind == "video":

                    versions = hit.get("videos", {})

                    url = (
                        versions.get("medium", {}).get("url")
                        or versions.get("small", {}).get("url")
                    )

                    suffix = ".mp4"

                else:

                    url = hit.get("largeImageURL")
                    suffix = ".jpg"

                if not url:
                    continue

                path = folder / (
                    f"media_{len(files)}{suffix}"
                )

                try:

                    download(url, path)

                    digest = hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()

                    if digest in HASHES:
                        raise ValueError("Duplicate")

                    if kind == "video":
                        if duration(path) < SCENE_TIME:
                            raise ValueError("Short clip")

                    USED.add(identity)
                    HASHES.add(digest)

                    files.append(path)

                    credits.append({
                        "provider": "Pixabay",
                        "author": hit.get("user", ""),
                        "page": hit.get("pageURL", ""),
                        "license": "Pixabay Content License",
                        "license_url": "https://pixabay.com/service/license-summary/",
                        "query": query,
                        "sha256": digest
                    })

                    added += 1

                    print(
                        "Unique media:",
                        len(files), "/", count,
                        flush=True
                    )

                    if added >= 12:
                        break

                except Exception:
                    path.unlink(missing_ok=True)

    return files, credits


def make_scene(source, target, seconds, w, h):

    frames = max(1, math.ceil(seconds * FPS))

    base = (
        f"scale={w}:{h}:"
        "force_original_aspect_ratio=increase,"
        f"crop={w}:{h}"
    )

    if source.suffix == ".jpg":

        filters = (
            base
            + ",zoompan=z='min(zoom+0.0008,1.12)'"
            + ":x='iw/2-iw/zoom/2'"
            + ":y='ih/2-ih/zoom/2'"
            + f":d={frames}:s={w}x{h}:fps={FPS}"
            + ",setsar=1"
        )

    else:

        filters = base + f",fps={FPS},setsar=1"

    ffmpeg([
        "-i", str(source),
        "-vf", filters,
        "-frames:v", str(frames),
        "-an",
        "-c:v", "libx264",
        "-threads", "2",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        str(target)
    ])

    if duration(target) + 0.05 < seconds:
        raise RuntimeError("Incomplete scene")


def render(index, item):

    short = MODE == "short"

    prefix = "short" if short else "video"

    w, h = (
        (1080, 1920) if short
        else (1920, 1080)
    )

    audio = Path(f"audio/{prefix}_{index}.mp3")

    if not audio.exists():
        raise FileNotFoundError(audio)

    total = duration(audio)

    if total <= 0:
        raise RuntimeError("Invalid audio")

    if short and total > 180:
        raise RuntimeError("Short too long")

    count = math.ceil(total / SCENE_TIME)

    if count > MAX_MEDIA:
        raise RuntimeError("Too many scenes")

    with tempfile.TemporaryDirectory() as temp:

        folder = Path(temp)

        media, credits = collect(
            item, folder, count
        )

        if len(media) < count:

            raise RuntimeError(
                f"Insufficient unique media: "
                f"{len(media)}/{count}"
            )

        scenes = []

        for n, source in enumerate(media):

            seconds = min(
                SCENE_TIME,
                total - n * SCENE_TIME
            )

            if seconds <= 0:
                break

            scene = folder / f"scene_{n}.mp4"

            make_scene(
                source, scene, seconds, w, h
            )

            scenes.append(scene)

        concat = folder / "concat.txt"

        concat.write_text(
            "\n".join(
                f"file '{p.as_posix()}'"
                for p in scenes
            ),
            encoding="utf-8"
        )

        combined = folder / "combined.mp4"

        ffmpeg([
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat),
            "-c", "copy",
            str(combined)
        ])

        filters = (
            f"drawtext=fontfile={FONT}:"
            "text='TRENDPULSE GLOBAL':"
            "fontsize=30:fontcolor=white:"
            "box=1:boxcolor=black@0.7:"
            "x=30:y=30,"
            f"drawtext=fontfile={FONT}:"
            "text='Illustrative footage':"
            "fontsize=22:fontcolor=white:"
            "box=1:boxcolor=black@0.7:"
            "x=30:y=80"
        )

        for directory in [
            "audio", "subtitles", "captions"
        ]:

            srt = Path(
                f"{directory}/{prefix}_{index}.srt"
            )

            if srt.exists() and srt.stat().st_size:

                local = folder / "captions.srt"
                local.write_bytes(srt.read_bytes())

                filters += (
                    f",subtitles={local}:"
                    "force_style='FontSize=15,"
                    "Outline=2,Bold=1,Alignment=2'"
                )

                break

        target = OUT / f"{prefix}_{index}.mp4"

        ffmpeg([
            "-i", str(combined),
            "-i", str(audio),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-vf", filters,
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-threads", "2",
            "-crf", "22",
            "-c:a", "aac",
            "-b:a", "192k",
            "-t", str(total),
            "-movflags", "+faststart",
            str(target)
        ])

        if duration(target) + 0.1 < total:
            target.unlink(missing_ok=True)
            raise RuntimeError("Incomplete video")

        headline = str(
            item.get("thumbnail_text")
            or "TRENDING NOW"
        )

        headline = textwrap.fill(
            headline.upper(), width=17
        )

        textfile = folder / "title.txt"

        textfile.write_text(
            headline, encoding="utf-8"
        )

        thumb = OUT / f"thumbnail_{index}.jpg"

        thumb_filter = (
            "scale=1280:720:"
            "force_original_aspect_ratio=increase,"
            "crop=1280:720,"
            "drawbox=x=0:y=430:w=iw:h=290:"
            "color=black@0.8:t=fill,"
            f"drawtext=fontfile={FONT}:"
            f"textfile={textfile}:expansion=none:"
            "fontsize=65:fontcolor=yellow:"
            "x=(w-tw)/2:y=440+(270-th)/2"
        )

        ffmpeg([
            "-i", str(scenes[0]),
            "-vf", thumb_filter,
            "-frames:v", "1",
            "-q:v", "3",
            str(thumb)
        ])

        credit_text = "\n\n".join(
            f"Author: {c['author']}\n"
            f"Source: {c['page']}\n"
            f"License: {c['license']}\n"
            f"{c['license_url']}\n"
            "Changes: cropped and resized."
            for c in credits
        )

        details = dict(item)

        details.update({
            "version": VERSION,
            "media_credits": credit_text,
            "review_required": True,
            "unique_scenes": len(scenes)
        })

        (OUT / f"details_{index}.json").write_text(
            json.dumps(details, indent=2),
            encoding="utf-8"
        )

        (OUT / f"sources_{index}.json").write_text(
            json.dumps(credits, indent=2),
            encoding="utf-8"
        )

        (OUT / f"credits_{index}.txt").write_text(
            credit_text,
            encoding="utf-8"
        )

        print("SUCCESS:", target, flush=True)


def main():

    if not KEY:
        raise RuntimeError("Missing PIXABAY_API_KEY")

    if MODE not in ("long", "short"):
        raise RuntimeError("Invalid UPLOAD_MODE")

    data = json.loads(
        Path("scripts.json").read_text(
            encoding="utf-8"
        )
    )

    topics = data["selected_topics"]

    print("TrendPulse AI", VERSION)
    print("Mode:", MODE)

    for index, item in enumerate(topics, 1):

        try:

            render(index, item)

            print("PRODUCTION SUCCESS")
            return

        except Exception as error:

            for prefix, suffix in [
                ("video", "mp4"),
                ("short", "mp4"),
                ("thumbnail", "jpg"),
                ("details", "json"),
                ("sources", "json"),
                ("credits", "txt")
            ]:

                path = OUT / (
                    f"{prefix}_{index}.{suffix}"
                )

                path.unlink(missing_ok=True)

            print(
                "Production failed:",
                str(error),
                flush=True
            )

    raise RuntimeError(
        "No video produced without repetition"
    )


if __name__ == "__main__":
    main()
