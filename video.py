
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

VERSION = "6.1 Cinematic Smart Search"

KEY = os.getenv("PIXABAY_API_KEY", "").strip()
MODE = os.getenv("UPLOAD_MODE", "long").strip()

FPS = 25
SCENE_TIME = 6
MAX_SCENE_TIME = 14
MAX_MEDIA = 100
MAX_PAGES = 3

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
video footage image illustration diagram
process system concept technology
future works explained new world
modern science design background
""".split())

PROFILES = {
    "geothermal": {
        "triggers": ["geothermal"],
        "anchors": [
            "geothermal", "geyser",
            "hot spring", "geothermal energy"
        ],
        "queries": [
            "geothermal power",
            "geothermal plant",
            "geothermal energy",
            "geothermal steam",
            "geyser iceland",
            "hot spring steam",
            "geothermal drilling"
        ],
        "reject": [
            "train", "railway", "locomotive",
            "binary code", "finance",
            "solar panel", "windmill"
        ]
    },
    "aviation": {
        "triggers": [
            "aircraft", "airplane",
            "aviation", "flight", "jet engine"
        ],
        "anchors": [
            "aircraft", "airplane",
            "aviation", "airport",
            "jet engine", "aeroplane",
            "airliner", "cockpit"
        ],
        "queries": [
            "commercial aircraft",
            "airplane flight",
            "airplane wing",
            "jet engine",
            "aircraft cockpit",
            "airplane takeoff",
            "aircraft maintenance",
            "airplane landing",
            "airport runway"
        ],
        "reject": [
            "bird", "heron", "insect",
            "butterfly", "abstract",
            "wallpaper", "biplane",
            "oldtimer", "warplane"
        ]
    },
    "space": {
        "triggers": [
            "space", "satellite",
            "astronaut", "rocket"
        ],
        "anchors": [
            "space", "satellite",
            "rocket", "astronaut",
            "spacecraft", "planet",
            "orbit", "nasa"
        ],
        "queries": [
            "space rocket",
            "earth orbit",
            "space satellite",
            "astronaut space",
            "rocket launch",
            "space station"
        ],
        "reject": [
            "wallpaper", "office",
            "parking", "empty room"
        ]
    },
    "robotics": {
        "triggers": [
            "robot", "robots", "robotics"
        ],
        "anchors": [
            "robot", "robots", "robotics",
            "robotic", "automation"
        ],
        "queries": [
            "industrial robot",
            "robotic arm",
            "robot factory",
            "humanoid robot",
            "robot automation"
        ],
        "reject": [
            "wallpaper", "cartoon",
            "toy", "abstract"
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
        r"\b" + re.escape(phrase.lower()) + r"\b",
        text.lower()
    ))


def unique(items):
    return list(dict.fromkeys(
        str(x).strip() for x in items if x
    ))


def profile_for(item):

    topic = str(item.get("topic", ""))
    title = str(item.get("title", ""))

    keywords = item.get("visual_keywords", [])

    if isinstance(keywords, str):
        keywords = [keywords]

    combined = topic + " " + title

    for name, profile in PROFILES.items():

        if any(
            contains(combined, trigger)
            for trigger in profile["triggers"]
        ):

            return {
                "name": name,
                "anchors": profile["anchors"],
                "queries": unique(
                    profile["queries"] + keywords
                ),
                "reject": profile["reject"]
            }

    anchors = sorted(words(combined))

    queries = keywords + [topic, title]

    queries += [
        " ".join(
            w for w in re.findall(
                r"[a-zA-Z0-9]+", str(q)
            )
            if w.lower() not in STOP
        )
        for q in keywords
    ]

    return {
        "name": "general",
        "anchors": anchors,
        "queries": unique(queries),
        "reject": []
    }


def search(query, kind, page):

    cache_key = (query, kind, page)

    if cache_key in CACHE:
        return CACHE[cache_key]

    endpoint = "https://pixabay.com/api/"

    if kind == "video":
        endpoint += "videos/"

    params = {
        "key": KEY,
        "q": query[:100],
        "per_page": 50,
        "page": page,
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

    result = response.json().get("hits", [])

    CACHE[cache_key] = result

    return result


def relevance(hit, query, profile):

    tags = str(hit.get("tags", "")).lower()

    if any(
        contains(tags, bad)
        for bad in profile["reject"]
    ):
        return 0

    anchor_matches = sum(
        contains(tags, anchor)
        for anchor in profile["anchors"]
    )

    overlap = len(
        words(query) & words(tags)
    )

    if anchor_matches < 1:
        return 0

    if profile["name"] == "general":

        if overlap < 2 and anchor_matches < 2:
            return 0

    return anchor_matches * 10 + overlap * 5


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


def collect(item, folder, count):

    profile = profile_for(item)

    print(
        "Topic profile:", profile["name"],
        flush=True
    )

    candidates = {}
    files = []
    credits = []
    hashes = set()

    for page in range(1, MAX_PAGES + 1):

        for query in profile["queries"][:16]:

            for kind in ["video", "image"]:

                try:

                    hits = search(query, kind, page)

                    for hit in hits:

                        score = relevance(
                            hit, query, profile
                        )

                        if score <= 0:
                            continue

                        identity = (
                            kind, hit.get("id")
                        )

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

                    print(
                        "Search warning:",
                        type(error).__name__,
                        flush=True
                    )

        print(
            "Search page:", page,
            "Candidates:", len(candidates),
            flush=True
        )

        if len(candidates) >= count * 3:
            break

    pool = list(candidates.values())

    pool.sort(
        key=lambda c: (
            c["score"]
            + (12 if c["kind"] == "video" else 0)
        ),
        reverse=True
    )

    for candidate in pool:

        if len(files) >= count:
            break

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

        path = folder / (
            f"media_{len(files)}{suffix}"
        )

        try:

            download(url, path)

            digest = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()

            if digest in hashes:
                raise ValueError("Duplicate media")

            if kind == "video":

                length = duration(path)

                if length < 4:
                    raise ValueError("Clip too short")

            else:
                length = None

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
                "duration": length,
                "relevance_score": candidate["score"]
            })

            print(
                "Accepted media:",
                len(files), "/", count,
                kind,
                flush=True
            )

        except Exception as error:

            path.unlink(missing_ok=True)

            print(
                "Media rejected:",
                type(error).__name__,
                flush=True
            )

    return files, credits


def order_media(item, media, credits):

    key = "short_script" if MODE == "short" else "script"

    script = str(
        item.get(key) or item.get("script", "")
    )

    tokens = script.split()
    count = len(media)

    available = list(zip(media, credits))
    ordered = []

    for i in range(count):

        start = round(i * len(tokens) / count)
        end = round((i + 1) * len(tokens) / count)

        segment = " ".join(tokens[start:end])

        segment_words = words(segment)

        best = max(
            range(len(available)),
            key=lambda n: (
                len(
                    segment_words
                    & words(available[n][1]["tags"])
                ) * 20
                + available[n][1]["relevance_score"]
            )
        )

        source, credit = available.pop(best)

        credit["narration_segment"] = segment

        ordered.append((source, credit))

    return (
        [x[0] for x in ordered],
        [x[1] for x in ordered]
    )


def make_scene(source, target, frames, w, h, number):

    seconds = frames / FPS

    base = (
        f"scale={w}:{h}:"
        "force_original_aspect_ratio=increase,"
        f"crop={w}:{h}"
    )

    if source.suffix == ".jpg":

        zoom = (
            "min(1.02+on*0.0005,1.15)"
            if number % 2 == 0
            else "max(1.15-on*0.0005,1.02)"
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

        length = duration(source)

        slowdown = max(
            1.0, seconds / length
        )

        filters = (
            base
            + f",setpts={slowdown:.6f}*PTS"
            + f",fps={FPS},setsar=1"
            + ",tpad=stop_mode=clone:stop_duration=0.25"
        )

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

    if duration(target) + 0.08 < seconds:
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

        headline = "POWER FROM EARTH'S HEAT"

    headline = textwrap.fill(
        headline[:48],
        width=19,
        break_long_words=False
    )

    lines = headline.splitlines()

    fontsize = min(
        65,
        max(
            30,
            int(1050 / max(
                len(line) for line in lines
            ))
        )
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
        "drawbox=x=50:y=390:w=12:h=260:"
        "color=0xFFB000:t=fill,"
        f"drawtext=fontfile={FONT}:"
        f"textfile={textfile}:expansion=none:"
        f"fontsize={fontsize}:fontcolor=white:"
        "borderw=3:bordercolor=black:"
        "shadowx=3:shadowy=3:"
        "x=85:y=390:line_spacing=10,"
        f"drawtext=fontfile={FONT}:"
        "text='TRENDPULSE GLOBAL':"
        "fontsize=25:fontcolor=white:"
        "box=1:boxcolor=black@0.65:"
        "boxborderw=10:x=50:y=45"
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

        minimum = math.ceil(
            total / MAX_SCENE_TIME
        )

        if len(media) < minimum:

            raise RuntimeError(
                f"Not enough suitable media: "
                f"{len(media)}/{minimum}"
            )

        media, credits = order_media(
            item, media, credits
        )

        actual_count = len(media)

        scene_time = total / actual_count

        print(
            "Adaptive scene duration:",
            round(scene_time, 2),
            flush=True
        )

        total_frames = math.ceil(total * FPS)

        scenes = []

        for n, source in enumerate(media):

            start = round(
                n * total_frames / actual_count
            )

            end = round(
                (n + 1) * total_frames / actual_count
            )

            frames = max(1, end - start)

            scene = folder / f"scene_{n}.mp4"

            make_scene(
                source, scene, frames, w, h, n
            )

            scenes.append(scene)

            print(
                "Rendered:",
                len(scenes), "/", actual_count,
                flush=True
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

        if duration(target) + 0.15 < total:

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
            "Changes: cropped, resized, "
            "color adjusted and timing adapted."
            for c in credits
        )

        details = dict(item)

        details.update({
            "version": VERSION,
            "media_credits": credit_text,
            "review_required": True,
            "unique_scenes": len(scenes),
            "requested_scenes": count,
            "adaptive_scene_duration": round(
                scene_time, 2
            ),
            "duration_seconds": round(total, 2),
            "video_scenes": sum(
                c["kind"] == "video"
                for c in credits
            ),
            "image_scenes": sum(
                c["kind"] == "image"
                for c in credits
            ),
            "visual_verification": "keyword_filtered"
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

            print(
                "Producing:",
                item.get("title", ""),
                flush=True
            )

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
        "No video produced with suitable media"
    )


if __name__ == "__main__":
    main()
