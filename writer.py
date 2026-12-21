
import os
import json
import re
import time
import hashlib

from pathlib import Path
from datetime import datetime, timezone
from difflib import SequenceMatcher
from groq import Groq
from video import preflight
from survivor_shorts import BY_ID

VERSION = "14.1 Impossible Survivors - Curated Shorts"

MODE = os.getenv("UPLOAD_MODE", "short").strip()
MANUAL_TOPIC = os.getenv("VIDEO_TOPIC", "").strip()

SHORT = MODE == "short"

SCENE_COUNT = 6 if SHORT else 12
MIN_WORDS = 65 if SHORT else 300
MAX_WORDS = 85 if SHORT else 450
MAX_REQUESTS = 12
SUBSCRIBE_CUE = "Subscribe for more Impossible Survivors."
CHANNEL_PROMISE = "Impossible Survivors: one animal, one extreme challenge, one extraordinary survival story."

OUTPUT = Path("scripts.json")
TODAY = datetime.now(timezone.utc).isoformat()

BLOCKED = re.compile(
    r"\b(stock market|stocks|investors|"
    r"earnings|trading|crypto|military|"
    r"war|army|missile|weapons?|"
    r"politics|elections?|casino|"
    r"gambling|betting|football)\b",
    re.I
)

CATALOG = {
    "Impossible Survivors": [
        ("polar-bear", "How polar bears survive freezing Arctic seas", "polar bears?|ursus maritimus"),
        ("emperor-penguin", "How emperor penguins survive Antarctic winter", "emperor penguins?|aptenodytes forsteri"),
        ("wood-frog", "How wood frogs survive freezing winters", "wood frogs?|lithobates sylvaticus|rana sylvatica"),
        ("arctic-fox", "How Arctic foxes survive bitter polar cold", "arctic fox(?:es)?|vulpes lagopus|alopex lagopus"),
        ("desert-pupfish", "How desert pupfish survive hot salty springs", "desert pupfish|cyprinodon macularius"),
        ("naked-mole-rat", "How naked mole-rats survive oxygen-starved burrows", "naked mole rats?|heterocephalus glaber"),
        ("tardigrade", "How tardigrades survive extreme dehydration", "tardigrades?|water bears?|moss piglets?"),
        ("african-lungfish", "How African lungfish survive when water disappears", "african lungfish(?:es)?|protopterus"),
        ("weddell-seal", "How Weddell seals survive under Antarctic sea ice", "weddell seals?|leptonychotes weddellii"),
        ("brine-shrimp", "How brine shrimp survive extremely salty water", "brine shrimps?|artemia franciscana"),
        ("fennec-fox", "How fennec foxes survive desert heat", "fennec fox(?:es)?|fennecs?|vulpes zerda"),
        ("jellyfish", "How jellyfish survive without a heart or brain", "jellyfish|jellies"),
    ]
}

# Curated references and factual limits retained in episode metadata.
REFERENCES = {
    "How polar bears survive freezing Arctic seas": ("https://www.polarbearsinternational.org/polar-bears/polar-bear-facts/adaptations-characteristics/", "Two layers of fur reduce heat loss, so adult males can overheat when running. The individual hairs lack pigment and appear white through reflected light. Broad paws spread weight on sea ice. A thick layer of fat insulates the body. Polar bears still depend on their sea-ice habitat and are vulnerable to its loss."),
    "How emperor penguins survive Antarctic winter": ("https://www.antarctica.gov.au/about-antarctica/animals/adapting-to-the-cold/", "Emperor penguins have multiple layers of feathers that insulate against the cold. Males form tight huddles during winter incubation; birds move within the huddle to reduce exposure. They survive cold and wind through insulation and collective warmth. Do not confuse them with king penguins."),
    "How wood frogs survive freezing winters": ("https://www.nps.gov/kova/learn/nature/wood-frog.htm", "Wood frogs overwinter above ground in freezing conditions. The liver releases glucose that protects cells; ice forms outside the cells. They thaw and resume activity in spring. Do not say they are dead, completely frozen, or immune to any cold."),
    "How Arctic foxes survive bitter polar cold": ("https://www.nps.gov/bela/learn/nature/arctic-fox.htm?fullweb=1", "Arctic foxes have thick winter coats and specialized blood circulation in their paws that protect against cold. They cross sea ice in winter seeking food, including leftovers from polar bears. Their insulation and compact bodies limit heat loss. Avoid depicting red foxes."),
    "How desert pupfish survive hot salty springs": ("https://www.fws.gov/story/cienega-desert-oasis", "Desert pupfish tolerate unusually high water temperatures, salinity and low oxygen in desert springs; these are adaptations, not immunity. Do not claim any fish lives in boiling water. Desert pupfish still require water and have survival limits."),
    "How naked mole-rats survive oxygen-starved burrows": ("https://pmc.ncbi.nlm.nih.gov/articles/PMC6661067/", "Crowded underground burrows can have low oxygen; naked mole-rats reduce energy turnover and can switch to fructose-based anaerobic metabolism. In experiments they recovered after limited periods of complete oxygen deprivation, not indefinitely. Clearly distinguish laboratory results from their normal burrow conditions."),
    "How tardigrades survive extreme dehydration": ("https://www.nhm.ac.uk/discover/life-in-earths-most-extreme-environments.html", "Tardigrades can enter a dormant tun state as they dry out, slowing metabolism dramatically. In this state they can tolerate some extreme conditions and revive when rehydrated. Active tardigrades require water and they are not immortal or universally resistant. Use actual microscope footage, not cartoons."),
    "How African lungfish survive when water disappears": ("https://www.fishbase.se/summary/FamilySummary.php?ID=552", "African lungfish can breathe air and withstand dry spells by burrowing in mud, forming a mucus cocoon, and reducing metabolism (aestivation). This is dormancy, not death or indefinite survival."),
    "How Weddell seals survive under Antarctic sea ice": ("https://www.antarctica.gov.au/news/2014/seal-of-approval-for-dive-project/", "Weddell seals spend much of their time beneath Antarctic sea ice, which offers shelter from some predators. As air-breathing mammals they maintain access to breathing holes; they can open holes using their teeth. Do not claim that they breathe underwater or lack a need for air."),
    "How brine shrimp survive extremely salty water": ("https://learn.genetics.utah.edu/content/gsl/artemia/", "Great Salt Lake brine shrimp thrive in salty conditions. When conditions deteriorate, females produce dormant cysts; embryos pause development inside protective shells and hatch when conditions improve. Adult shrimp are not immortal and may die during winter."),
    "How fennec foxes survive desert heat": ("https://nationalzoo.si.edu/animals/fennec-fox", "Fennec ears dissipate body heat and help locate prey; furred paws protect against hot sand; water can be obtained from food. No unsupported temperature, and no claim that the animal can withstand all heat."),
    "How jellyfish survive without a heart or brain": ("https://oceanservice.noaa.gov/facts/jellyfish.html", "Jellyfish lack a central brain, blood and heart; their nerve net detects stimuli and coordinates responses. Their simple body has a digestive cavity. Do not claim individual jellyfish have lived for millions of years."),
}

SERIES_ID = "impossible-survivors"


def daily_category(day=None):
    return "Impossible Survivors"


CATEGORIES = {category: [row[1] for row in rows] for category, rows in CATALOG.items()}
SUBJECTS = [(subject, topic, re.compile(r'\b(?:' + pattern + r')\w*\b', re.I))
            for rows in CATALOG.values() for subject, topic, pattern in rows]
SUBJECT_BY_TOPIC = {topic: subject for subject, topic, _ in SUBJECTS}


def subject_ids(text):
    value = norm(text)
    return {subject for subject, _, pattern in SUBJECTS if pattern.search(value)}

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
seen_subjects = set()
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
                seen_subjects.update(subject_ids(value))

        if entry.get("topic_id") in {sid for sid, _, _ in SUBJECTS}:
            seen_subjects.add(entry["topic_id"])

        if entry.get("topic") in SUBJECT_BY_TOPIC:
            seen_subjects.add(SUBJECT_BY_TOPIC[entry["topic"]])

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

    if subject_ids(key) & seen_subjects:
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
        if category_for(topic) != daily_category():
            raise RuntimeError("Custom topic must belong to today\'s category: " + daily_category())
        if SUBJECT_BY_TOPIC[topic] in seen_subjects or duplicate(topic):
            raise RuntimeError("Topic already exists in production or upload history")
        return [(topic, REFERENCES[topic])]

    category = daily_category()
    print("Active exclusive series:", category, flush=True)
    return [
        (topic, REFERENCES[topic])
        for topic in CATEGORIES[category]
        if SUBJECT_BY_TOPIC[topic] not in seen_subjects and not duplicate(topic)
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
        "Aim for 72-80 words total. Six scenes: "
        "1: hook and specific mystery (11-14 words); "
        "2: establish context (11-13); 3: reveal a first clue (11-13); "
        "4: unexpected mechanism or contrast (11-13); "
        "5: deliver the promised answer (11-13); "
        "6: brief takeaway, the five-word subscribe cue and one specific viewer question (13-17)."
        if SHORT else
        "Aim for 360-396 words total. Twelve scenes, about 30-33 words each. "
        "Scenes 1-2: hook and central puzzle; 3-4: first clue and useful context; "
        "5-6: mechanism and unexpected turn; 7-8: evidence and consequences; "
        "9-10: deepen and resolve the main question; "
        "11-12: memorable takeaway, the five-word subscribe cue and one specific viewer question."
    )

    if not articles:
        raise ValueError("A curated scientific reference is required")
    url, facts = articles
    reference_rules = (
        "Use ONLY these verified reference facts. Do not invent further claims. "
        "Respect explicit limits and distinguish dormancy from death. "
        "Do not imply all other organisms die in this environment. "
        f"Scientific reference: {url}\nVerified facts and limits: {facts}\n"
    )

    return f"""
Create an original professional science
wildlife survival documentary for the recurring Impossible Survivors series.

Language: natural American English.
Topic: {topic}
Category: {category_for(topic)}
Mode: {MODE}
Stay on ONE selected animal and ONE extraordinary survival challenge. Never switch to a different animal, generic animal facts, plants, space, scenery, or technology. The entire story must reveal how that animal survives the challenge. Structure: extreme threat, what usually makes it dangerous, the animal's special adaptation, how it works, and its real limits. Keep the promised explanation central.
{reference_rules}
The title must clearly name the selected subject; do not substitute another subject.

Return exactly {SCENE_COUNT} scenes.
Total narration: {target}.
Count only whitespace-separated words in narration, not titles or visuals.
{scene_budget}
Before returning JSON, silently count each narration and the total.
Rewrite any scene that is outside its target; do not omit a scene.

AUDIENCE RETENTION AND STORYTELLING:
Write for a curious viewer, not a textbook. The voice should sound like
a confident human documentary storyteller: vivid, conversational, precise.
Use short sentences with strong verbs and familiar words. Vary rhythm.
Explain jargon in everyday language. No list-like lecture or filler.

1. Open within the first two seconds with a concrete surprising fact,
   an intriguing paradox, or a specific question about this subject.
   The first sentence must be 5-8 words (4-10 accepted), ending in a
   period or question mark. Name or clearly establish the subject in
   scene one. Follow with the specific puzzle the video will resolve.
   Never begin with "Did you know", "Imagine a world", "In this video",
   "Welcome", "Hello", "Hi everyone", "Hey everyone", or "Have you ever wondered".
2. Build curiosity with a real unanswered question, not a vague tease.
   Give a meaningful clue early. Each scene must add a fresh fact, action,
   contrast, explanation or consequence. Create natural links between scenes.
   Use an unexpected turn or visual contrast midway when supported by facts.
3. Answer the opening promise clearly before the final scene. Never delay
   the whole answer artificially. Pay off the curiosity with a concrete
   mechanism or explanation the viewer can remember.
4. Finish with one short, topic-specific question that invites a genuine
   opinion, prediction, or choice in the comments. The final narration
   sentence MUST be this question, ending in a question mark.
   Immediately before the final question, include this exact five-word
   sentence once: "{SUBSCRIBE_CUE}" Count it inside the narration budget.
   Never ask for likes, shares or subscriptions elsewhere in the narration.
   This invitation comes only after the viewer has received the promised answer.
   Make the question easy to answer with a specific comparison or choice.
   Do not use generic "What do you think?" or "Did you enjoy the video?".


No fake suspense, "wait until the end", "you won't believe", "shocking truth",
false superlatives, exaggerated promises, or unsupported statistics.
No greetings, repeated narration, or artificial cliffhangers.

VISUAL RULES:
Every scene must describe real,
filmable objects and actions.
Provide 2 or 3 specific stock footage
search queries per scene.
Prefer simple searchable phrases
of 2 to 5 words.
Avoid generic background footage and unrelated technology.
Use real wildlife footage of the exact selected species and relevant observable behavior. Describe unseen internal biology in narration over genuine footage of that animal rather than pretending a stock clip shows internal processes. Do not depict other species or fictional/AI-generated creatures.
Each query MUST include the selected animal's precise common name or scientific name; do not use a generic animal or habitat. Use the plain common name as one of the queries whenever it has two or more words. It may add one visible action or body part. Because the species must remain the same, queries may recur across scenes, but actual footage must never repeat. Each query must name a concrete visible subject from the narration. Use 2-3 concrete search terms likely to appear as stock tags, not abstract concepts. Every search term describing an object or setting must appear in the actual footage metadata. Do not use climate change, generic weather or standalone landscape searches. Avoid speculative predictions, unsupported statistics, and named locations when exact footage is unlikely. Every scene must relate directly to the selected animal, including the final viewer question. Every shot must illustrate the current sentence, not merely the broad category. Do not query generic landscapes, generic roads, or unrelated animals. Use two distinct query phrases naming observable objects. Do not repeat the same visual concept.
Do not invent footage.

Each scene must contain:
- narration
- visual_description
- search_queries
- overlay_text of 2 to 4 words

Title maximum 65 characters. Put the recognizable subject near the beginning, followed by a concrete curiosity gap or verified contrast. Avoid generic titles and redundant words such as "explained" when a stronger accurate title is possible.
Thumbnail text 2 to 4 words: punchy, readable, and complementary to the title. Use a specific visual clue or meaningful contrast, not generic hype or the full title. Make it understandable at phone size.
Description: open with a one-sentence viewer benefit or specific intriguing fact, followed by a concise accurate summary. Do not include an engagement request in the description: the channel invitation is added automatically.
Provide 3 to 5 relevant hashtags including #ImpossibleSurvivors.

No invented statistics. Use qualitative facts supplied above; avoid exact numerical measurements or claims of unlimited survival.
No unsupported scientific claims.
No financial or political news.
No military content.
No misleading clickbait.
No repeated engagement requests; use only the single specified subscribe invitation.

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
            if 1 <= len(q.split()) <= 7
        ][:3]

        if not narration or not visual:
            raise ValueError("Empty scene")

        if len(queries) < 2:
            raise ValueError("Missing visual queries")

        if len({norm(q) for q in queries}) != len(queries):
            raise ValueError("Duplicate search queries within one scene")
        subject = SUBJECT_BY_TOPIC[topic]
        if any(subject_ids(q) != {subject} for q in queries):
            raise ValueError("Every query must name the exact selected animal: " + topic)
        if subject_ids(narration) - {subject}:
            raise ValueError("Keep the narration focused on the selected animal")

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

    if re.search(r"\d", script):
        raise ValueError("Remove unsupported numeric claims from evergreen narration")

    if not MIN_WORDS <= wc <= MAX_WORDS:
        raise ValueError(
            f"Invalid word count: {wc}; required {MIN_WORDS}-{MAX_WORDS} narration words"
        )

    hook = cleaned[0]["narration"]
    if SUBJECT_BY_TOPIC[topic] not in subject_ids(hook):
        raise ValueError("First scene must explicitly name the selected animal")

    opening = re.match(r"^(.+?[.!?])(?:\s|$)", hook)
    if not opening or not 4 <= len(opening.group(1).split()) <= 10:
        raise ValueError(
            "Opening must begin with a concrete 4-10 word sentence "
            "ending in punctuation"
        )

    if re.match(
        r"^(welcome|hello|hi everyone|hey everyone|in this video|"
        r"imagine a world|did you know|have you ever wondered)\b",
        hook, re.I
    ):
        raise ValueError("Weak opening: start with a specific fact or question")

    if re.search(
        r"\b(wait until the end|you won't believe|you will not believe|"
        r"shocking truth|you will never believe)\b",
        script, re.I
    ):
        raise ValueError("Remove artificial suspense; reveal a real fact")

    last = cleaned[-1]["narration"]
    if not last.endswith("?"):
        raise ValueError("End the final scene with a topic-specific viewer question")
    ending_question = re.split(r"[.!?]\s+", last)[-1]
    if norm(ending_question) in {"what do you think", "did you enjoy the video",
                                 "what do you think about it", "what do you think about this"}:
        raise ValueError("Replace generic ending with a topic-specific question")

    # Give viewers a consistent reason to return, once the story is resolved.
    # Strictly count the cue inside the existing narration budget.
    if script.lower().count(SUBSCRIBE_CUE.lower()) != 1 or not last.lower().endswith(
        (SUBSCRIBE_CUE + " " + ending_question).lower()
    ):
        raise ValueError("Include exactly once, immediately before the final question: " + SUBSCRIBE_CUE)
    without_cue = script.lower().replace(SUBSCRIBE_CUE.lower(), "", 1)
    if re.search(r"\b(subscribe|like this video|share this video|hit the bell)\b", without_cue):
        raise ValueError("Remove repeated engagement requests")

    if len({norm(scene["narration"]) for scene in cleaned}) != len(cleaned):
        raise ValueError("Repeated narration across scenes")

    title = shorten(
        item.get("title") or topic, 65
    )

    subject = SUBJECT_BY_TOPIC[topic]
    if subject_ids(title) != {subject}:
        raise ValueError("Title must explicitly name the selected subject: " + topic)

    if duplicate(title) or subject in seen_subjects:
        raise ValueError("Duplicate subject or title")

    if BLOCKED.search(title + " " + script):
        raise ValueError("Excluded title")

    description = str(
        item.get("description") or topic
    ).strip()

    if BLOCKED.search(description):
        raise ValueError("Excluded description")

    if CHANNEL_PROMISE.lower() not in description.lower():
        description += "\n\n" + CHANNEL_PROMISE

    if not articles or articles != REFERENCES[topic]:
        raise ValueError("Missing or unexpected curated scientific reference")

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

    hashtags = list(dict.fromkeys(["#ImpossibleSurvivors", "#Wildlife", "#AnimalSurvival"] + strings(item.get("hashtags"))))[:5]

    keywords = list(dict.fromkeys(
        q
        for scene in cleaned
        for q in scene["search_queries"]
    ))[:30]

    return {
        "topic": topic,
        "series_id": SERIES_ID,
        "category": category_for(topic),
        "species_pattern": next(pattern.pattern for sid, _, pattern in SUBJECTS if sid == subject),
        "topic_id": SUBJECT_BY_TOPIC[topic],
        "title": title,
        "description": description,
        "hashtags": hashtags,
        "thumbnail_text": thumbnail,
        "thumbnail_idea": str(
            item.get("thumbnail_idea") or topic
        ),
        "visual_keywords": keywords,
        "opening_hook": hook,
        "ending_question": ending_question,
        "sources": [articles[0]] if articles else [],
        "generated_at": TODAY,
        "review_required": True,
        "content_type": "animal_survival_documentary",
        "source_verification": "curated_scientific_reference_editorial_review_pending",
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


def curated_short(topic):
    """Build a consistent documentary from editorially prepared scenes."""
    sid = SUBJECT_BY_TOPIC[topic]
    _, title, thumbnail, species, narrations, visuals = BY_ID[sid]
    return {
        "title": title,
        "description": narrations[0] + " " + narrations[4],
        "thumbnail_text": thumbnail,
        "thumbnail_idea": "Real footage of " + species,
        "hashtags": ["#ImpossibleSurvivors", "#Wildlife", "#AnimalSurvival"],
        "scenes": [
            {
                "narration": narration,
                "visual_description": species + " " + detail,
                "search_queries": [species, species + " " + detail],
                "overlay_text": ""
            }
            for narration, detail in zip(narrations, visuals)
        ]
    }


def save_script(item):
    temp = Path("scripts.tmp.json")
    temp.write_text(json.dumps({
        "version": VERSION,
        "mode": MODE,
        "generated_at": TODAY,
        "selected_topics": [item]
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(OUTPUT)
    print("Validated and saved:", item["title"], flush=True)


def run_curated_short(jobs):
    if not jobs:
        raise RuntimeError("No unused subjects remain in the curated series")
    errors = []
    for topic, articles in jobs:
        if SUBJECT_BY_TOPIC[topic] not in BY_ID:
            continue
        print("Curated short:", topic, flush=True)
        try:
            item = validate(curated_short(topic), topic, articles)
            preflight(item)
        except ValueError as exc:
            print("Curated short unavailable:", str(exc), flush=True)
            errors.append(str(exc))
            continue
        item["writer_model"] = "curated-editorial"
        save_script(item)
        return
    raise RuntimeError("No unused curated short has sufficient matching footage: " + "; ".join(errors))


def main():

    if MODE not in ("long", "short"):
        raise RuntimeError("Invalid mode")

    OUTPUT.unlink(missing_ok=True)
    jobs = get_jobs()
    if SHORT:
        run_curated_short(jobs)
        return

    # The long format still uses the configured writer API.
    client = Groq(api_key=os.environ["GROQ_API_KEY"].strip(), timeout=90, max_retries=0)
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

    if not jobs:
        raise RuntimeError("No unused topics in series: " + daily_category() + ". Expand the curated catalog with reliable scientific references; never repeat or switch series.")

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
                            "Professional documentary storyteller specializing in "
                            "audience retention and accurate science. Return valid JSON only."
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

                preflight(item)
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

