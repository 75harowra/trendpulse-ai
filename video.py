import os
import json
import math
import re
import hashlib
import subprocess
import tempfile
import textwrap

from pathlib import Path
import requests

VERSION = "12.1 Cinematic Stable"

KEY = os.getenv("PIXABAY_API_KEY", "").strip()
MODE = os.getenv("UPLOAD_MODE", "long").strip()

SHORT = MODE == "short"
FPS = 30
W, H = (1080, 1920) if SHORT else (1920, 1080)

OUT = Path("videos")
OUT.mkdir(exist_ok=True)

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

SESSION = requests.Session()
CACHE = {}
USED = set()
HASHES = set()
FINGERPRINTS = []

STOP = set("""
the a an and or of in on to for with
from is are was were be been being
this that it its as by at how what
why when where can could would should
video footage image illustration
technology science background
modern advanced new system process
power future world people work working
amazing incredible engineering concept
innovation equipment discover explained
using used make makes made through
behind inside today many different
energy machine industrial digital
electronic electric
""".split())

DOMAINS = {
    "satellite": (
        "satellite spacecraft orbit",
        "casino traffic astrology"
    ),
    "elevator": (
        "elevator lift",
        "escalator traffic windmill ski ropeway"
    ),
    "geothermal": (
        "geothermal geyser",
        "windmill solar cooking kitchen"
    ),
    "gpu": (
        "gpu graphics microchip processor",
        "casino gambling television"
    ),
    "ram": (
        "ram memory motherboard",
        "sheep animal truck car"
    ),
    "aircraft": (
        "aircraft airplane aviation airliner",
        "traffic train boat"
    ),
    "airplane": (
        "aircraft airplane aviation airliner",
        "traffic train boat"
    ),
    "battery": (
        "battery lithium",
        "drum music"
    ),
    "solar": (
        "solar photovoltaic",
        "windmill casino"
    ),
    "submarine": (
        "submarine submersible",
        "airplane traffic"
    ),
    "train": (
        "train railway locomotive",
        "airplane casino"
    ),
    "robot": (
        "robot robotic robotics",
        "cartoon toy"
    )
}


def ff(args):

    subprocess.run(
        [
            "ffmpeg", "-y",
            "-loglevel", "error",
            "-filter_threads", "2"
        ] + args,
        check=True,
        timeout=1200
    )


def duration(path):

    return float(subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1",
        str(path)
    ], timeout=30))


def words(text):

    result = set()

    for word in re.findall(
        r"[a-z0-9]+", str(text).lower()
    ):

        if len(word) < 2 or word in STOP:
            continue

        if word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "y"

        elif (
            word.endswith("s")
            and len(word) > 4
            and not word.endswith(("ss", "ics"))
        ):
            word = word[:-1]

        if word not in STOP:
            result.add(word)

    return result


def search(query, kind):

    query = " ".join(str(query).split())[:100]

    if not query:
        return []

    cache_key = (query.lower(), kind)

    if cache_key in CACHE:
        return CACHE[cache_key]

    url = "https://pixabay.com/api/"

    if kind == "video":
        url += "videos/"

    params = {
        "key": KEY,
        "q": query,
        "per_page": 40,
        "safesearch": "true"
    }

    if kind == "image":
        params.update({
            "image_type": "photo",
            "min_width": 1000
        })

    try:

        response = SESSION.get(
            url,
            params=params,
            timeout=(8, 20)
        )

        response.raise_for_status()
        hits = response.json().get("hits", [])

    except requests.HTTPError as error:

        status = error.response.status_code

        if status in (401, 403, 429):
            raise RuntimeError(
                f"Pixabay API error: {status}"
            ) from None

        hits = []

    except requests.RequestException:
        hits = []

    CACHE[cache_key] = hits

    return hits


def download(url, target):

    if not url.startswith("https://"):
        raise ValueError("Invalid media URL")

    with SESSION.get(
        url,
        stream=True,
        timeout=(8, 35)
    ) as response:

        response.raise_for_status()
        size = 0

        with target.open("wb") as file:

            for chunk in response.iter_content(65536):

                size += len(chunk)

                if size > 80 * 1024 * 1024:
                    raise ValueError("Asset too large")

                file.write(chunk)

    if size < 1024:
        raise ValueError("Incomplete download")


def fingerprint(path, position=0):

    data = subprocess.check_output([
        "ffmpeg", "-v", "error",
        "-ss", str(position),
        "-i", str(path),
        "-vf", "scale=9:8,format=gray",
        "-frames:v", "1",
        "-f", "rawvideo", "pipe:1"
    ], timeout=30)

    if len(data) < 72:
        raise ValueError("Invalid frame")

    return sum(
        int(
            data[y * 9 + x]
            > data[y * 9 + x + 1]
        ) << (y * 8 + x)
        for y in range(8)
        for x in range(8)
    )


def candidates(scene, topic):

    anchors = words(topic)
    visual = words(scene.get("visual_description", ""))
    narration = words(scene.get("narration", ""))

    required = set(anchors)

    rejected = {
        "cartoon", "casino", "gambling",
        "wallpaper", "advertisement"
    }

    domain_name = ""

    for domain, rules in DOMAINS.items():

        if domain in anchors:

            domain_name = domain
            required = words(rules[0])
            rejected.update(words(rules[1]))
            break

    if not required:
        required = visual | narration

    primary = domain_name or next(
        (
            token for token in sorted(anchors)
            if token in required
        ),
        sorted(required)[0] if required else topic
    )

    raw = scene.get("search_queries", [])

    if isinstance(raw, str):
        raw = [raw]

    if not isinstance(raw, list):
        raw = []

    queries = []

    for query in raw[:3]:

        if not isinstance(query, str):
            continue

        if words(query) & required:
            queries.append(query)
        else:
            queries.append(f"{primary} {query}")

    queries.extend([
        primary,
        topic
    ])

    queries = list(dict.fromkeys(queries))[:5]

    pool = {}

    for kind in ("video", "image"):

        for query in queries:

            query_words = words(query)

            for hit in search(query, kind):

                ident = (kind, hit.get("id"))

                if ident in USED:
                    continue

                tags = words(hit.get("tags", ""))

                if tags & rejected:
                    continue

                anchor_match = len(tags & required)

                if not anchor_match:
                    continue

                visual_match = len(
                    tags & (visual - required)
                )

                voice_match = len(
                    tags & (narration - required)
                )

                query_match = len(tags & query_words)

                if not query_match:
                    continue

                if domain_name == "satellite":

                    unwanted = {
                        "moon", "galaxy", "nebula"
                    }

                    if tags & (unwanted - visual - narration):
                        continue

                quality = 0

                if kind == "video":

                    length = hit.get("duration", 0)

                    if length < 4:
                        continue

                    resolution = max(
                        (
                            max(
                                v.get("width", 0),
                                v.get("height", 0)
                            )
                            for v in hit.get(
                                "videos", {}
                            ).values()
                            if isinstance(v, dict)
                        ),
                        default=0
                    )

                    if resolution < 1280:
                        continue

                    quality = 140

                    if resolution >= 1920:
                        quality += 40

                    if length >= 8:
                        quality += 25

                score = (
                    anchor_match * 180
                    + visual_match * 220
                    + voice_match * 130
                    + query_match * 40
                    + quality
                )

                if visual_match == 0 and voice_match == 0:
                    score -= 100

                previous = pool.get(ident)

                if previous is None or score > previous[0]:

                    pool[ident] = (
                        score, kind, hit, query
                    )

            strong = sum(
                value[0] >= 500
                for value in pool.values()
                if value[1] == kind
            )

            if strong >= 18:
                break

    results = sorted(
        pool.values(),
        key=lambda value: value[0],
        reverse=True
    )

    print(
        "V12.1 Smart Director:",
        len(results),
        "candidates",
        flush=True
    )

    return results


def select_asset(pool, folder, index, seconds):

    for score, kind, hit, query in pool[:40]:

        ident = (kind, hit.get("id"))

        if ident in USED:
            continue

        if kind == "video":

            if hit.get("duration", 0) < seconds / 1.15:
                continue

            options = [
                v for v in hit.get("videos", {}).values()
                if isinstance(v, dict)
                and v.get("url")
                and v.get("size", 0) <= 80 * 1024 * 1024
            ]

            if not options:
                continue

            options.sort(
                key=lambda v: (
                    min(
                        max(
                            v.get("width", 0),
                            v.get("height", 0)
                        ),
                        1920
                    ),
                    -v.get("size", 0)
                ),
                reverse=True
            )

            url = options[0]["url"]

        else:
            url = hit.get("largeImageURL")

        if not url:
            continue

        suffix = ".mp4" if kind == "video" else ".jpg"
        path = folder / f"asset_{index}{suffix}"

        try:

            download(url, path)

            digest = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()

            if digest in HASHES:
                raise ValueError("Duplicate asset")

            positions = [0]

            if kind == "video":

                length = duration(path)

                if length < seconds / 1.15:
                    raise ValueError("Short footage")

                positions = [
                    length * 0.15,
                    length * 0.50,
                    length * 0.80
                ]

            fingerprints = [
                fingerprint(path, p)
                for p in positions
            ]

            if any(
                (fp ^ old).bit_count() <= 7
                for fp in fingerprints
                for old in FINGERPRINTS
            ):
                raise ValueError("Similar footage")

            USED.add(ident)
            HASHES.add(digest)
            FINGERPRINTS.extend(fingerprints)

            return path, {
                "provider": "Pixabay",
                "asset_id": hit.get("id"),
                "author": hit.get("user", ""),
                "page": hit.get("pageURL") or (
                    "https://pixabay.com/"
                    f"{'videos' if kind == 'video' else 'photos'}/"
                    f"{hit.get('id')}/"
                ),
                "license": "Pixabay Content License",
                "license_url": (
                    "https://pixabay.com/service/license-summary/"
                ),
                "kind": kind,
                "query": query,
                "tags": hit.get("tags", ""),
                "sha256": digest,
                "relevance_score": score
            }

        except Exception as error:

            path.unlink(missing_ok=True)

            print(
                "Rejected:",
                type(error).__name__,
                flush=True
            )

    return None


def create_fallback(scene, topic, folder, index):

    path = folder / f"graphic_{index}.jpg"

    headline = textwrap.fill(
        str(topic).upper()[:90],
        width=22 if SHORT else 30
    )

    summary = textwrap.fill(
        " ".join(
            str(scene.get("narration", "")).split()[:18]
        ),
        width=26 if SHORT else 46
    )

    title_file = folder / f"title_{index}.txt"
    body_file = folder / f"body_{index}.txt"

    title_file.write_text(headline, encoding="utf-8")
    body_file.write_text(summary, encoding="utf-8")

    filt = (
        f"drawbox=x={int(W*0.08)}:"
        f"y={int(H*0.24)}:"
        f"w={int(W*0.84)}:h=6:"
        "color=0x38BDF8:t=fill,"
        f"drawtext=fontfile={FONT}:"
        f"textfile={title_file}:"
        "expansion=none:"
        f"fontsize={52 if SHORT else 64}:"
        "fontcolor=white:"
        "x=(w-tw)/2:"
        f"y={int(H*0.29)}:"
        "line_spacing=12,"
        f"drawtext=fontfile={FONT}:"
        f"textfile={body_file}:"
        "expansion=none:"
        f"fontsize={36 if SHORT else 42}:"
        "fontcolor=0xCBD5E1:"
        "x=(w-tw)/2:"
        f"y={int(H*0.52)}:"
        "line_spacing=14"
    )

    ff([
        "-f", "lavfi",
        "-i", f"color=c=0x081525:s={W}x{H}",
        "-vf", filt,
        "-frames:v", "1",
        "-q:v", "2",
        str(path)
    ])

    return path, {
        "provider": "TrendPulse Global",
        "asset_id": f"graphic_{index}",
        "author": "TrendPulse Global",
        "page": "",
        "license": "Original text graphic",
        "license_url": "",
        "kind": "graphic",
        "query": topic,
        "tags": topic,
        "relevance_score": 0
    }


def render_clip(path, target, frames):

    seconds = frames / FPS

    base = (
        f"scale={W}:{H}:"
        "force_original_aspect_ratio=increase,"
        f"crop={W}:{H},setsar=1"
    )

    input_args = ["-i", str(path)]

    if path.suffix.lower() in (
        ".jpg", ".jpeg", ".png"
    ):

        filt = (
            f"scale={W*2}:{H*2}:"
            "force_original_aspect_ratio=increase,"
            f"crop={W*2}:{H*2},"
            "zoompan="
            "z='min(1.0+on*0.00055,1.10)':"
            "x='iw/2-iw/zoom/2':"
            "y='ih/2-ih/zoom/2':"
            f"d={frames}:s={W}x{H}:fps={FPS},"
            "setsar=1"
        )

    else:

        length = duration(path)

        slow = min(
            1.15,
            max(1.0, seconds / length)
        )

        start = max(
            0,
            (length - seconds / slow) * 0.35
        )

        input_args = [
            "-ss", str(start),
            "-i", str(path)
        ]

        filt = (
            base
            + f",setpts={slow}*(PTS-STARTPTS)"
            + f",fps={FPS}"
            + ",tpad=stop_mode=clone:stop_duration=0.25"
        )

    filt += (
        ",eq=contrast=1.035:"
        "saturation=1.045"
    )

    ff(
        input_args + [
            "-vf", filt,
            "-frames:v", str(frames),
            "-an",
            "-c:v", "libx264",
            "-threads", "2",
            "-preset", "veryfast",
            "-crf", "19",
            "-pix_fmt", "yuv420p",
            str(target)
        ]
    )

    if duration(target) + 0.12 < seconds:
        raise RuntimeError("Incomplete clip")


def thumbnail(item, path, folder, index):

    headline = str(
        item.get("thumbnail_text")
        or item.get("title")
        or "DISCOVER THE SCIENCE"
    ).upper()

    headline = " ".join(headline.split()[:5])[:48]
    headline = textwrap.fill(headline, width=18)

    title_file = folder / "thumbnail_title.txt"
    title_file.write_text(headline, encoding="utf-8")

    size = min(
        88,
        1100 // max(
            1,
            max(
                map(len, headline.splitlines()),
                default=1
            )
        )
    )

    filt = (
        "scale=1280:720:"
        "force_original_aspect_ratio=increase,"
        "crop=1280:720,"
        "eq=contrast=1.10:saturation=1.10,"
        "drawbox=x=0:y=320:w=iw:h=400:"
        "color=black@0.70:t=fill,"
        "drawbox=x=60:y=365:w=130:h=8:"
        "color=0x38BDF8:t=fill,"
        f"drawtext=fontfile={FONT}:"
        f"textfile={title_file}:"
        "expansion=none:"
        f"fontsize={size}:"
        "fontcolor=white:"
        "borderw=2:"
        "x=60:y=400:"
        "line_spacing=8"
    )

    ff([
        "-i", str(path),
        "-vf", filt,
        "-frames:v", "1",
        "-q:v", "2",
        str(OUT / f"thumbnail_{index}.jpg")
    ])


def render(index, item):

    prefix = "short" if SHORT else "video"
    name = f"{prefix}_{index}"

    audio = Path(f"audio/{name}.mp3")
    srt = Path(f"subtitles/{name}.srt")
    timing_file = Path(f"audio/{name}_timing.json")

    for path in (audio, srt, timing_file):

        if not path.exists() or not path.stat().st_size:
            raise RuntimeError(f"Missing file: {path}")

    timing = json.loads(
        timing_file.read_text(encoding="utf-8")
    )

    scenes = timing["scenes"]
    total = duration(audio)

    if not scenes or total <= 0:
        raise RuntimeError("Invalid timeline")

    if SHORT and total > 180:
        raise RuntimeError("Short too long")

    if timing.get("mode") != MODE:
        raise RuntimeError("Incorrect timeline mode")

    if abs(scenes[-1]["end_seconds"] - total) > 0.25:
        raise RuntimeError("Timeline mismatch")

    topic = str(item.get("topic") or item["title"])

    USED.clear()
    HASHES.clear()
    FINGERPRINTS.clear()

    print("Producing:", topic, flush=True)

    with tempfile.TemporaryDirectory() as tmp:

        folder = Path(tmp)

        clips = []
        credits = []
        assets = []

        frame_cursor = 0
        clip_index = 0
        total_frames = math.ceil(total * FPS)

        for i, scene in enumerate(scenes, 1):

            end_frame = (
                total_frames
                if i == len(scenes)
                else round(scene["end_seconds"] * FPS)
            )

            scene_frames = end_frame - frame_cursor

            if scene_frames <= 0:
                raise RuntimeError("Invalid scene length")

            count = max(
                1,
                math.ceil(
                    scene_frames / FPS
                    / (4.5 if SHORT else 6)
                )
            )

            print(
                f"Searching scene {i}/{len(scenes)}",
                flush=True
            )

            pool = candidates(scene, topic)

            for part in range(count):

                clip_index += 1

                start = (
                    frame_cursor
                    + round(part * scene_frames / count)
                )

                end = (
                    frame_cursor
                    + round(
                        (part + 1) * scene_frames / count
                    )
                )

                seconds = (end - start) / FPS

                target = (
                    folder / f"clip_{clip_index:03d}.mp4"
                )

                selected = select_asset(
                    pool, folder, clip_index, seconds
                )

                if selected is not None:

                    path, credit = selected

                    try:

                        render_clip(
                            path, target, end - start
                        )

                    except Exception as error:

                        print(
                            "Render rejected:",
                            type(error).__name__,
                            flush=True
                        )

                        target.unlink(missing_ok=True)
                        selected = None

                if selected is None:

                    print(
                        "Using original graphic",
                        flush=True
                    )

                    path, credit = create_fallback(
                        scene, topic, folder, clip_index
                    )

                    render_clip(
                        path, target, end - start
                    )

                credit.update({
                    "scene_id": i,
                    "start_seconds": start / FPS,
                    "end_seconds": end / FPS,
                    "narration": scene["narration"]
                })

                clips.append(target)
                credits.append(credit)
                assets.append((path, credit))

                print(
                    "Scene:", i,
                    "Clip:", clip_index,
                    "Type:", credit["kind"],
                    flush=True
                )

            frame_cursor = end_frame

        if not clips:
            raise RuntimeError("No clips generated")

        concat = folder / "concat.txt"

        concat.write_text(
            "\n".join(
                f"file '{p.as_posix()}'"
                for p in clips
            ),
            encoding="utf-8"
        )

        combined = folder / "combined.mp4"

        ff([
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat),
            "-c", "copy",
            str(combined)
        ])

        local_srt = folder / "captions.srt"
        local_srt.write_bytes(srt.read_bytes())

        filt = (
            f"drawtext=fontfile={FONT}:"
            "text='TRENDPULSE GLOBAL':"
            "fontsize=28:"
            "fontcolor=white:"
            "box=1:"
            "boxcolor=black@0.45:"
            "boxborderw=8:x=30:y=30,"
            f"drawtext=fontfile={FONT}:"
            "text='Illustrative footage':"
            "fontsize=18:"
            "fontcolor=white:"
            "box=1:"
            "boxcolor=black@0.4:"
            "x=30:y=80,"
            f"subtitles={local_srt}:"
            "force_style='FontSize=18,"
            "Outline=2,Bold=1,"
            "Alignment=2,"
            f"MarginV={65 if SHORT else 22}'"
        )

        target = OUT / f"{name}.mp4"

        print("Final cinematic rendering", flush=True)

        ff([
            "-i", str(combined),
            "-i", str(audio),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-vf", filt,
            "-c:v", "libx264",
            "-threads", "2",
            "-preset", "veryfast",
            "-crf", "19",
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
            assets,
            key=lambda a: a[1]["relevance_score"]
        )

        thumbnail(
            item,
            best[0],
            folder,
            index
        )

        credit_text = "\n\n".join(
            f"Author: {c['author']}\n"
            f"Source: {c['page']}\n"
            f"License: {c['license']}\n"
            f"{c['license_url']}\n"
            "Changes: cropping, resizing and color."
            for c in credits
        )

        video_count = sum(
            c["kind"] == "video"
            for c in credits
        )

        image_count = sum(
            c["kind"] == "image"
            for c in credits
        )

        graphic_count = sum(
            c["kind"] == "graphic"
            for c in credits
        )

        details = dict(
            item,
            version=VERSION,
            media_credits=credit_text,
            review_required=True,
            unique_scenes=len(clips),
            narration_scenes=len(scenes),
            duration_seconds=round(total, 2),
            video_scenes=video_count,
            image_scenes=image_count,
            graphic_scenes=graphic_count,
            video_percentage=round(
                video_count / len(clips) * 100,
                1
            ),
            resolution=f"{W}x{H}",
            fps=FPS,
            captions_added=True,
            timing_method="actual_audio_duration",
            visual_verification="domain_keyword_multiframe_hash",
            visual_ai_verified=False
        )

        for label, data in (
            ("details", details),
            ("sources", credits)
        ):

            (OUT / f"{label}_{index}.json").write_text(
                json.dumps(
                    data,
                    indent=2,
                    ensure_ascii=False
                ),
                encoding="utf-8"
            )

        (OUT / f"credits_{index}.txt").write_text(
            credit_text,
            encoding="utf-8"
        )

        print(
            "SUCCESS:",
            target,
            flush=True
        )

        print(
            "Videos:", video_count,
            "Images:", image_count,
            "Graphics:", graphic_count,
            flush=True
        )

        if graphic_count / len(clips) > 0.25:

            print(
                "WARNING: High graphic percentage. "
                "Manual review recommended.",
                flush=True
            )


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

    topics = data.get("selected_topics", [])

    if not topics:
        raise RuntimeError("No topics available")

    print(VERSION, MODE, flush=True)

    for index, item in enumerate(topics, 1):

        try:

            render(index, item)

        except Exception:

            for prefix, suffix in [
                ("video", "mp4"),
                ("short", "mp4"),
                ("thumbnail", "jpg"),
                ("details", "json"),
                ("sources", "json"),
                ("credits", "txt")
            ]:

                (OUT / f"{prefix}_{index}.{suffix}").unlink(
                    missing_ok=True
                )

            raise

    print("PRODUCTION SUCCESS", flush=True)


if __name__ == "__main__":
    main()
