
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

VERSION = "6.0 Cinematic Professional"

KEY = os.getenv("PIXABAY_API_KEY", "").strip()
MODE = os.getenv("UPLOAD_MODE", "long").strip()

FPS = 25
SCENE_TIME = 6
MAX_MEDIA = 100

OUT = Path("videos")
OUT.mkdir(exist_ok=True)

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

SESSION = requests.Session()

STOP = set("""
the a an and or of in on to for with from
is are was were be been being this that
it its as by at how what why when where
can could would should will may might
into about over under than more most
your our their they them we you
video footage image illustration diagram
process system concept technology
""".split())

GROUPS = {
    "geothermal": {
        "anchors": [
            "geothermal", "geyser",
            "hot spring", "geothermal plant"
        ],
        "queries": [
            "geothermal power plant",
            "geothermal energy",
            "geothermal drilling",
            "geothermal steam",
            "geothermal pipes",
            "geothermal station",
            "geyser iceland",
            "hot spring steam",
            "volcanic geothermal"
        ],
        "reject": [
            "train", "railway", "locomotive",
            "railroad", "binary code",
            "computer code", "stock market",
            "finance", "windmill",
            "solar panel", "photovoltaic",
            "hydroelectric dam"
        ]
    }
}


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


def words(text):

    return {
        w for w in re.findall(
            r"[a-z0-9]+", str(text).lower()
        )
        if len(w) > 2 and w not in STOP
    }


def contains(text, phrase):

    return bool(re.search(
        r"\b" + re.escape(phrase) + r"\b",
        text.lower()
    ))


def topic_profile(item):

    topic = str(item.get("topic", ""))
    title = str(item.get("title", ""))

    keywords = item.get("visual_keywords", [])

    if isinstance(keywords, str):
        keywords = [keywords]

    combined = (topic + " " + title).lower()

    for name, profile in GROUPS.items():

        if contains(combined, name):

            return {
                "anchors": profile["anchors"],
                "queries": profile["queries"],
                "reject": profile["reject"],
                "strict": True
            }

    anchors = sorted(words(topic + " " + title))

    queries = [
        topic,
        title
    ] + keywords

    return {
        "anchors": anchors,
        "queries": list(dict.fromkeys(
            str(q).strip()
            for q in queries if q
        )),
        "reject": [],
        "strict": False
    }


def search(query, kind):

    endpoint = "https://pixabay.com/api/"

    if kind == "video":
        endpoint += "videos/"

    params = {
        "key": KEY,
        "q": query[:100],
        "per_page": 50,
        "safesearch": "true"
    }

    if kind == "image":

        params["image_type"] = "photo"
        params["min_width"] = 1000

    response = SESSION.get(
        endpoint,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    return response.json().get("hits", [])


def download(url, path):

    with SESSION.get(
        url, stream=True, timeout=60
    ) as response:

        response.raise_for_status()

        size = 0

        with path.open("wb") as file:

            for chunk in response.iter_content(65536):

                size += len(chunk)

                if size > 60 * 1024 * 1024:
                    raise ValueError("Media too large")

                file.write(chunk)


def relevance(hit, query, profile):

    tags = str(hit.get("tags", "")).lower()

    if any(
        contains(tags, bad)
        for bad in profile["reject"]
    ):
        return 0

    matches = sum(
        contains(tags, anchor)
        for anchor in profile["anchors"]
    )

    overlap = len(
        words(query) & words(tags)
    )

    if profile["strict"]:

        if matches < 1:
            return 0

    else:

        if matches < 1 or overlap < 2:
            return 0

    return matches * 8 + overlap * 3


def narration_segments(item, count):

    key = "short_script" if MODE == "short" else "script"

    script = str(
        item.get(key) or item.get("script", "")
    )

    tokens = script.split()

    if not tokens:
        return [""] * count

    return [
        " ".join(tokens[
            round(i * len(tokens) / count):
            round((i + 1) * len(tokens) / count)
        ])
        for i in range(count)
    ]


def collect(item, folder, count):

    profile = topic_profile(item)

    candidates = {}
    files = []
    credits = []

    used = set()
    hashes = set()

    for query in profile["queries"][:15]:

        for kind in ["video", "image"]:

            try:

                hits = search(query, kind)

                for hit in hits:

                    score = relevance(
                        hit, query, profile
                    )

                    if score <= 0:
                        continue

                    identity = (kind, hit.get("id"))

                    candidate = {
                        "hit": hit,
                        "kind": kind,
                        "query": query,
                        "score": score
                    }

                    old = candidates.get(identity)

                    if old is None or score > old["score"]:
                        candidates[identity] = candidate

            except Exception as error:

                print("Search warning:", error)

    pool = list(candidates.values())

    print("Relevant candidates:", len(pool))

    segments = narration_segments(item, count)

    for number, segment in enumerate(segments):

        segment_words = words(segment)

        def rank(candidate):

            tags = words(
                candidate["hit"].get("tags", "")
            )

            return (
                candidate["score"]
                + len(segment_words & tags) * 12
                + (10 if candidate["kind"] == "video" else 0)
            )

        pool.sort(key=rank, reverse=True)

        selected = False

        while pool:

            candidate = pool.pop(0)

            hit = candidate["hit"]
            kind = candidate["kind"]

            identity = (kind, hit.get("id"))

            if identity in used:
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

            path = folder / f"media_{number}{suffix}"

            try:

                download(url, path)

                digest = hashlib.sha256(
                    path.read_bytes()
                ).hexdigest()

                if digest in hashes:
                    raise ValueError("Duplicate media")

                if kind == "video":

                    if duration(path) < SCENE_TIME:
                        raise ValueError("Short clip")

                used.add(identity)
                hashes.add(digest)

                files.append(path)

                credits.append({
                    "provider": "Pixabay",
                    "author": hit.get("user", ""),
                    "page": hit.get("pageURL", ""),
                    "license": "Pixabay Content License",
                    "license_url": "https://pixabay.com/service/license-summary/",
                    "query": candidate["query"],
                    "tags": hit.get("tags", ""),
                    "sha256": digest,
                    "kind": kind,
                    "relevance_score": candidate["score"],
                    "narration_segment": segment
                })

                print(
                    "Relevant scene:",
                    len(files), "/", count,
                    kind,
                    hit.get("tags", ""),
                    flush=True
                )

                selected = True
                break

            except Exception as error:

                print("Rejected:", str(error))
                path.unlink(missing_ok=True)

        if not selected:
            break

    return files, credits


def make_scene(source, target, seconds, w, h, number):

    frames = max(1, math.ceil(seconds * FPS))

    base = (
        f"scale={w}:{h}:"
        "force_original_aspect_ratio=increase,"
        f"crop={w}:{h}"
    )

    if source.suffix == ".jpg":

        zoom = (
            "min(1.02+on*0.0006,1.12)"
            if number % 2 == 0
            else "max(1.12-on*0.0006,1.02)"
        )

        filters = (
            f"scale={w*2}:{h*2}:"
            "force_original_aspect_ratio=increase,"
            f"crop={w*2}:{h*2},"
            f"zoompan=z='{zoom}'"
            ":x='iw/2-iw/zoom/2'"
            ":y='ih/2-ih/zoom/2'"
            f":d={frames}:s={w}x{h}:fps={FPS},"
            "setsar=1"
        )

    else:

        filters = base + f",fps={FPS},setsar=1"

    filters += (
        ",eq=contrast=1.04:"
        "saturation=1.06"
    )

    ffmpeg([
        "-i", str(source),
        "-vf", filters,
        "-frames:v", str(frames),
        "-an",
        "-c:v", "libx264",
        "-threads", "2",
        "-preset", "veryfast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        str(target)
    ])

    if duration(target) + 0.05 < seconds:
        raise RuntimeError("Incomplete scene")


def make_thumbnail(item, source, folder, index):

    headline = str(
        item.get("thumbnail_text")
        or item.get("title")
        or "DISCOVER THE FUTURE"
    ).upper()

    headline = re.sub(
        r"\bEARTH\s+S\b",
        "EARTH'S",
        headline
    )

    if "GEOTHERMAL" in str(
        item.get("topic", "")
    ).upper():

        headline = "POWER FROM\nEARTH'S HEAT"

    else:

        headline = textwrap.fill(
            headline[:55],
            width=18
        )

    textfile = folder / "title.txt"

    textfile.write_text(
        headline,
        encoding="utf-8"
    )

    thumb = OUT / f"thumbnail_{index}.jpg"

    filters = (
        "scale=1280:720:"
        "force_original_aspect_ratio=increase,"
        "crop=1280:720,"
        "eq=contrast=1.10:saturation=1.12,"
        "drawbox=x=0:y=350:w=iw:h=370:"
        "color=black@0.60:t=fill,"
        "drawbox=x=55:y=390:w=12:h=210:"
        "color=0xFFB000:t=fill,"
        f"drawtext=fontfile={FONT}:"
        f"textfile={textfile}:expansion=none:"
        "fontsize=66:fontcolor=white:"
        "borderw=3:bordercolor=black:"
        "shadowx=3:shadowy=3:"
        "x=85:y=410:line_spacing=12,"
        f"drawtext=fontfile={FONT}:"
        "text='TRENDPULSE GLOBAL':"
        "fontsize=25:fontcolor=white:"
        "box=1:boxcolor=black@0.65:"
        "boxborderw=10:x=55:y=45"
    )

    ffmpeg([
        "-i", str(source),
        "-vf", filters,
        "-frames:v", "1",
        "-q:v", "2",
        str(thumb)
    ])


def render(index, item):

    short = MODE == "short"
    prefix = "short" if short else "video"

    w, h = (
        (1080, 1920) if short
        else (1920, 1080)
    )

    audio = Path(
        f"audio/{prefix}_{index}.mp3"
    )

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
                f"Insufficient relevant media: "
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
                source, scene, seconds, w, h, n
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
            "fontsize=28:fontcolor=white:"
            "box=1:boxcolor=black@0.55:"
            "boxborderw=10:x=30:y=30,"
            f"drawtext=fontfile={FONT}:"
            "text='Illustrative footage':"
            "fontsize=18:fontcolor=white:"
            "box=1:boxcolor=black@0.55:"
            "boxborderw=6:x=30:y=85"
        )

        for directory in [
            "audio", "subtitles", "captions"
        ]:

            srt = Path(
                f"{directory}/{prefix}_{index}.srt"
            )

            if srt.exists() and srt.stat().st_size:

                local = folder / "captions.srt"

                local.write_bytes(
                    srt.read_bytes()
                )

                margin = 35 if short else 20

                filters += (
                    f",subtitles={local}:"
                    "force_style='FontSize=16,"
                    "Outline=2,Bold=1,"
                    f"Alignment=2,MarginV={margin}'"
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
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-t", str(total),
            "-movflags", "+faststart",
            str(target)
        ])

        if duration(target) + 0.1 < total:

            target.unlink(missing_ok=True)

            raise RuntimeError("Incomplete video")

        best = max(
            range(len(credits)),
            key=lambda n: credits[n]["relevance_score"]
        )

        make_thumbnail(
            item, media[best], folder, index
        )

        credit_text = "\n\n".join(
            f"Author: {c['author']}\n"
            f"Source: {c['page']}\n"
            f"License: {c['license']}\n"
            f"{c['license_url']}\n"
            "Changes: cropped, resized and color adjusted."
            for c in credits
        )

        details = dict(item)

        details.update({
            "version": VERSION,
            "media_credits": credit_text,
            "review_required": True,
            "unique_scenes": len(scenes),
            "video_scenes": sum(
                c["kind"] == "video" for c in credits
            ),
            "image_scenes": sum(
                c["kind"] == "image" for c in credits
            ),
            "visual_verification": "keyword_filtered",
            "duration_seconds": round(total, 2)
        })

        (OUT / f"details_{index}.json").write_text(
            json.dumps(
                details,
                indent=2,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        (OUT / f"sources_{index}.json").write_text(
            json.dumps(
                credits,
                indent=2,
                ensure_ascii=False
            ),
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
        "No video produced with relevant media"
    )


if __name__ == "__main__":
    main()
