
import os
import json
import math
import re
import hashlib
import subprocess
import tempfile
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

VERSION = "15.4 Reserved Documentary Footage"
KEY = os.getenv("PIXABAY_API_KEY", "").strip()
MODE = os.getenv("UPLOAD_MODE", "long").strip()

SHORT = MODE == "short"
FPS = 30
W, H = (1080, 1920) if SHORT else (1920, 1080)

MIN_VIDEO_RATIO = 0.90 if SHORT else 0.80
ALLOWED_CATEGORIES = {"Space", "Seas and Oceans", "Forests", "Deserts", "Seas", "Oceans", "Impossible Survivors"}
MAX_BYTES = 80 * 1024 * 1024

OUT = Path("videos")
OUT.mkdir(exist_ok=True)

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

SESSION = requests.Session()
SESSION.mount(
    "https://",
    HTTPAdapter(max_retries=Retry(
        total=2,
        backoff_factor=1,
        status_forcelist=[500, 502, 503, 504]
    ))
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
technology science background modern
advanced new system process future
world people work working amazing
incredible engineering concept
innovation discover explained using
used make makes made through behind
inside today many different
""".split())

PROFILES = {
    "moon": [
        "moon craters",
        "lunar surface",
        "moon close up"
    ],
    "saturn": [
        "saturn planet",
        "saturn rings"
    ],
    "mars": [
        "mars planet",
        "mars landscape"
    ],
    "jupiter": [
        "jupiter planet",
        "jupiter atmosphere"
    ],
    "galaxy": [
        "galaxy",
        "spiral galaxy"
    ],
    "nebula": [
        "nebula",
        "star forming nebula"
    ],
    "comet": [
        "comet space",
        "comet tail"
    ],
    "eclipse": [
        "lunar eclipse",
        "blood moon"
    ],
    "aurora": [
        "aurora borealis",
        "northern lights"
    ],
    "coral": [
        "coral reef",
        "reef fish"
    ],
    "wave": [
        "ocean waves",
        "waves breaking"
    ],
    "jellyfish": [
        "jellyfish underwater"
    ],
    "whale": [
        "humpback whale",
        "whale underwater"
    ],
    "turtle": [
        "sea turtle",
        "turtle underwater"
    ],
    "kelp": [
        "kelp forest",
        "underwater kelp"
    ],
    "octopus": [
        "octopus underwater",
        "octopus camouflage"
    ],
    "shark": [
        "shark underwater"
    ],
    "dolphin": [
        "dolphin underwater"
    ],
    "rainforest": [
        "tropical rainforest",
        "rainforest canopy"
    ],
    "redwood": [
        "redwood forest",
        "redwood trees"
    ],
    "fungi": [
        "forest fungi",
        "forest mushrooms"
    ],
    "canopy": [
        "forest canopy",
        "tree canopy"
    ],
    "mangrove": [
        "mangrove forest",
        "mangrove roots"
    ],
    "woodpecker": [
        "woodpecker tree"
    ],
    "boreal": [
        "boreal forest",
        "snowy forest"
    ],
    "dune": [
        "sand dunes",
        "desert dunes"
    ],
    "camel": [
        "camel desert",
        "camel dunes"
    ],
    "cacti": [
        "desert cactus",
        "cactus closeup"
    ],
    "fox": [
        "fennec fox",
        "desert fox"
    ],
    "sandstorm": [
        "desert sandstorm",
        "blowing sand"
    ],
    "namib": [
        "namib desert",
        "namib dunes"
    ]
}


def ff(args):
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-filter_threads", "2",
         "-filter_complex_threads", "2"] + args,
        check=True,
        timeout=1200
    )


def probe(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_streams", "-show_format",
        "-of", "json", str(path)
    ], timeout=30))


def duration(path):
    return float(probe(path)["format"]["duration"])


def tokens(text):
    result = []
    for word in re.findall(r"[a-z0-9]+", str(text).lower()):
        if len(word) < 2 or word in STOP:
            continue
        if word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "y"
        elif (
            word.endswith("s")
            and len(word) > 3
            and not word.endswith(("ss", "ics", "us"))
        ):
            word = word[:-1]
        if word not in STOP:
            result.append(word)
    return list(dict.fromkeys(result))


def words(text):
    return set(tokens(text))


def search(query, kind):
    query = " ".join(query.split())[:100]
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
            "min_width": 720,
            "min_height": 720
        })

    try:
        response = SESSION.get(
            url, params=params, timeout=(8, 25)
        )
        response.raise_for_status()
        hits = response.json().get("hits", [])

    except requests.HTTPError as error:
        status = error.response.status_code
        if status in (400, 401, 403, 429):
            raise RuntimeError(
                f"Pixabay API error: {status}"
            ) from None
        return []

    except requests.RequestException:
        print("Temporary search failure", flush=True)
        return []

    CACHE[cache_key] = hits
    print(f"{kind}: {query} -> {len(hits)}", flush=True)
    return hits


def download(url, target):
    if not url.startswith("https://"):
        raise ValueError("Invalid media URL")

    size = 0

    with SESSION.get(
        url, stream=True, timeout=(8, 40)
    ) as response:
        response.raise_for_status()

        with target.open("wb") as file:
            for chunk in response.iter_content(65536):
                size += len(chunk)
                if size > MAX_BYTES:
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
        int(data[y * 9 + x] > data[y * 9 + x + 1])
        << (y * 8 + x)
        for y in range(8)
        for x in range(8)
    )


def orientation(width, height):
    if width <= 0 or height <= 0:
        return 0
    ratio = (width / height) / (W / H)
    return round(min(ratio, 1 / ratio) * 300)


def video_options(hit):
    options = [
        v for v in hit.get("videos", {}).values()
        if isinstance(v, dict)
        and v.get("url")
        and v.get("size", 0) <= MAX_BYTES
        and min(v.get("width", 0), v.get("height", 0)) >= 540
        and max(v.get("width", 0), v.get("height", 0)) >= 1280
    ]

    return sorted(
        options,
        key=lambda v: (
            orientation(v["width"], v["height"]),
            min(v["width"] / W, v["height"] / H, 1.5),
            -v.get("size", 0)
        ),
        reverse=True
    )


def build_queries(scene, topic):
    # No generic profiles or topic-only fallback: search the exact scene.
    raw = scene.get("search_queries", [])
    visual = words(scene.get("visual_description", ""))
    narration = words(scene.get("narration", ""))
    queries = []
    for query in raw if isinstance(raw, list) else []:
        if not isinstance(query, str):
            continue
        q = words(query)
        if len(q) >= 1 and q & (visual | narration):
            queries.append(query.strip())
    return list(dict.fromkeys(queries)), visual | narration


GENERIC_TAGS = set("nature landscape outdoor sky water beautiful blue green travel scenery background view aerial summer sun earth night day light road car vehicle technology climate change weather fog mist sunrise morning sunset".split())
OFF_TOPIC_TAGS = set("casino gambling wallpaper cartoon car automobile vehicle highway motor engine factory industrial street city traffic turbine airport airplane vacation umbrella figurine googly miniature craft handmade decoration whimsical toy artificial fake plastic sculpture ornament cartoon".split())


def scene_match(tags, query_words, visual, narration, single_species=False):
    # Require two exact query concepts, including one non-generic concept
    # supported by the actual scene. Metadata is not a vision model.
    shared = tags & query_words
    specific = query_words - GENERIC_TAGS
    # All concrete query concepts must be present in source tags;
    # broad weather/location words alone never qualify.
    return (len(shared) >= (1 if single_species else 2) and bool(specific & (visual | narration))
            and specific <= tags
            and len(shared) >= math.ceil(len(query_words) * 0.75)
            and not bool(tags & OFF_TOPIC_TAGS))


def candidates(scene, topic, kind, category, species_pattern=None):
    if category == "Impossible Survivors" and not species_pattern:
        raise ValueError("Missing exact species identity for visual selection")
    queries, required = build_queries(scene, topic)

    visual = words(scene.get("visual_description", ""))
    narration = words(scene.get("narration", ""))

    pool = {}

    for query in queries:
        query_words = words(query)

        for hit in search(query, kind):
            ident = (kind, hit.get("id"))

            if ident in USED or not hit.get("id"):
                continue

            tags = words(hit.get("tags", ""))
            raw_tags = str(hit.get("tags", "")).lower()
            if category == "Impossible Survivors":
                normalized_tags = re.sub(r"[^a-z0-9]+", " ", raw_tags).strip()
                if not re.search(species_pattern, normalized_tags, re.I):
                    continue
            if re.search(r"\b(?:ai[- ]generated|generative ai|computer[- ]generated|3d[- ]render|cgi|green[- ]screen|chroma[- ]key|cutout|isolated|3d[- ]animation)\b", raw_tags):
                continue

            single_species = (category == "Impossible Survivors" and len(query_words) == 1 and bool(re.search(species_pattern, query, re.I)))
            if not scene_match(tags, query_words, visual, narration, single_species):
                continue
            # A desert story cannot substitute European woodlands, beaches
            # or green countryside merely because the weather matches.
            if category == "Deserts" and tags & {"forest", "woodland", "countryside", "beach", "meadow", "snow", "coastline", "seashore", "ocean", "sea", "mars", "martian", "extraterrestrial", "planetary"}:
                continue
            # Explicitly reject misleading stock tags observed during visual review.
            if "scorpion" in required and tags & {"fly", "wing", "butterfly", "moth"}:
                continue
            if (category == "Deserts" and "kangaroo" in tags
                    and "kangaroo" not in required):
                continue
            if "maple" in required and tags & {"maple syrup", "syrup", "food", "cooking", "illustration", "animation"}:
                continue
            if category == "Space" and tags & {"street", "beach", "forest", "woodland"}:
                continue
            # Require tangible subject tags, not climate/atmosphere alone.
            if not (tags & (visual | narration) - GENERIC_TAGS):
                continue

            anchor = len(tags & required)
            vm = len(tags & visual)
            nm = len(tags & narration)
            qm = len(tags & query_words)

            if not anchor or qm < (1 if single_species else 2):
                continue

            if kind == "video":
                options = video_options(hit)

                if not options or hit.get("duration", 0) < 3:
                    continue

                quality = 150 + orientation(
                    options[0]["width"],
                    options[0]["height"]
                )
            else:
                quality = orientation(
                    hit.get("imageWidth", 0),
                    hit.get("imageHeight", 0)
                )

            score = (
                anchor * 100
                + vm * 260
                + nm * 180
                + qm * 120
                + quality
            )

            old = pool.get(ident)

            if old is None or score > old[0]:
                pool[ident] = (score, kind, hit, query)

        if len(pool) >= 70:
            break

    return sorted(
        pool.values(),
        key=lambda x: x[0],
        reverse=True
    )


def preflight(item):
    """Check stock availability before committing to a script and narration."""
    if not KEY:
        raise RuntimeError("Missing PIXABAY_API_KEY for visual preflight")
    scenes = item["short_scenes" if SHORT else "scenes"]
    pools = []
    for i, scene in enumerate(scenes, 1):
        pool = candidates(scene, item["topic"], "video", item["category"], item.get("species_pattern"))
        # Approximate spoken duration; footage must be long enough and unique.
        seconds = max(3, len(scene["narration"].split()) / 2.5) if SHORT else 4.5
        choices = {(kind, hit["id"]) for _, kind, hit, _ in pool
                   if hit.get("duration", 0) >= seconds / 1.15}
        if not choices:
            raise ValueError(f"No matching footage for scene {i}: " + str(scene["search_queries"]))
        pools.append(choices)
    assignment = {}
    def assign(index, visited):
        for asset in sorted(pools[index]):
            if asset in visited:
                continue
            visited.add(asset)
            if asset not in assignment or assign(assignment[asset], visited):
                assignment[asset] = index
                return True
        return False
    for index in sorted(range(len(pools)), key=lambda n: len(pools[n])):
        if not assign(index, set()):
            raise ValueError("Not enough unique relevant footage for this script")
    print("Preflight passed: distinct matching stock clips for all scenes", flush=True)


def select_asset(pool, folder, index, seconds):
    for score, kind, hit, query in pool:
        ident = (kind, hit.get("id"))

        if ident in USED:
            continue

        if kind == "video":
            if hit.get("duration", 0) < seconds / 1.15:
                continue

            options = video_options(hit)
            if not options:
                continue

            url = options[0]["url"]
            suffix = ".mp4"
        else:
            url = hit.get("largeImageURL")
            suffix = ".jpg"

        if not url:
            continue

        path = folder / f"asset_{index}_{kind}_{hit['id']}{suffix}"

        USED.add(ident)

        try:
            download(url, path)

            digest = hashlib.sha256(path.read_bytes()).hexdigest()

            if digest in HASHES:
                raise ValueError("Duplicate media")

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

            for old in FINGERPRINTS:
                if all(
                    any((fp ^ previous).bit_count() <= 5
                        for previous in old)
                    for fp in fingerprints
                ):
                    raise ValueError("Similar footage")

            HASHES.add(digest)
            FINGERPRINTS.append(fingerprints)

            return path, {
                "provider": "Pixabay",
                "asset_id": hit["id"],
                "author": hit.get("user", ""),
                "page": hit.get("pageURL") or (
                    "https://pixabay.com/"
                    + ("videos/" if kind == "video" else "photos/")
                    + str(hit["id"]) + "/"
                ),
                "license": "Pixabay Content License",
                "license_url": "https://pixabay.com/service/license-summary/",
                "kind": kind,
                "query": query,
                "tags": hit.get("tags", ""),
                "sha256": digest,
                "relevance_score": score
            }

        except Exception as error:
            path.unlink(missing_ok=True)
            print("Asset rejected:", type(error).__name__, str(error)[:160], flush=True)

    return None


def render_clip(path, target, frames):
    seconds = frames / FPS

    if path.suffix == ".jpg":
        inputs = ["-i", str(path)]

        filt = (
            f"scale={W*2}:{H*2}:"
            "force_original_aspect_ratio=increase,"
            f"crop={W*2}:{H*2},"
            "zoompan=z='min(1+on*0.0007,1.10)':"
            "x='iw/2-iw/zoom/2':"
            "y='ih/2-ih/zoom/2':"
            f"d={frames}:s={W}x{H}:fps={FPS},"
            "setsar=1"
        )

    else:
        length = duration(path)
        slow = min(1.15, max(1.0, seconds / length))

        start = max(
            0, (length - seconds / slow) * 0.25
        )

        inputs = ["-ss", str(start), "-i", str(path)]

        stream = next(
            s for s in probe(path)["streams"]
            if s.get("codec_type") == "video"
        )

        sw = stream.get("width", W)
        sh = stream.get("height", H)

        # Full-frame crop: avoid the blurry duplicate-background effect.
        filt = (
            f"scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},setsar=1,"
        )

        filt += (
            f"setpts={slow}*(PTS-STARTPTS),"
            f"fps={FPS},"
            "tpad=stop_mode=clone:stop_duration=0.25"
        )

    filt += ",eq=contrast=1.04:saturation=1.05"

    ff(inputs + [
        "-vf", filt,
        "-frames:v", str(frames),
        "-an",
        "-c:v", "libx264",
        "-threads", "2",
        "-preset", "veryfast",
        "-crf", "19",
        "-pix_fmt", "yuv420p",
        str(target)
    ])

    if duration(target) + 0.10 < seconds:
        raise RuntimeError("Incomplete clip")


def thumbnail(item, path, folder, index):
    # Use a clean source frame, never a captioned frame from the final film.
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance

    headline = str(
        item.get("thumbnail_text")
        or item.get("title")
        or "DISCOVER THE WORLD"
    ).upper()
    headline = " ".join(headline.split()[:5])[:48].strip()
    if not headline:
        headline = "DISCOVER THE WORLD"

    frame = folder / "thumbnail_source.png"
    filters = (
        "scale=1280:720:force_original_aspect_ratio=increase,"
        "crop=1280:720"
    )
    args = ["-i", str(path)]
    if path.suffix.lower() == ".mp4":
        args += ["-ss", str(min(duration(path) * 0.35, 3.0))]
    ff(args + ["-vf", filters, "-frames:v", "1",
               "-update", "1", str(frame)])

    with Image.open(frame) as source:
        photo = source.convert("RGB")
    photo = ImageEnhance.Contrast(photo).enhance(1.08)
    photo = ImageEnhance.Color(photo).enhance(1.10)

    # A left-side gradient preserves the photograph instead of putting
    # a large opaque banner over the subject.
    gradient = Image.new("RGBA", (1280, 720))
    shade = ImageDraw.Draw(gradient)
    for x in range(1280):
        opacity = int(225 * max(0.0, 1 - x / 1000) ** 1.4)
        shade.line((x, 0, x, 720), fill=(4, 12, 23, opacity))
    canvas = Image.alpha_composite(photo.convert("RGBA"), gradient)
    draw = ImageDraw.Draw(canvas)

    colors = {
        "Forests": (114, 226, 151),
        "Seas and Oceans": (90, 212, 255),
        "Space": (177, 174, 255),
        "Cars": (255, 197, 92),
    }
    accent = colors.get(item.get("category"), (255, 204, 100))

    words = headline.split()
    candidates = [words]
    candidates += [
        [" ".join(words[:i]), " ".join(words[i:])]
        for i in range(1, len(words))
    ]
    candidates[0] = [" ".join(words)]

    choice = None
    for px in range(112, 43, -2):
        font = ImageFont.truetype(FONT, px)
        for lines in candidates:
            widths = [draw.textlength(line, font=font) for line in lines]
            if max(widths) > 745:
                continue
            score = (px, -abs(widths[0] - widths[-1]), -len(lines))
            if choice is None or score > choice[0]:
                choice = (score, font, lines)
        if choice is not None:
            break

    if choice is None:
        font = ImageFont.truetype(FONT, 44)
        lines = [headline[:24], headline[24:]]
    else:
        _, font, lines = choice

    brand_font = ImageFont.truetype(FONT, 24)
    draw.text((64, 56), "STRANGE EARTH", font=brand_font,
              fill=(235, 243, 250, 255), stroke_width=1,
              stroke_fill=(2, 8, 15, 255))
    draw.rounded_rectangle((64, 103, 169, 110), radius=3, fill=accent)
    height = int(font.size * 1.12)
    y = (720 - height * len(lines)) // 2 + 20
    for n, line in enumerate(lines):
        draw.text((64, y + n * height), line, font=font,
                  fill=accent if n == len(lines) - 1 else "white",
                  stroke_width=3, stroke_fill=(5, 12, 19, 255))

    target = OUT / f"thumbnail_{index}.jpg"
    canvas.convert("RGB").save(target, "JPEG", quality=91, optimize=True)
    if target.stat().st_size > 2_000_000:
        canvas.convert("RGB").save(target, "JPEG", quality=78, optimize=True)
    if target.stat().st_size > 2_000_000:
        raise RuntimeError("Thumbnail exceeds YouTube size limit")

def verify_final(path, expected):
    info = probe(path)

    video = next(
        (s for s in info["streams"]
         if s.get("codec_type") == "video"), None
    )

    audio = next(
        (s for s in info["streams"]
         if s.get("codec_type") == "audio"), None
    )

    if not video or not audio:
        raise RuntimeError("Missing video or audio")

    if (video["width"], video["height"]) != (W, H):
        raise RuntimeError("Incorrect resolution")

    if abs(duration(path) - expected) > 0.35:
        raise RuntimeError("Final duration mismatch")

    result = subprocess.run([
        "ffmpeg", "-hide_banner",
        "-i", str(path),
        "-vn", "-af", "volumedetect",
        "-f", "null", "-"
    ], capture_output=True, text=True,
       timeout=300, check=True)

    match = re.search(
        r"mean_volume:\s*(-?[\d.]+|-inf)\s*dB",
        result.stderr
    )

    if not match or float(match.group(1)) < -35:
        raise RuntimeError("Audio too quiet or silent")


def reserve_video_slots(slots):
    """Match remaining timeline slots to distinct available media IDs.
    Prefer scarce slots first to avoid consuming their only source early.
    Called again after a rejection with USED excluding attempted assets.
    """
    eligible = []
    for seconds, pool in slots:
        eligible.append([
            entry for entry in pool
            if (entry[1], entry[2]["id"]) not in USED
            and entry[2].get("duration", 0) >= seconds / 1.15
        ])
    occupied = {}
    def place(slot, visited):
        for entry in eligible[slot]:
            ident = (entry[1], entry[2]["id"])
            if ident in visited:
                continue
            visited.add(ident)
            if ident not in occupied or place(occupied[ident][0], visited):
                occupied[ident] = (slot, entry)
                return True
        return False
    for slot in sorted(range(len(slots)), key=lambda n: (n != 0, len(eligible[n]), n)):
        place(slot, set())
    return {slot: entry for slot, entry in occupied.values()}


def render(index, item):
    if item.get("category") not in ALLOWED_CATEGORIES:
        raise RuntimeError("Outside approved nature documentary categories")
    name = f"{'short' if SHORT else 'video'}_{index}"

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

    if timing.get("mode") != MODE:
        raise RuntimeError("Incorrect timeline mode")

    if abs(scenes[-1]["end_seconds"] - total) > 0.25:
        raise RuntimeError("Timeline mismatch")

    if SHORT and total > 60:
        raise RuntimeError("Short exceeds 60 seconds")

    if SHORT and not 30 <= total <= 40:
        print("Duration outside target:", round(total, 2))

    topic = str(item.get("topic") or item["title"])

    USED.clear()
    HASHES.clear()
    FINGERPRINTS.clear()

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)

        clips = []
        credits = []
        assets = []

        cursor = 0
        clip_index = 0
        total_frames = math.ceil(total * FPS)

        video_frames = 0
        image_frames = 0

        # Plan against exact narrated durations before selecting any clips.
        slot_specs = []
        scene_pools = []
        planning_cursor = 0
        for scene_no, planned_scene in enumerate(scenes, 1):
            end = total_frames if scene_no == len(scenes) else round(planned_scene["end_seconds"] * FPS)
            frame_count = end - planning_cursor
            parts = 1 if SHORT else max(1, math.ceil(frame_count / FPS / 4.5))
            pool = candidates(planned_scene, topic, "video", item["category"], item.get("species_pattern"))
            scene_pools.append(pool)
            for part in range(parts):
                frames = round((part + 1) * frame_count / parts) - round(part * frame_count / parts)
                slot_specs.append((frames / FPS, pool))
            planning_cursor = end
        plan = reserve_video_slots(slot_specs)
        print(f"Timeline reservations: {len(plan)}/{len(slot_specs)} unique moving clips", flush=True)

        for i, scene in enumerate(scenes, 1):
            end_frame = (
                total_frames if i == len(scenes)
                else round(scene["end_seconds"] * FPS)
            )

            scene_frames = end_frame - cursor

            if scene_frames <= 0:
                raise RuntimeError("Invalid scene length")

            count = 1 if SHORT else max(1, math.ceil(scene_frames / FPS / 4.5))

            print(f"Scene {i}/{len(scenes)}", flush=True)

            video_pool = scene_pools[i - 1]
            image_pool = None

            for part in range(count):
                clip_index += 1

                start = cursor + round(part * scene_frames / count)
                end = cursor + round((part + 1) * scene_frames / count)

                frames = end - start
                seconds = frames / FPS

                target = folder / f"clip_{clip_index:03d}.mp4"
                selected = None

                while True:
                    plan = reserve_video_slots(slot_specs[clip_index - 1:])
                    reserved = plan.get(0)
                    if reserved is None:
                        break
                    selected = select_asset([reserved], folder, clip_index, seconds)
                    if selected is None:
                        # The rejected candidate is excluded from all future reservations.
                        USED.add((reserved[1], reserved[2]["id"]))
                        continue

                    path, credit = selected

                    try:
                        render_clip(path, target, frames)
                        break
                    except Exception:
                        target.unlink(missing_ok=True)
                        selected = None

                if selected is None:
                    if clip_index == 1:
                        raise RuntimeError(
                            "Opening requires moving footage"
                        )

                    if (
                        image_frames + frames
                        > total_frames * (1 - MIN_VIDEO_RATIO) + 0.001
                    ):
                        raise RuntimeError(
                            f"Insufficient video footage at scene {i}"
                        )

                    if image_pool is None:
                        image_pool = candidates(
                            scene, topic, "image", item["category"], item.get("species_pattern")
                        )

                    while True:
                        selected = select_asset(
                            image_pool, folder,
                            clip_index, seconds
                        )

                        if selected is None:
                            break

                        path, credit = selected

                        try:
                            render_clip(path, target, frames)
                            break
                        except Exception:
                            target.unlink(missing_ok=True)
                            selected = None

                if selected is None:
                    raise RuntimeError(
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

            cursor = end_frame

        ratio = video_frames / total_frames

        if not clips or ratio + 0.000001 < MIN_VIDEO_RATIO:
            raise RuntimeError("Quality gate failed")

        concat = folder / "concat.txt"

        concat.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in clips),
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
            "text='Illustrative footage':"
            "fontsize=20:fontcolor=white@0.85:"
            "borderw=2:x=35:y=45,"
            f"subtitles={local_srt}:"
            "force_style='"
            "FontName=DejaVu Sans,"
            f"FontSize={12 if SHORT else 18},"
            "PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H00000000,"
            f"Outline={1.3 if SHORT else 2},Shadow={0.5 if SHORT else 1},Bold=1,"
            "Alignment=2,"
            f"MarginL={25 if SHORT else 35},"
            f"MarginR={35 if SHORT else 35},"
            f"MarginV={62 if SHORT else 25}'"
        )

        target = OUT / f"{name}.mp4"

        ff([
            "-i", str(combined),
            "-i", str(audio),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-vf", filt,
            "-c:v", "libx264",
            "-threads", "2",
            "-preset", "veryfast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "48000",
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-t", str(total),
            "-movflags", "+faststart",
            str(target)
        ])

        verify_final(target, total)

        best = max(
            assets,
            key=lambda a: (
                a[1].get("scene_id") == 1,
                a[1]["kind"] == "video",
                a[1]["relevance_score"]
            )
        )

        thumbnail(item, best[0], folder, index)

        credit_text = "\n\n".join(
            f"Author: {c['author']}\n"
            f"Source: {c['page']}\n"
            f"License: {c['license']}\n"
            f"{c['license_url']}\n"
            "Changes: cropping, resizing and color."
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
            video_scenes=sum(
                c["kind"] == "video" for c in credits
            ),
            image_scenes=sum(
                c["kind"] == "image" for c in credits
            ),
            graphic_scenes=0,
            video_percentage=round(ratio * 100, 1),
            resolution=f"{W}x{H}",
            fps=FPS,
            captions_added=True,
            audio_verified=True,
            timing_method="actual_audio_duration",
            visual_verification="strict_scene_metadata_and_multiframe_hash",
            scene_metadata_gate=True,
            visual_ai_verified=False
        )

        for label, data in (
            ("details", details),
            ("sources", credits)
        ):
            (OUT / f"{label}_{index}.json").write_text(
                json.dumps(data, indent=2, ensure_ascii=False),
                encoding="utf-8"
            )

        (OUT / f"credits_{index}.txt").write_text(
            credit_text, encoding="utf-8"
        )

        print("SUCCESS:", target, flush=True)
        print("VIDEO RATIO:", round(ratio * 100, 1), flush=True)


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
        raise RuntimeError("Missing PIXABAY_API_KEY")

    if MODE not in ("long", "short"):
        raise RuntimeError("Invalid UPLOAD_MODE")

    data = json.loads(
        Path("scripts.json").read_text(encoding="utf-8")
    )

    topics = data.get("selected_topics", [])

    if not topics:
        raise RuntimeError("No topics available")

    print(VERSION, MODE, flush=True)

    for index, item in enumerate(topics, 1):
        cleanup(index)

        try:
            render(index, item)
        except Exception:
            cleanup(index)
            raise

    print("PRODUCTION SUCCESS", flush=True)


if __name__ == "__main__":
    main()

