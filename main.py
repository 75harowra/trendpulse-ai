
import json
import re
import html
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

VERSION = "9.0 Global Smart Research"
CHANNEL = "TrendPulse Global"
LANGUAGE = "English"
VIDEOS_PER_DAY = 1
SHORTS_PER_DAY = 2
VIDEO_DURATION = "3-5 minutes"
MAX_TRENDS = 40

REGIONS = ["US", "GB", "CA", "AU", "IN"]

SEARCHES = [
    "science discovery",
    "computer technology",
    "artificial intelligence",
    "semiconductor processor",
    "space exploration",
    "aviation engineering",
    "robotics technology",
    "renewable energy",
    "battery technology",
    "industrial engineering"
]

BLOCKED = re.compile(
    r"\b(betting|gambling|casino|sportsbook|"
    r"football|soccer|cricket|basketball|"
    r"black friday|coupon|discount|"
    r"celebrity|lottery|wager)\b",
    re.I
)

SCIENCE = re.compile(
    r"\b(science|technology|computer|"
    r"processor|chip|semiconductor|"
    r"artificial intelligence|robot|"
    r"space|rocket|satellite|astronomy|"
    r"aircraft|airplane|aviation|"
    r"engineering|energy|battery|"
    r"solar|quantum|nuclear|physics|"
    r"telescope|electric|printing|"
    r"research|discovery)\w*\b",
    re.I
)


def normalize(text):

    text = str(text or "").lower()

    return re.sub(
        r"[^a-z0-9]+", " ", text
    ).strip()


def clean(text):

    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)

    return " ".join(text.split())


def fetch(url):

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/rss+xml, application/xml"
        }
    )

    with urllib.request.urlopen(
        request, timeout=25
    ) as response:

        return ET.fromstring(
            response.read(5000000)
        )


def get_text(element, name):

    for child in element:

        if child.tag.split("}")[-1] == name:

            return clean(child.text)

    return ""


def google_trends(region):

    url = (
        "https://trends.google.com/"
        "trending/rss?geo=" + region
    )

    root = fetch(url)
    results = []

    for item in root.findall("./channel/item"):

        topic = clean(
            item.findtext("title", "")
        )

        articles = []

        for news in item:

            if news.tag.split("}")[-1] != "news_item":
                continue

            link = get_text(
                news, "news_item_url"
            )

            if not link.startswith("https://"):
                continue

            articles.append({
                "title": get_text(
                    news, "news_item_title"
                ),
                "url": link,
                "source": get_text(
                    news, "news_item_source"
                ),
                "snippet": get_text(
                    news, "news_item_snippet"
                ),
                "published_at": get_text(
                    news, "news_item_pubdate"
                ),
                "region": region
            })

        results.append((topic, articles))

    return results


def google_news(query):

    params = urllib.parse.urlencode({
        "q": query + " when:3d",
        "hl": "en-US",
        "gl": "US",
        "ceid": "US:en"
    })

    url = (
        "https://news.google.com/rss/search?"
        + params
    )

    root = fetch(url)
    results = []

    for item in root.findall("./channel/item")[:8]:

        title = clean(
            item.findtext("title", "")
        )

        source = clean(
            item.findtext("source", "")
        )

        link = item.findtext("link", "").strip()

        if not link.startswith("https://"):
            continue

        topic = title

        if source and title.endswith(" - " + source):

            topic = title[
                :-(len(source) + 3)
            ].strip()

        results.append((
            topic,
            [{
                "title": title,
                "url": link,
                "source": source,
                "snippet": clean(
                    item.findtext("description", "")
                ),
                "published_at": clean(
                    item.findtext("pubDate", "")
                ),
                "region": "GLOBAL"
            }]
        ))

    return results


def load_history():

    path = Path("upload_history.json")

    if not path.exists():
        return set()

    try:

        data = json.loads(
            path.read_text(encoding="utf-8")
        )

        seen = set()

        for item in data.values():

            if not isinstance(item, dict):
                continue

            for field in (
                "title", "topic",
                "long_title", "short_title"
            ):

                key = normalize(
                    item.get(field, "")
                )

                if key:
                    seen.add(key)

        return seen

    except Exception as error:

        raise RuntimeError(
            "Invalid upload history"
        ) from error


def duplicate(topic, seen):

    key = normalize(topic)

    if not key:
        return True

    for old in seen:

        if key == old:
            return True

        if SequenceMatcher(
            None, key, old
        ).ratio() >= 0.85:

            return True

    return False


def priority(topic, articles):

    score = 0

    weights = {
        "computer": 8,
        "processor": 8,
        "semiconductor": 8,
        "chip": 7,
        "robot": 7,
        "artificial intelligence": 7,
        "engineering": 6,
        "space": 6,
        "aviation": 6,
        "aircraft": 6,
        "rocket": 6,
        "quantum": 6,
        "battery": 5,
        "energy": 5,
        "science": 4,
        "technology": 4
    }

    text = topic.lower()

    for word, weight in weights.items():

        if word in text:
            score += weight

    sources = {
        a.get("source", "").lower()
        for a in articles
        if a.get("source")
    }

    score += min(len(sources), 5) * 3

    return score


def safe_search(task):

    kind, value = task

    try:

        if kind == "trends":
            results = google_trends(value)
        else:
            results = google_news(value)

        print(
            "SUCCESS:", kind, value,
            "Results:", len(results),
            flush=True
        )

        return results

    except Exception as error:

        print(
            "WARNING:", kind, value,
            type(error).__name__,
            flush=True
        )

        return []


def main():

    print("=" * 50)
    print("TrendPulse Global Research V" + VERSION)
    print("=" * 50)

    history = load_history()

    tasks = [
        ("trends", region)
        for region in REGIONS
    ]

    tasks += [
        ("news", query)
        for query in SEARCHES
    ]

    collected = []

    with ThreadPoolExecutor(
        max_workers=5
    ) as executor:

        for results in executor.map(
            safe_search, tasks
        ):

            collected.extend(results)

    candidates = {}

    for topic, articles in collected:

        if not topic or BLOCKED.search(topic):
            continue

        if not SCIENCE.search(topic):
            continue

        if duplicate(topic, history):
            continue

        key = normalize(topic)

        if key not in candidates:

            candidates[key] = {
                "topic": topic,
                "articles": []
            }

        existing = candidates[key]["articles"]

        urls = {
            a["url"] for a in existing
        }

        for article in articles:

            if BLOCKED.search(
                article.get("title", "")
            ):
                continue

            if article["url"] not in urls:

                existing.append(article)
                urls.add(article["url"])

    ranked = sorted(
        candidates.values(),
        key=lambda item: priority(
            item["topic"],
            item["articles"]
        ),
        reverse=True
    )

    topics = []
    news_sources = {}
    selected_keys = set()

    for item in ranked:

        topic = item["topic"]

        if duplicate(topic, selected_keys):
            continue

        if not item["articles"]:
            continue

        topics.append(topic)

        selected_keys.add(
            normalize(topic)
        )

        news_sources[topic] = item["articles"][:5]

        if len(topics) >= MAX_TRENDS:
            break

    total_sources = sum(
        len(articles)
        for articles in news_sources.values()
    )

    report = {
        "version": VERSION,
        "channel": CHANNEL,
        "language": LANGUAGE,
        "duration": VIDEO_DURATION,
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "topics": topics,
        "news_sources": news_sources,
        "regions": REGIONS,
        "videos_per_day": VIDEOS_PER_DAY,
        "shorts_per_day": SHORTS_PER_DAY,
        "status": "research_pending",
        "source_verification": "rss_metadata_only",
        "review_required": True
    }

    temp = Path("trends.tmp.json")

    temp.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    temp.replace(Path("trends.json"))

    print("=" * 50)
    print("SUCCESS: Global Smart Research")
    print("Trending topics:", len(topics))
    print("News sources:", total_sources)
    print("Saved to trends.json")

    if not topics:

        print(
            "WARNING: No suitable news. "
            "Writer will use educational topics."
        )

    print("=" * 50)


if __name__ == "__main__":
    main()
