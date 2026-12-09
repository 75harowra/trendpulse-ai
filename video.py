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
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

VERSION = "13.0 Cinematic Quality Control"

KEY = os.getenv("PIXABAY_API_KEY", "").strip()
MODE = os.getenv("UPLOAD_MODE", "long").strip()

SHORT = MODE == "short"
FPS = 30
W, H = (1080, 1920) if SHORT else (1920, 1080)

MIN_VIDEO_RATIO = 0.80
MAX_BYTES = 80 * 1024 * 1024

OUT = Path("videos")
OUT.mkdir(exist_ok=True)

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

SESSION = requests.Session()

SESSION.mount(
    "https://",
    HTTPAdapter(
        max_retries=Retry(
            total=2,
            backoff_factor=1,
            status_forcelist=[500, 502, 503, 504]
        )
    )
)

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
future world people work working
amazing incredible engineering concept
innovation discover explained
using used make makes made through
behind inside today many different
""".split())

PROFILES = {
    "braking": [
        "electric car",
        "car braking",
        "car wheel",
        "electric motor",
        "car battery",
        "hybrid car",
        "car dashboard"
    ],
    "hybrid": [
        "hybrid car",
        "electric vehicle",
        "car engine",
        "electric motor",
        "car battery"
    ],
    "satellite": [
        "satellite",
        "spacecraft",
        "earth orbit",
        "space station"
    ],
    "aircraft": [
        "airplane",
        "jet engine",
        "aircraft cockpit",
        "aviation"
    ],
    "airplane": [
        "airplane",
        "jet engine",
        "aircraft cockpit",
        "aviation"
    ],
    "gpu": [
        "graphics card",
        "computer chip",
        "processor",
        "motherboard"
    ],
    "ram": [
        "computer memory",
        "motherboard",
        "computer hardware"
    ],
    "geothermal": [
        "geothermal",
        "geyser",
        "geothermal power plant"
    ],
    "solar": [
        "solar panels",
        "solar farm",
        "photovoltaic"
    ],
    "battery": [
        "battery",
        "lithium battery",
        "battery cells"
    ],
    "robot": [
        "industrial robot",
        "robotic arm",
        "automation"
    ],
    "train": [
        "train",
        "railway",
        "locomotive"
    ],
    "elevator": [
        "elevator",
        "elevator shaft",
        "lift"
    ],
    "submarine": [
        "submarine",
        "submersible"
    ]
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

    return float(
        subprocess.check_output(
            [
                "ffprobe",
                "-v", "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                str(path)
            ],
            timeout=30
        )
    )


def tokens(text):

    result = []

    for word in re.findall(
        r"[a-z0-9]+",
        str(text).lower()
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
            result.append(word)

    return list(dict.fromkeys(result))


def words(text):

    return set(tokens(text))


def search(query, kind):

    query = " ".join(
        str(query).split()
    )[:100]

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
            "min_width": 1280
        })

    try:

        response = SESSION.get(
            url,
            params=params,
            timeout=(8, 25)
        )

        response.raise_for_status()

        hits = response.json().get("hits", [])

    except requests.HTTPError as error:

        status = error.response.status_code

        raise RuntimeError(
            f"Pixabay API error: {status}"
        ) from None

    except requests.RequestException as error:

        raise RuntimeError(
            "Pixabay connection failed: "
            + type(error).__name__
        ) from None

    CACHE[cache_key] = hits

    print(
        f"Search {kind}: {query} -> {len(hits)}",
        flush=True
    )

    return hits


def download(url, target):

    if not url.startswith("https://"):
        raise ValueError("Invalid media URL")

    with SESSION.get(
        url,
        stream=True,
        timeout=(8, 40)
    ) as response:

        response.raise_for_status()

        size = 0

        with target.open("wb") as file:

            for chunk in response.iter_content(65536):

                size += len(chunk)

                if size > MAX_BYTES:
                    raise ValueError("Asset too large")

                file.write(chunk)

    if size < 1024:
        raise ValueError("Incomplete download")


def fingerprint(path, position=0):

    data = subprocess.check_output(
        [
            "ffmpeg",
            "-v", "error",
            "-ss", str(position),
            "-i", str(path),
            "-vf", "scale=9:8,format=gray",
            "-frames:v", "1",
            "-f", "rawvideo",
            "pipe:1"
        ],
        timeout=30
    )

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


def build_queries(scene, topic):

    anchors = words(topic)

    visual = str(
        scene.get("visual_description", "")
    )

    narration = str(
        scene.get("narration", "")
    )

    raw = scene.get("search_queries", [])

    if isinstance(raw, str):
        raw = [raw]

    if not isinstance(raw, list):
        raw = []

    profile = []

    for domain, queries in PROFILES.items():

        if domain in anchors:

            profile = queries
            break

    required = set(anchors)

    for query in profile:
        required.update(words(query))

    queries = []

    for query in raw[:4]:

        if isinstance(query, str):

            queries.append(query)

            simplified = tokens(query)

            if simplified:
                queries.append(
                    " ".join(simplified[:3])
                )

    visual_tokens = tokens(visual)

    if visual_tokens:

        queries.append(
            " ".join(visual_tokens[:3])
        )

    scene_words = words(visual + " " + narration)

    ranked_profile = sorted(
        profile,
        key=lambda q: len(
            words(q) & scene_words
        ),
        reverse=True
    )

    queries.extend(ranked_profile)

    queries.append(
        " ".join(tokens(topic)[:3])
    )

    if not required:
        required = scene_words

    queries = [
        q.strip()
        for q in queries
        if q.strip()
    ]

    return (
        list(dict.fromkeys(queries))[:14],
        required
    )


def candidates(scene, topic, kind):

    queries, required = build_queries(
        scene, topic
    )

    visual = words(
        scene.get("visual_description", "")
    )

    narration = words(
        scene.get("narration", "")
    )

    rejected = {
        "casino",
        "gambling",
        "wallpaper",
        "advertisement",
        "cartoon"
    }

    pool = {}

    for query in queries:

        query_words = words(query)

        for hit in search(query, kind):

            ident = (kind, hit.get("id"))

            if ident in USED:
                continue

            tags = words(
                hit.get("tags", "")
            )

            if tags & rejected:
                continue

            anchor_match = len(tags & required)

            visual_match = len(tags & visual)

            voice_match = len(tags & narration)

            query_match = len(tags & query_words)

            if not anchor_match or not query_match:
                continue

            quality = 0

            if kind == "video":

                length = hit.get("duration", 0)

                if length < 3:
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

                quality = 150

                if resolution >= 1920:
                    quality += 50

                if length >= 8:
                    quality += 25

            score = (
                anchor_match * 120
                + visual_match * 240
                + voice_match * 160
                + query_match * 100
                + quality
            )

            previous = pool.get(ident)

            if previous is None or score > previous[0]:

                pool[ident] = (
                    score,
                    kind,
                    hit,
                    query
                )

        if len(pool) >= 60:
            break

    return sorted(
        pool.values(),
        key=lambda value: value[0],
        reverse=True
    )


def select_asset(pool, folder, index, seconds):

    for score, kind, hit, query in pool:

        ident = (kind, hit.get("id"))

        if ident in USED:
            continue

        if kind == "video":

            if hit.get("duration", 0) < seconds / 1.15:
                continue

            options = [
                v
                for v in hit.get("videos", {}).values()
                if isinstance(v, dict)
                and v.get("url")
                and v.get("size", 0) <= MAX_BYTES
                and max(
                    v.get("width", 0),
                    v.get("height", 0)
                ) >= 1280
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

        asset_id = hit.get("id")

        path = folder / (
            f"asset_{index}_{kind}_{asset_id}{suffix}"
        )

        USED.add(ident)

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

            for old_group in FINGERPRINTS:

                matches = sum(
                    any(
                        (fp ^ old).bit_count() <= 5
                        for old in old_group
                    )
                    for fp in fingerprints
                )

                if matches == len(fingerprints):
                    raise ValueError("Similar footage")

            HASHES.add(digest)

            FINGERPRINTS.append(fingerprints)

            return path, {
                "provider": "Pixabay",
                "asset_id": asset_id,
                "author": hit.get("user", ""),
                "page": hit.get("pageURL") or (
                    "https://pixabay.com/"
                    + (
                        "videos/"
                        if kind == "video"
                        else "photos/"
                    )
                    + str(asset_id)
                    + "/"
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
                "Asset rejected:",
                type(error).__name__,
                flush=True
            )

    return None


def render_clip(path, target, frames):

    seconds = frames / FPS

    if path.suffix.lower() in (
        ".jpg", ".jpeg", ".png"
    ):

        input_args = [
            "-i", str(path)
        ]

        filt = (
            f"scale={W*2}:{H*2}:"
            "force_original_aspect_ratio=increase,"
            f"crop={W*2}:{H*2},"
            "zoompan="
            "z='min(1.0+on*0.00065,1.12)':"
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
            (length - seconds / slow) * 0.30
        )

        input_args = [
            "-ss", str(start),
            "-i", str(path)
        ]

        filt = (
            f"scale={W}:{H}:"
            "force_original_aspect_ratio=increase,"
            f"crop={W}:{H},"
            "setsar=1,"
            f"setpts={slow}*(PTS-STARTPTS),"
            f"fps={FPS},"
            "tpad=stop_mode=clone:stop_duration=0.25"
        )

    filt += (
        ",eq=contrast=1.045:"
        "saturation=1.06:"
        "brightness=-0.005"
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

    if duration(target) + 0.10 < seconds:

        raise RuntimeError(
            "Incomplete cinematic clip"
        )


def thumbnail(item, path, folder, index):

    headline = str(
        item.get("thumbnail_text")
        or item.get("title")
        or "DISCOVER THE SCIENCE"
    ).upper()

    headline = " ".join(
        headline.split()[:5]
    )[:48]

    headline = textwrap.fill(
        headline,
        width=18
    )

    title_file = folder / "thumbnail_title.txt"

    title_file.write_text(
        headline,
        encoding="utf-8"
    )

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
        "drawbox=x=0:y=350:w=iw:h=370:"
        "color=black@0.65:t=fill,"
        "drawbox=x=60:y=375:w=130:h=8:"
        "color=0x38BDF8:t=fill,"
        f"drawtext=fontfile={FONT}:"
        f"textfile={title_file}:"
        "expansion=none:"
        f"fontsize={size}:"
        "fontcolor=white:"
        "borderw=2:"
        "x=60:y=410:"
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

    timing_file = Path(
        f"audio/{name}_timing.json"
    )

    for path in (audio, srt, timing_file):

        if not path.exists() or not path.stat().st_size:

            raise RuntimeError(
                f"Missing file: {path}"
            )

    timing = json.loads(
        timing_file.read_text(
            encoding="utf-8"
        )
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

    topic = str(
        item.get("topic") or item["title"]
    )

    USED.clear()
    HASHES.clear()
    FINGERPRINTS.clear()

    print(
        "Producing:", topic,
        flush=True
    )

    with tempfile.TemporaryDirectory() as tmp:

        folder = Path(tmp)

        clips = []
        credits = []
        assets = []

        frame_cursor = 0
        clip_index = 0

        total_frames = math.ceil(total * FPS)

        video_frames = 0
        image_frames = 0

        for i, scene in enumerate(scenes, 1):

            end_frame = (
                total_frames
                if i == len(scenes)
                else round(
                    scene["end_seconds"] * FPS
                )
            )

            scene_frames = end_frame - frame_cursor

            if scene_frames <= 0:

                raise RuntimeError(
                    "Invalid scene length"
                )

            count = max(
                1,
                math.ceil(
                    scene_frames / FPS
                    / (3.5 if SHORT else 4.5)
                )
            )

            print(
                f"Searching scene {i}/{len(scenes)}",
                flush=True
            )

            video_pool = candidates(
                scene,
                topic,
                "video"
            )

            image_pool = None

            for part in range(count):

                clip_index += 1

                start = (
                    frame_cursor
                    + round(
                        part * scene_frames / count
                    )
                )

                end = (
                    frame_cursor
                    + round(
                        (part + 1)
                        * scene_frames / count
                    )
                )

                frames = end - start

                seconds = frames / FPS

                target = folder / (
                    f"clip_{clip_index:03d}.mp4"
                )

                selected = None

                while True:

                    selected = select_asset(
                        video_pool,
                        folder,
                        clip_index,
                        seconds
                    )

                    if selected is None:
                        break

                    path, credit = selected

                    try:

                        render_clip(
                            path,
                            target,
                            frames
                        )

                        break

                    except Exception as error:

                        print(
                            "Render rejected:",
                            type(error).__name__,
                            flush=True
                        )

                        target.unlink(missing_ok=True)

                        selected = None

                if selected is None:

                    if (
                        image_frames + frames
                        > total_frames * (1 - MIN_VIDEO_RATIO)
                    ):

                        raise RuntimeError(
                            "QUALITY CONTROL: "
                            f"Insufficient video footage "
                            f"at scene {i}, clip {clip_index}"
                        )

                    if image_pool is None:

                        image_pool = candidates(
                            scene,
                            topic,
                            "image"
                        )

                    while True:

                        selected = select_asset(
                            image_pool,
                            folder,
                            clip_index,
                            seconds
                        )

                        if selected is None:
                            break

                        path, credit = selected

                        try:

                            render_clip(
                                path,
                                target,
                                frames
                            )

                            break

                        except Exception:

                            target.unlink(missing_ok=True)

                            selected = None

                if selected is None:

                    raise RuntimeError(
                        "QUALITY CONTROL: "
                        f"No suitable media for scene {i}"
                    )

                path, credit = selected

                if credit["kind"] == "video":

                    video_frames += frames

                else:

                    image_frames += frames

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

        ratio = video_frames / total_frames

        if ratio < MIN_VIDEO_RATIO:

            raise RuntimeError(
                "QUALITY CONTROL: "
                "Video footage below 80%"
            )

        print(
            f"QUALITY PASSED: {ratio:.1%} video",
            flush=True
        )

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

        local_srt.write_bytes(
            srt.read_bytes()
        )

        filt = (
            f"drawtext=fontfile={FONT}:"
            "text='TRENDPULSE GLOBAL':"
            f"fontsize={26 if SHORT else 28}:"
            "fontcolor=white@0.90:"
            "borderw=2:"
            "bordercolor=black@0.7:"
            "x=30:y=30,"
            f"drawtext=fontfile={FONT}:"
            "text='Illustrative footage':"
            "fontsize=18:"
            "fontcolor=white:"
            "borderw=1:"
            "x=30:y=68,"
            f"subtitles={local_srt}:"
            "force_style='"
            "FontName=DejaVu Sans,"
            f"FontSize={13 if SHORT else 18},"
            "PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H00000000,"
            "Outline=2,"
            "Shadow=1,"
            "Bold=1,"
            "Alignment=2,"
            f"MarginL={28 if SHORT else 35},"
            f"MarginR={28 if SHORT else 35},"
            f"MarginV={65 if SHORT else 25}'"
        )

        target = OUT / f"{name}.mp4"

        print(
            "Final cinematic rendering",
            flush=True
        )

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
            "-af",
            "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-t", str(total),
            "-movflags", "+faststart",
            str(target)
        ])

        if duration(target) + 0.15 < total:

            raise RuntimeError(
                "Incomplete final video"
            )

        best = max(
            assets,
            key=lambda a: (
                a[1]["kind"] == "video",
                a[1]["relevance_score"]
            )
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

        details = dict(
            item,
            version=VERSION,
            media_credits=credit_text,
            review_required=True,
            quality_gate_passed=True,
            unique_scenes=len(clips),
            narration_scenes=len(scenes),
            duration_seconds=round(total, 2),
            video_scenes=video_count,
            image_scenes=image_count,
            graphic_scenes=0,
            video_percentage=round(ratio * 100, 1),
            resolution=f"{W}x{H}",
            fps=FPS,
            captions_added=True,
            timing_method="actual_audio_duration",
            visual_verification="keyword_multiframe_hash",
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
            "SUCCESS:", target,
            flush=True
        )

        print(
            "Video percentage:",
            round(ratio * 100, 1),
            flush=True
        )

        print(
            "Videos:", video_count,
            "Images:", image_count,
            "Graphics: 0",
            flush=True
        )


def cleanup(index):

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


def main():

    if not KEY:

        raise RuntimeError(
            "Missing PIXABAY_API_KEY"
        )

    if MODE not in ("long", "short"):

        raise RuntimeError(
            "Invalid UPLOAD_MODE"
        )

    data = json.loads(
        Path("scripts.json").read_text(
            encoding="utf-8"
        )
    )

    topics = data.get(
        "selected_topics", []
    )

    if not topics:

        raise RuntimeError(
            "No topics available"
        )

    print(
        VERSION, MODE,
        flush=True
    )

    for index, item in enumerate(topics, 1):

        cleanup(index)

        try:

            render(index, item)

        except Exception:

            cleanup(index)

            raise

    print(
        "PRODUCTION SUCCESS",
        flush=True
    )


if __name__ == "__main__":
    main()
