
import os
import json
import re
import hashlib
from pathlib import Path
from datetime import datetime, timezone
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

VERSION = "4.2 V10 Safe Upload"

MODE = os.getenv("UPLOAD_MODE", "long").strip()
PRIVACY = os.getenv("YOUTUBE_PRIVACY", "public")

MAX_DESCRIPTION = 4900

if MODE not in ("long", "short"):
    raise RuntimeError("Invalid upload mode")

FOLDER = Path("videos")
HISTORY = Path("upload_history.json")

history = json.loads(
    HISTORY.read_text(encoding="utf-8")
)

if not isinstance(history, dict):
    raise RuntimeError("Invalid upload history")


def normalize(value):

    value = str(value).lower()

    value = re.sub(r"#shorts\b", "", value)

    value = re.sub(
        r"\be[\s-]*bikes?\b",
        "electric bicycle",
        value
    )

    return re.sub(
        r"[^a-z0-9]+", " ", value
    ).strip()


def url_key(value):

    parts = urlsplit(value)

    return (
        parts.netloc.lower()
        + parts.path.rstrip("/")
    )


def file_hash(path):

    digest = hashlib.sha256()

    with path.open("rb") as file:

        for chunk in iter(
            lambda: file.read(1048576), b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def save_history():

    temp = HISTORY.with_suffix(".tmp")

    temp.write_text(
        json.dumps(
            history,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    temp.replace(HISTORY)


def clean_text(value):

    return (
        str(value or "")
        .replace("<", "")
        .replace(">", "")
        .replace("\x00", "")
        .strip()
    )


def byte_length(value):

    return len(value.encode("utf-8"))


def truncate(value, limit):

    if limit <= 0:
        return ""

    if byte_length(value) <= limit:
        return value

    return (
        value.encode("utf-8")[:limit]
        .decode("utf-8", errors="ignore")
        .rstrip()
    )


def build_description(item, index, sources):

    field = (
        "short_description"
        if MODE == "short"
        else "description"
    )

    original = clean_text(
        item.get(field, "")
    )

    hashtags = [
        clean_text(tag)
        for tag in item.get("hashtags", [])
    ][:5]

    sections = []

    if sources:

        sections.append(
            "Scientific and reference sources:\n"
            + "\n".join(sources)
        )

    sections.append(
        "Illustrative footage. "
        "Stock visuals are used for illustration."
    )

    credit_file = FOLDER / f"sources_{index}.json"

    credits = []

    if credit_file.exists():

        records = json.loads(
            credit_file.read_text(
                encoding="utf-8"
            )
        )

        for record in records:

            author = clean_text(
                record.get("author", "")
            )

            page = clean_text(
                record.get("page", "")
            )

            line = " - ".join(
                x for x in [author, page] if x
            )

            if line:
                credits.append(line)

        credits = list(
            dict.fromkeys(credits)
        )

    if credits:

        sections.append(
            "Media credits: Pixabay\n"
            "Pixabay Content License\n"
            "https://pixabay.com/service/license-summary/\n"
            + "\n".join(credits)
        )

    elif item.get("media_credits"):

        sections.append(
            "Media credits:\n"
            + clean_text(
                item["media_credits"]
            )
        )

    if hashtags:

        sections.append(
            " ".join(hashtags)
        )

    footer = "\n\n".join(sections)

    if byte_length(footer) > MAX_DESCRIPTION:

        raise ValueError(
            "Required sources and credits exceed "
            "description limit"
        )

    available = (
        MAX_DESCRIPTION
        - byte_length(footer)
        - 2
    )

    summary = truncate(
        original,
        available
    )

    description = "\n\n".join(
        x for x in [summary, footer] if x
    )

    if byte_length(description) > MAX_DESCRIPTION:

        raise RuntimeError(
            "Description validation failed"
        )

    print(
        "Description:",
        byte_length(description),
        "bytes",
        flush=True
    )

    return description


credentials = Credentials(
    token=None,
    refresh_token=os.environ[
        "YOUTUBE_REFRESH_TOKEN"
    ].strip(),
    token_uri="https://oauth2.googleapis.com/token",
    client_id=os.environ[
        "YOUTUBE_CLIENT_ID"
    ].strip(),
    client_secret=os.environ[
        "YOUTUBE_CLIENT_SECRET"
    ].strip()
)

credentials.refresh(Request())

youtube = build(
    "youtube",
    "v3",
    credentials=credentials,
    cache_discovery=False
)

channels = youtube.channels().list(
    part="snippet,contentDetails",
    mine=True
).execute().get("items", [])

expected = os.getenv(
    "YOUTUBE_CHANNEL_TITLE",
    "Strange Earth"
)

expected_id = os.getenv(
    "YOUTUBE_CHANNEL_ID", ""
).strip()

matches = [
    c for c in channels
    if (
        c["id"] == expected_id
        if expected_id
        else c["snippet"]["title"] == expected
    )
]

if len(matches) != 1:

    raise RuntimeError(
        "Wrong YouTube channel"
    )

channel = matches[0]

print(
    "Connected:",
    channel["snippet"]["title"]
)
print("Connected channel ID:", channel["id"], flush=True)
print("Connected channel handle:", channel["snippet"].get("customUrl", ""), flush=True)

published = set()
used_sources = set()

for entry in history.values():

    if not isinstance(entry, dict) or not entry.get("video_id"):
        continue

    for field in [
        "title",
        "topic",
        "short_title",
        "long_title"
    ]:

        value = normalize(
            entry.get(field, "")
        )

        if value:
            published.add(value)

    for url in entry.get("sources", []):

        if isinstance(url, str):
            used_sources.add(url_key(url))


playlist = channel[
    "contentDetails"
]["relatedPlaylists"]["uploads"]

page_token = None
live_titles = {}

while True:

    response = youtube.playlistItems().list(
        part="snippet",
        playlistId=playlist,
        maxResults=50,
        pageToken=page_token
    ).execute()

    for item in response.get("items", []):

        title = normalize(
            item["snippet"].get("title", "")
        )

        if title:
            published.add(title)
            video_id = item["snippet"].get("resourceId", {}).get("videoId")
            if video_id:
                live_titles[video_id] = {"title": item["snippet"]["title"]}

    page_token = response.get("nextPageToken")

    if not page_token:
        break


if os.getenv("UPLOAD_CHECK_ONLY") == "1":
    Path("youtube_titles.json").write_text(json.dumps(live_titles), encoding="utf-8")
    print("YouTube connection and live duplicate history verified:", len(live_titles))
    raise SystemExit(0)


def duplicate(value):

    key = normalize(value)

    if not key:
        return True

    stop = {
        "how", "why", "what", "the",
        "a", "an", "and", "to", "of",
        "works", "work", "explained",
        "basics", "shorts", "is", "are"
    }

    tokens = set(key.split()) - stop

    for old in published:

        if key == old:
            return True

        if SequenceMatcher(
            None, key, old
        ).ratio() >= 0.82:
            return True

        previous = set(old.split()) - stop

        union = tokens | previous
        overlap = tokens & previous

        if union and len(overlap) >= 2:

            if len(overlap) / len(union) >= 0.75:
                return True

    return False


prefix = (
    "short" if MODE == "short"
    else "video"
)

print("TrendPulse Upload", VERSION)
print("Mode:", MODE)
print("Known titles:", len(published))

for metadata in sorted(
    FOLDER.glob("details_*.json")
):

    index = metadata.stem.split("_")[-1]

    video = FOLDER / f"{prefix}_{index}.mp4"

    if not video.exists():
        continue

    if video.stat().st_size == 0:
        continue

    item = json.loads(
        metadata.read_text(
            encoding="utf-8"
        )
    )

    minimum_ratio = 90 if MODE == "short" else 80
    if not (
        item.get("quality_gate_passed") is True
        and item.get("scene_metadata_gate") is True
        and item.get("category") in {"Space", "Seas and Oceans", "Forests", "Deserts", "Seas", "Oceans"}
        and item.get("audio_verified") is True
        and item.get("captions_added") is True
        and item.get("video_percentage", 0) >= minimum_ratio
    ):
        raise RuntimeError("Refusing upload: V10 quality gate failed")

    topic = clean_text(
        item.get("topic", "")
    )

    if MODE == "short":

        title = clean_text(
            item.get("short_title", "")
        )

    else:

        title = clean_text(
            item.get("title", "")
        )

    if not topic or not title:
        continue

    if MODE == "short":

        title = re.sub(
            r"#shorts\b",
            "",
            title,
            flags=re.IGNORECASE
        ).strip()

        title = title[:92].rstrip()
        title += " #Shorts"

    else:

        title = title[:100].rstrip()

    digest = file_hash(video)

    if digest in history:

        print("Skipped duplicate file")
        continue

    if duplicate(title) or duplicate(topic):

        print(
            "Skipped duplicate topic:",
            topic
        )

        continue

    sources = [
        url for url in item.get("sources", [])
        if isinstance(url, str)
        and url.startswith("https://")
    ]

    sources = list(
        dict.fromkeys(sources)
    )

    if any(
        url_key(url) in used_sources
        for url in sources
    ):

        print("Skipped duplicate sources")
        continue

    try:

        description = build_description(
            item,
            index,
            sources
        )

    except ValueError as error:

        print(
            "Skipped:",
            str(error)
        )

        continue

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": "28",
            "defaultLanguage": "en"
        },
        "status": {
            "privacyStatus": PRIVACY,
            "selfDeclaredMadeForKids": False
        }
    }

    print(
        "Uploading:",
        title,
        flush=True
    )

    result = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=MediaFileUpload(
            str(video),
            mimetype="video/mp4",
            resumable=True
        )
    ).execute(num_retries=0)

    video_id = result["id"]
    actual_privacy = result.get("status", {}).get("privacyStatus", "unknown")

    history[digest] = {
        "video_id": video_id,
        "title": title,
        "topic": topic,
        "long_title": item.get("title", ""),
        "short_title": item.get("short_title", ""),
        "sources": sources,
        "privacy": actual_privacy,
        "requested_privacy": PRIVACY,
        "published": actual_privacy == "public",
        "mode": MODE,
        "published_at": datetime.now(
            timezone.utc
        ).isoformat()
    }

    save_history()

    if actual_privacy != PRIVACY:
        raise RuntimeError(
            f"YouTube saved video {video_id} with privacy {actual_privacy}, "
            f"not requested {PRIVACY}. Check YouTube API restrictions."
        )

    thumbnail = (
        FOLDER / f"thumbnail_{index}.jpg"
    )

    if MODE == "long" and thumbnail.exists():

        try:

            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(
                    str(thumbnail),
                    mimetype="image/jpeg"
                )
            ).execute()

        except Exception as error:

            print(
                "Thumbnail warning:",
                type(error).__name__
            )

    print("SUCCESS: YouTube upload; privacy:", actual_privacy)
    print("Video ID:", video_id)

    print(
        "VIDEO URL:",
        f"https://youtu.be/{video_id}"
    )

    print("Upload history saved")

    break

else:

    raise RuntimeError(
        "No eligible video uploaded. "
        "Check duplicate and description logs."
    )

