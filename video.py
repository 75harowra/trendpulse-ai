
import os
import json
import math
import re
import hashlib
import requests
import subprocess
import tempfile
import textwrap
import unicodedata
from pathlib import Path
from collections import Counter

VERSION = "7.0 Professional Cinematic"
KEY = os.getenv("PIXABAY_API_KEY", "").strip()
MODE = os.getenv("UPLOAD_MODE", "long").strip()

FPS = 25
SCENE_TIME = 6
MAX_MEDIA = 100
MAX_SEARCHES = 80

OUT = Path("videos")
OUT.mkdir(exist_ok=True)

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

SESSION = requests.Session()
CACHE = {}

STOP = set("""
the a an and or of in on to for with from
is are was were be been being this that
it its as by at how what why when where
can could would should will may might
into about over under than more most
your our their they them we you
video footage image illustration
process system concept technology
future works explained new world
modern science design background
""".split())

PROFILES = {
    "geothermal": [
        "geothermal power plant",
        "geothermal turbine",
        "geothermal drilling",
        "geothermal steam pipes",
        "geothermal energy",
        "geyser iceland",
        "hot spring"
    ],
    "aviation": [
        "commercial aircraft",
        "airplane wing",
        "jet engine",
        "aircraft cockpit",
        "airplane takeoff",
        "aircraft maintenance"
    ],
    "space": [
        "space rocket",
        "earth orbit",
        "space satellite",
        "astronaut space",
        "space station"
    ],
    "robotics": [
        "industrial robot",
        "robotic arm",
        "robot factory",
        "humanoid robot"
    ],
    "solar": [
        "solar power plant",
        "solar panel installation",
        "solar farm aerial",
        "photovoltaic panels"
    ]
}

REJECT = [
    "wallpaper", "cartoon",
    "abstract background"
]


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


def clean(text):
    text = str(text or "")
    text = text.replace("’", "'")
    text = text.replace("‘", "'")
    text = text.replace("–", "-")
    text = text.replace("—", "-")

    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode()

    return re.sub(r"\s+", " ", text).strip()


def words(text):
    return {
        w for w in re.findall(
            r"[a-z0-9]+", str(text).lower()
        )
        if len(w) > 2 and w not in STOP
    }


def unique(items):
    return list(dict.fromkeys(
        clean(x) for x in items if clean(x)
    ))


def get_profile(item):
    text = (
        str(item.get("title", "")) + " "
        + str(item.get("topic", ""))
    ).lower()

    aliases = {
        "geothermal": ["geothermal"],
        "aviation": [
            "airplane", "aircraft",
            "aviation", "jet engine"
        ],
        "space": [
            "space", "rocket", "satellite"
        ],
        "robotics": ["robot", "robotics"],
        "solar": ["solar", "photovoltaic"]
    }

    for name, triggers in aliases.items():
        if any(
            re.search(
                r"\b" + re.escape(t) + r"\b",
                text
            )
            for t in triggers
        ):
            return name

    return "general"


def get_script(item):
    key = "short_script" if MODE == "short" else "script"

    script = item.get(key) or item.get("script") or ""

    if isinstance(script, list):
        script = " ".join(
            str(
                x.get("narration")
                or x.get("text")
                or ""
            ) if isinstance(x, dict) else str(x)
            for x in script
        )

    return clean(script)


def segments(item, count):
    tokens = get_script(item).split()

    return [
        " ".join(tokens[
            round(i * len(tokens) / count):
            round((i + 1) * len(tokens) / count)
        ])
        for i in range(count)
    ]


def search(query, kind, page=1):
    key = (query, kind, page)

    if key in CACHE:
        return CACHE[key]

    url = "https://pixabay.com/api/"

    if kind == "video":
        url += "videos/"

    params = {
        "key": KEY,
        "q": query[:100],
        "per_page": 40,
        "page": page,
        "safesearch": "true"
    }

    if kind == "image":
        params["image_type"] = "photo"
        params["min_width"] = 1000

    response = SESSION.get(
        url, params=params, timeout=25
    )

    response.raise_for_status()

    CACHE[key] = response.json().get("hits", [])

    return CACHE[key]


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


def fingerprint(path):
    command = ["ffmpeg", "-v", "error"]

    if path.suffix == ".mp4":
        command += ["-ss", "1"]

    command += [
        "-i", str(path),
        "-vf", "scale=9:8,format=gray",
        "-frames:v", "1",
        "-f", "rawvideo", "pipe:1"
    ]

    pixels = subprocess.check_output(command)

    if len(pixels) < 72:
        raise ValueError("Invalid media")

    value = 0

    for y in range(8):
        for x in range(8):
            value = (value << 1) | int(
                pixels[y * 9 + x]
                > pixels[y * 9 + x + 1]
            )

    return value


def collect(item, folder, count):

    profile = get_profile(item)

    title = clean(item.get("title", ""))
    topic = clean(item.get("topic", ""))

    keywords = item.get("visual_keywords") or []

    if isinstance(keywords, str):
        keywords = [keywords]

    base_queries = PROFILES.get(
        profile, [topic, title]
    )

    anchors = words(topic + " " + title)

    if profile != "general":
        anchors = set().union(
            *(words(q) for q in base_queries)
        )

    narration = segments(item, count)
    queries = list(base_queries) + keywords

    for segment in narration:
        ranked = sorted(
            base_queries,
            key=lambda q: len(
                words(q) & words(segment)
            ),
            reverse=True
        )

        queries.extend(ranked[:2])

        important = [
            w for w in re.findall(
                r"[a-z0-9]+", segment.lower()
            )
            if len(w) > 3 and w not in STOP
        ]

        if important:
            anchor = (
                profile if profile != "general"
                else " ".join(sorted(anchors)[:2])
            )

            queries.append(
                anchor + " " + " ".join(
                    list(dict.fromkeys(important))[:3]
                )
            )

    queries = unique(queries)[:24]

    rejected = list(REJECT)

    if profile == "geothermal":
        rejected += [
            "animal", "bird", "wildlife",
            "sheep", "horse", "dog",
            "train", "railway",
            "solar panel", "windmill"
        ]

    if profile == "aviation":
        rejected += [
            "bird", "insect", "butterfly",
            "toy", "warplane"
        ]

    candidates = {}
    searches = 0

    for page in [1, 2]:
        for query in queries:
            for kind in ["video", "image"]:

                if searches >= MAX_SEARCHES:
                    break

                searches += 1

                try:
                    hits = search(query, kind, page)

                    for hit in hits:
                        tags = str(
                            hit.get("tags", "")
                        ).lower()

                        if any(
                            re.search(
                                r"\b" + re.escape(b) + r"\b",
                                tags
                            )
                            for b in rejected
                        ):
                            continue

                        tag_words = words(tags)
                        overlap = len(
                            tag_words & words(query)
                        )

                        match = len(
                            tag_words & anchors
                        )

                        if not match or not overlap:
                            continue

                        if profile == "general" and match < 2:
                            continue

                        score = match * 12 + overlap * 8

                        identity = (kind, hit.get("id"))

                        old = candidates.get(identity)

                        if old is None or score > old["score"]:
                            candidates[identity] = {
                                "hit": hit,
                                "kind": kind,
                                "query": query,
                                "score": score
                            }

                except Exception as error:
                    print(
                        "Search warning:",
                        type(error).__name__,
                        flush=True
                    )

            if searches >= MAX_SEARCHES:
                break

        if len(candidates) >= count * 5:
            break

    pool = list(candidates.values())

    files = []
    credits = []
    hashes = set()
    fingerprints = []
    authors = Counter()

    print("Candidates:", len(pool), flush=True)

    for segment in narration:

        pool.sort(
            key=lambda c: (
                len(
                    words(segment)
                    & words(c["hit"].get("tags", ""))
                ) * 35
                + c["score"]
                + (15 if c["kind"] == "video" else 0)
                - authors[c["hit"].get("user", "")] * 12
            ),
            reverse=True
        )

        while pool:

            candidate = pool.pop(0)
            hit = candidate["hit"]
            kind = candidate["kind"]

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

            path = folder / f"media_{len(files)}{suffix}"

            try:
                download(url, path)

                digest = hashlib.sha256(
                    path.read_bytes()
                ).hexdigest()

                if digest in hashes:
                    raise ValueError("Duplicate file")

                length = None

                if kind == "video":
                    length = duration(path)

                    if length < 4:
                        raise ValueError("Short clip")

                visual = fingerprint(path)

                if any(
                    (visual ^ old).bit_count() <= 5
                    for old in fingerprints
                ):
                    raise ValueError("Similar scene")

                hashes.add(digest)
                fingerprints.append(visual)

                author = hit.get("user", "")
                authors[author] += 1

                files.append(path)

                credits.append({
                    "provider": "Pixabay",
                    "author": author,
                    "page": hit.get("pageURL", ""),
                    "license": "Pixabay Content License",
                    "license_url": "https://pixabay.com/service/license-summary/",
                    "query": candidate["query"],
                    "tags": hit.get("tags", ""),
                    "kind": kind,
                    "duration": length,
                    "sha256": digest,
                    "relevance_score": candidate["score"],
                    "narration_segment": segment
                })

                print(
                    "Accepted:", len(files),
                    "/", count, kind,
                    flush=True
                )

                break

            except Exception as error:
                path.unlink(missing_ok=True)

                print(
                    "Rejected:",
                    type(error).__name__,
                    flush=True
                )

        if not pool:
            break

    return files, credits


def make_scene(source, target, frames, w, h, number):

    seconds = frames / FPS

    base = (
        f"scale={w}:{h}:"
        "force_original_aspect_ratio=increase,"
        f"crop={w}:{h}"
    )

    if source.suffix == ".jpg":

        zoom = (
            "min(1.03+on*0.0004,1.14)"
            if number % 2 == 0
            else "max(1.14-on*0.0004,1.03)"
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

        inputs = ["-i", str(source)]

    else:
        length = duration(source)
        slowdown = max(1.0, seconds / length)

        filters = (
            base
            + f",setpts={slowdown:.6f}*PTS"
            + f",fps={FPS},setsar=1"
            + ",tpad=stop_mode=clone:stop_duration=0.5"
        )

        inputs = ["-i", str(source)]

    filters += (
        ",eq=contrast=1.05:"
        "saturation=1.07"
    )

    ffmpeg(inputs + [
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

    if duration(target) + 0.1 < seconds:
        raise RuntimeError("Incomplete scene")


def make_thumbnail(item, source, folder, index):

    headline = clean(
        item.get("thumbnail_text")
        or item.get("title")
        or "DISCOVER THE FUTURE"
    ).upper()

    headlines = {
        "geothermal": "EARTH'S HIDDEN ENERGY",
        "aviation": "THE SCIENCE OF FLIGHT",
        "robotics": "THE ROBOT REVOLUTION",
        "solar": "POWER FROM THE SUN"
    }

    headline = headlines.get(
        get_profile(item), headline
    )

    headline = " ".join(headline.split()[:5])
    headline = headline[:42].strip()

    if not headline:
        headline = "DISCOVER THE FUTURE"

    headline = textwrap.fill(
        headline,
        width=16,
        break_long_words=True
    )

    longest = max(
        len(line) for line in headline.splitlines()
    )

    fontsize = min(90, int(1050 / longest))

    textfile = folder / "title.txt"
    textfile.write_text(headline, encoding="utf-8")

    thumb = OUT / f"thumbnail_{index}.jpg"

    filters = (
        "scale=1280:720:"
        "force_original_aspect_ratio=increase,"
        "crop=1280:720,"
        "eq=contrast=1.12:saturation=1.15,"
        "drawbox=x=0:y=350:w=iw:h=370:"
        "color=black@0.28:t=fill,"
        "drawbox=x=48:y=390:w=10:h=260:"
        "color=0xFFB000:t=fill,"
        f"drawtext=fontfile={FONT}:"
        f"textfile={textfile}:expansion=none:"
        f"fontsize={fontsize}:fontcolor=white:"
        "borderw=4:bordercolor=black:"
        "shadowx=4:shadowy=4:"
        "x=80:y=390:line_spacing=8,"
        f"drawtext=fontfile={FONT}:"
        "text='TRENDPULSE GLOBAL':"
        "fontsize=27:fontcolor=white:"
        "box=1:boxcolor=black@0.65:"
        "boxborderw=12:x=48:y=40"
    )

    inputs = []

    if source.suffix == ".mp4":
        inputs += ["-ss", "2"]

    ffmpeg(inputs + [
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

        minimum = math.ceil(total / 14)

        if len(media) < minimum:
            raise RuntimeError(
                "Not enough relevant media"
            )

        actual = len(media)
        total_frames = math.ceil(total * FPS)

        scenes = []

        for n, source in enumerate(media):

            start = round(n * total_frames / actual)
            end = round((n + 1) * total_frames / actual)

            frames = max(1, end - start)

            scene = folder / f"scene_{n}.mp4"

            make_scene(
                source, scene, frames, w, h, n
            )

            scenes.append(scene)

            print(
                "Rendered:", len(scenes),
                "/", actual, flush=True
            )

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
            "box=1:boxcolor=black@0.50:"
            "boxborderw=10:x=30:y=30,"
            f"drawtext=fontfile={FONT}:"
            "text='Illustrative footage':"
            "fontsize=18:fontcolor=white:"
            "box=1:boxcolor=black@0.45:"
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
                local.write_bytes(srt.read_bytes())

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

        if duration(target) + 0.15 < total:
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
            "Changes: cropped, resized, "
            "color adjusted and timing adapted."
            for c in credits
        )

        details = dict(item)

        details.update({
            "version": VERSION,
            "media_credits": credit_text,
            "review_required": True,
            "unique_scenes": actual,
            "requested_scenes": count,
            "adaptive_scene_duration": round(total / actual, 2),
            "duration_seconds": round(total, 2),
            "video_scenes": sum(
                c["kind"] == "video" for c in credits
            ),
            "image_scenes": sum(
                c["kind"] == "image" for c in credits
            ),
            "visual_verification": "keyword_and_hash_filtered"
        })

        (OUT / f"details_{index}.json").write_text(
            json.dumps(
                details, indent=2, ensure_ascii=False
            ),
            encoding="utf-8"
        )

        (OUT / f"sources_{index}.json").write_text(
            json.dumps(
                credits, indent=2, ensure_ascii=False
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

    print("TrendPulse AI", VERSION, flush=True)
    print("Mode:", MODE, flush=True)

    for index, item in enumerate(
        data["selected_topics"], 1
    ):

        try:
            print(
                "Producing:",
                item.get("title", ""),
                flush=True
            )

            render(index, item)

            print("PRODUCTION SUCCESS", flush=True)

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

                path = OUT / f"{prefix}_{index}.{suffix}"
                path.unlink(missing_ok=True)

            print(
                "Production failed:",
                str(error),
                flush=True
            )

    raise RuntimeError("No suitable video produced")


if __name__ == "__main__":
    main()
