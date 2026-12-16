
import os
import json
import re
import time
import hashlib

from pathlib import Path
from datetime import datetime, timezone
from difflib import SequenceMatcher
from groq import Groq

VERSION = "11.0 Nature and Space - Rotating Topics"

MODE = os.getenv("UPLOAD_MODE", "short").strip()
MANUAL_TOPIC = os.getenv("VIDEO_TOPIC", "").strip()

SHORT = MODE == "short"

SCENE_COUNT = 6 if SHORT else 12
MIN_WORDS = 65 if SHORT else 300
MAX_WORDS = 85 if SHORT else 450
MAX_REQUESTS = 12

OUTPUT = Path("scripts.json")
TODAY = datetime.now(timezone.utc).isoformat()

client = Groq(
    api_key=os.environ["GROQ_API_KEY"].strip(),
    timeout=90,
    max_retries=0
)

BLOCKED = re.compile(
    r"\b(stock market|stocks|investors|"
    r"earnings|trading|crypto|military|"
    r"war|army|missile|weapons?|"
    r"politics|elections?|casino|"
    r"gambling|betting|football)\b",
    re.I
)

CATEGORIES = {
    "Space": [
        "Why the Moon is covered in craters",
        "What makes Saturn's rings so remarkable",
        "How stars are born in nebulae",
        "Why Mars has enormous dust storms",
        "How black holes bend light",
        "Why Jupiter has a giant red storm",
        "How comets develop glowing tails",
        "What causes a lunar eclipse",
        "How the northern lights form",
        "Why Earth has seasons",
        "How galaxies collide",
        "What happens when massive stars explode"
    ],
    "Oceans": [
        "How coral reefs support marine life",
        "Why ocean waves break near the shore",
        "How jellyfish survive without a brain",
        "How humpback whales communicate",
        "Why ocean tides rise and fall",
        "How sea turtles navigate across oceans",
        "How kelp forests shelter marine animals",
        "Why some deep sea animals glow",
        "How octopuses camouflage themselves",
        "How sharks sense their surroundings",
        "How dolphins use echolocation",
        "How ocean currents distribute heat"
    ],
    "Forests": [
        "How tropical rainforests recycle water",
        "Why redwood trees grow so tall",
        "How fungi help forest ecosystems",
        "How forest canopies create their own habitats",
        "Why deciduous trees change color in autumn",
        "How mangrove forests protect coastlines",
        "How woodpeckers find insects inside trees",
        "How seeds travel through forests",
        "How forest streams sustain wildlife",
        "How boreal forests survive harsh winters",
        "How old fallen trees nourish forest life",
        "How leafcutter ants cultivate fungi"
    ],
    "Deserts": [
        "How wind shapes sand dunes",
        "How camels survive desert heat",
        "Why desert nights can become cold",
        "How cacti store water",
        "How desert foxes stay cool",
        "How desert flash floods reshape landscapes",
        "Why salt flats form in deserts",
        "How fog sustains life in the Namib Desert",
        "How sandstorms form",
        "How desert reptiles regulate body temperature",
        "How desert wildflowers bloom after rain",
        "How desert rock arches form"
    ]
}

TOPICS = [topic for items in CATEGORIES.values() for topic in items]


def load(name):

    path = Path(name)

    if not path.exists():
        return {}

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    if not isinstance(data, dict):
        raise RuntimeError("Invalid JSON: " + name)

    return data


def norm(text):

    text = str(text or "").lower()

    replacements = {
        "graphics processing unit": "gpu",
        "graphics cards": "gpu",
        "graphics card": "gpu",
        "random access memory": "ram",
        "solid state drive": "ssd",
        "artificial intelligence": "ai"
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    text = re.sub(r"#shorts\b", "", text)
    return re.sub(
        r"[^a-z0-9]+", " ", text
    ).strip()


seen = set()
used_urls = set()

for filename in (
    "upload_history.json",
    "production_history.json",
    "youtube_titles.json"
):

    for entry in load(filename).values():

        if not isinstance(entry, dict):
            continue

        status = entry.get("status", "")
        published = entry.get("published")

        # Keep automatic production from repeating
        # unpublished videos already generated.
        # Both automatic and manual production reject known topics.

        for field in (
            "topic", "title",
            "long_title", "short_title"
        ):

            value = norm(entry.get(field))

            if value:
                seen.add(value)

        sources = entry.get("sources", [])

        if isinstance(sources, list):

            used_urls.update(
                u for u in sources
                if isinstance(u, str)
            )


def duplicate(text):

    key = norm(text)

    if not key:
        return True

    stop = {
        "how", "why", "what", "the",
        "works", "work", "explained",
        "of", "a", "an", "does",
        "is", "and", "behind"
    }

    tokens = set(key.split()) - stop

    for old in seen:

        if key == old:
            return True

        if SequenceMatcher(
            None, key, old
        ).ratio() >= 0.88:
            return True

        previous = set(old.split()) - stop
        union = tokens | previous

        if union and len(tokens & previous) >= 2:

            if len(tokens & previous) / len(union) >= 0.80:
                return True

    return False


def strings(value):

    if not isinstance(value, list):
        return []

    return list(dict.fromkeys(
        x.strip()
        for x in value
        if isinstance(x, str) and x.strip()
    ))


def category_for(topic):
    for category, items in CATEGORIES.items():
        if topic in items:
            return category
    raise RuntimeError("Topic outside documentary catalog")


def get_jobs():
    if MANUAL_TOPIC:
        matches = [topic for topic in TOPICS if norm(topic) == norm(MANUAL_TOPIC)]
        if not matches:
            raise RuntimeError("Choose an exact topic from the approved documentary catalog, or leave topic blank")
        topic = matches[0]
        if duplicate(topic):
            raise RuntimeError("Topic already exists in production or upload history")
        return [(topic, [])]

    # All four lists contain equally many distinct subjects. Prioritize
    # the least-used category and interleave fallback topics across categories.
    remaining = {
        category: [topic for topic in items if not duplicate(topic)]
        for category, items in CATEGORIES.items()
    }
    order = sorted(CATEGORIES, key=lambda category: (
        len(CATEGORIES[category]) - len(remaining[category]),
        list(CATEGORIES).index(category)
    ))
    return [
        (remaining[category][index], [])
        for index in range(max(map(len, remaining.values()), default=0))
        for category in order
        if index < len(remaining[category])
    ]


SCHEMA = {
    "title": "",
    "description": "",
    "hashtags": [],
    "thumbnail_text": "",
    "thumbnail_idea": "",
    "sources": [],
    "scenes": [
        {
            "narration": "",
            "visual_description": "",
            "search_queries": [],
            "overlay_text": ""
        }
    ]
}


def make_prompt(topic, articles):

    target = (
        "65-85 words total"
        if SHORT else
        "350-430 words total"
    )

    scene_budget = (
        "Scene 1: 11-13 narration words; scenes 2-6: 12-13 words EACH. "
        "Aim for 71-78 words total. Scene 1 must be two short sentences: "
        "a concrete opening of 5-8 words, then a short explanatory sentence."
        if SHORT else
        "Aim for 360-396 words total, about 30-33 narration words per scene. "
        "Scene 1 must begin with a concrete sentence of 5-8 words."
    )

    return f"""
Create an original professional science
documentary for TrendPulse Global.

Language: natural American English.
Topic: {topic}
Category: {category_for(topic)}
Mode: {MODE}
Stay strictly within this subject and category: space, oceans, forests or deserts.
Do not pivot to electronics, robots, factories or unrelated technology.

Return exactly {SCENE_COUNT} scenes.
Total narration: {target}.
Count only whitespace-separated words in narration, not titles or visuals.
{scene_budget}
Before returning JSON, silently count each narration and the total.
Rewrite any scene that is outside its target; do not omit a scene.

OPENING RULES:
Start immediately with a surprising,
accurate scientific fact or question.
The first narration sentence MUST contain 5-8 words and end with a period
or question mark (absolute maximum 10 words).
Never begin with "Did you know", "Imagine a world", "In this video",
"Welcome", "Hello", "Hi everyone", or "Hey everyone".
Example of a valid 6-word opening: "Light can carry information through glass."
Write a new opening specific to this topic; do not copy the example.
No introduction or channel greeting.
Show the main physical subject immediately.
Avoid vague dramatic statements.

STORY STRUCTURE:
Hook.
Scientific mechanism.
Visual demonstration.
Natural processes, behaviors or environmental significance.
Memorable conclusion.

VISUAL RULES:
Every scene must describe real,
filmable objects and actions.
Provide 2 or 3 specific stock footage
search queries per scene.
Prefer simple searchable phrases
of 2 to 5 words.
Avoid generic background footage and unrelated technology.
Use concrete natural subjects, habitats and observable phenomena.
For inaccessible astronomical or deep-sea events, use clearly identified scientific visualizations rather than claiming they are authentic camera footage.
Do not repeat the same visual concept.
Do not invent footage.

Each scene must contain:
- narration
- visual_description
- search_queries
- overlay_text of 2 to 4 words

Title maximum 65 characters.
Thumbnail text 2 to 4 words.
Description concise and informative.
Provide 3 to 5 relevant hashtags.

No invented statistics.
No unsupported scientific claims.
No financial or political news.
No military content.
No misleading clickbait.
No requests to like or subscribe.

Use established scientific principles.
Do not invent source URLs.

Return valid JSON matching:
{json.dumps(SCHEMA)}
"""


def shorten(text, maximum):

    text = " ".join(str(text).split())

    if len(text) <= maximum:
        return text

    return text[:maximum].rsplit(" ", 1)[0]


def validate(item, topic, articles):

    if not isinstance(item, dict):
        raise ValueError("Invalid JSON")

    scenes = item.get("scenes", [])

    if not isinstance(scenes, list):
        raise ValueError("Invalid scenes")

    if len(scenes) != SCENE_COUNT:
        raise ValueError(
            f"Expected {SCENE_COUNT} scenes"
        )

    cleaned = []
    used_queries = set()

    for i, scene in enumerate(scenes, 1):

        if not isinstance(scene, dict):
            raise ValueError("Invalid scene")

        narration = scene.get("narration", "")
        visual = scene.get("visual_description", "")

        if not isinstance(narration, str):
            raise ValueError("Invalid narration")

        if not isinstance(visual, str):
            raise ValueError("Invalid visual")

        narration = " ".join(narration.split())
        visual = visual.strip()

        queries = [
            q for q in strings(
                scene.get("search_queries")
            )
            if 2 <= len(q.split()) <= 7
        ][:3]

        if not narration or not visual:
            raise ValueError("Empty scene")

        if len(queries) < 2:
            raise ValueError("Missing visual queries")

        fresh = [
            q for q in queries
            if norm(q) not in used_queries
        ]

        if not fresh:
            raise ValueError("Repeated visual queries")

        used_queries.update(
            norm(q) for q in queries
        )

        cleaned.append({
            "scene_id": i,
            "narration": narration,
            "visual_description": visual,
            "search_queries": queries,
            "overlay_text": " ".join(
                str(scene.get("overlay_text", ""))
                .split()[:4]
            )
        })

    script = " ".join(
        scene["narration"]
        for scene in cleaned
    )

    wc = len(script.split())

    if not MIN_WORDS <= wc <= MAX_WORDS:
        raise ValueError(
            f"Invalid word count: {wc}; required {MIN_WORDS}-{MAX_WORDS} narration words"
        )

    hook = cleaned[0]["narration"]

    first_sentence = re.split(
        r"[.!?]", hook
    )[0]

    if len(first_sentence.split()) > 10:
        raise ValueError(
            f"Opening sentence too long ({len(first_sentence.split())} words); "
            "use a concrete 5-8-word first sentence ending in punctuation"
        )

    if re.match(
        r"^(welcome|hello|hi everyone|"
        r"hey everyone|in this video|"
        r"imagine a world|did you know)\b",
        hook,
        re.I
    ):
        raise ValueError("Weak opening")

    title = shorten(
        item.get("title") or topic, 65
    )

    if duplicate(title):
        raise ValueError("Duplicate title")

    if BLOCKED.search(title):
        raise ValueError("Excluded title")

    description = str(
        item.get("description") or topic
    ).strip()

    if BLOCKED.search(description):
        raise ValueError("Excluded description")

    thumbnail = " ".join(
        re.findall(
            r"[A-Za-z0-9]+",
            str(item.get("thumbnail_text", ""))
            .upper()
        )[:4]
    )

    if len(thumbnail.split()) < 2:
        thumbnail = " ".join(
            topic.upper().split()[:4]
        )

    hashtags = strings(
        item.get("hashtags")
    )[:5]

    if len(hashtags) < 3:

        hashtags = [
            "#Science",
            "#" + category_for(topic),
            "#TrendPulseGlobal"
        ]

    keywords = list(dict.fromkeys(
        q
        for scene in cleaned
        for q in scene["search_queries"]
    ))[:30]

    return {
        "topic": topic,
        "category": category_for(topic),
        "topic_id": hashlib.sha256(
            norm(topic).encode()
        ).hexdigest()[:20],
        "title": title,
        "description": description,
        "hashtags": hashtags,
        "thumbnail_text": thumbnail,
        "thumbnail_idea": str(
            item.get("thumbnail_idea") or topic
        ),
        "visual_keywords": keywords,
        "opening_hook": hook,
        "sources": [],
        "generated_at": TODAY,
        "review_required": True,
        "content_type": "evergreen",
        "source_verification":
            "editorial_review_pending",
        "script": script if not SHORT else "",
        "short_script": script if SHORT else "",
        "scenes": cleaned if not SHORT else [],
        "short_scenes": cleaned if SHORT else [],
        "short_title": title if SHORT else "",
        "short_description":
            description if SHORT else "",
        "word_count": wc if not SHORT else 0,
        "short_word_count": wc if SHORT else 0
    }


def main():

    if MODE not in ("long", "short"):
        raise RuntimeError("Invalid mode")

    OUTPUT.unlink(missing_ok=True)

    available = {
        m.id for m in client.models.list().data
    }

    models = [
        model for model in [
            "openai/gpt-oss-120b",
            "llama-3.3-70b-versatile",
            "openai/gpt-oss-20b",
            "llama-3.1-8b-instant"
        ]
        if model in available
    ]

    if not models:
        raise RuntimeError("No available models")

    jobs = get_jobs()

    if not jobs:
        raise RuntimeError("No unused topics")

    print("TrendPulse Writer", VERSION)
    print("Mode:", MODE)
    print("Models:", models)

    attempts = 0
    disabled = set()
    deadline = time.monotonic() + 600

    if MANUAL_TOPIC:
        jobs = jobs * 3

    feedback = ""

    for topic, articles in jobs:

        for model in models:

            if attempts >= MAX_REQUESTS:
                break

            if time.monotonic() >= deadline:
                break

            if model in disabled:
                continue

            attempts += 1

            print(
                "Attempt:", attempts,
                "Model:", model,
                "Topic:", topic,
                flush=True
            )

            params = {
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content":
                            "Professional science documentary "
                            "writer. Return valid JSON only."
                    },
                    {
                        "role": "user",
                        "content":
                            make_prompt(topic, articles)
                            + feedback
                    }
                ],
                "temperature": 0.35,
                "max_completion_tokens": 5000,
                "response_format": {
                    "type": "json_object"
                },
                "timeout": 60
            }

            if model.startswith("openai/gpt-oss"):
                params["reasoning_effort"] = "low"

            try:

                response = client.chat.completions.create(
                    **params
                )

                raw = (
                    response.choices[0]
                    .message.content or ""
                ).strip()

                raw = re.sub(
                    r"^```(?:json)?\s*", "", raw
                )

                raw = re.sub(
                    r"\s*```$", "", raw
                )

                item = validate(
                    json.loads(raw),
                    topic,
                    articles
                )

                item["writer_model"] = model

                temp = Path("scripts.tmp.json")

                temp.write_text(
                    json.dumps({
                        "version": VERSION,
                        "mode": MODE,
                        "generated_at": TODAY,
                        "selected_topics": [item]
                    }, indent=2, ensure_ascii=False),
                    encoding="utf-8"
                )

                temp.replace(OUTPUT)

                print("=" * 50)
                print("SUCCESS:", item["title"])
                print("HOOK:", item["opening_hook"])
                print("Mode:", MODE)
                print("Scenes:", SCENE_COUNT)
                print("API requests:", attempts)
                print("Saved to scripts.json")
                print("=" * 50)

                return

            except ValueError as error:

                feedback = (
                    "\nCorrect this error: "
                    + str(error)
                    + ". Count narration words before returning. "
                    "Return a complete new JSON with all requirements satisfied."
                )

                print(
                    "Validation:", str(error),
                    flush=True
                )

            except Exception as error:

                status = getattr(
                    error, "status_code", None
                )

                print(
                    "API error:",
                    type(error).__name__,
                    status,
                    flush=True
                )

                if status == 401:
                    raise RuntimeError(
                        "Check GROQ_API_KEY"
                    )

                if status in (403, 404, 429):
                    disabled.add(model)

                elif status and status >= 500:
                    time.sleep(3)

        if attempts >= MAX_REQUESTS:
            break

        if time.monotonic() >= deadline:
            break

    raise RuntimeError(
        "No valid script after recovery attempts"
    )


if __name__ == "__main__":
    main()

