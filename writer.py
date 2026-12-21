
import os
import json
import re
import time
import hashlib
import math
import random
from email.utils import parsedate_to_datetime

from pathlib import Path
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from difflib import SequenceMatcher
from groq import Groq
from video import preflight
import video as footage

VERSION = "13.4 Stock-first Documentary"

MODE = os.getenv("UPLOAD_MODE", "short").strip()
MANUAL_TOPIC = os.getenv("VIDEO_TOPIC", "").strip()

SHORT = MODE == "short"

SCENE_COUNT = 6 if SHORT else 12
MIN_WORDS = 65 if SHORT else 300
MAX_WORDS = 85 if SHORT else 450
MAX_REQUESTS = 24
MAX_RATE_RETRIES = 12
MAX_SCENE_REPAIRS = 5
MAX_TOPIC_RESPONSES = 4
REQUEST_BUDGET_SECONDS = 600
SUBSCRIBE_CUE = "Subscribe for more visual discoveries."
CHANNEL_PROMISE = (
    "Subscribe to TrendPulse Global for cinematic discoveries about "
    "space, oceans, forests and deserts."
)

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

CATALOG = {
    "Space": [
        ("moon-craters", "Why the Moon is covered in craters", "moon.*crater|crater.*moon|lunar crater"),
        ("saturn-rings", "What makes Saturn's rings so remarkable", "saturn.*ring|ring.*saturn"),
        ("star-birth", "How stars are born in nebulae", "star.*born|birth of star|star formation|stellar nursery|nebula"),
        ("mars-storms", "Why Mars has enormous dust storms", "mars.*dust|dust.*mars|martian.*storm"),
        ("black-holes", "How black holes bend light", "black hole|event horizon"),
        ("jupiter-storm", "Why Jupiter has a giant red storm", "jupiter.*storm|great red spot"),
        ("comets", "How comets develop glowing tails", "comet"),
        ("lunar-eclipse", "What causes a lunar eclipse", "lunar eclipse|moon eclipse"),
        ("auroras", "How the northern lights form", "northern light|southern light|aurora"),
        ("seasons", "Why Earth has seasons", "earth.*season|season.*earth|axial tilt"),
        ("galaxy-collisions", "How galaxies collide", "galax.*colli|galax.*merg"),
        ("supernova", "What happens when massive stars explode", "supernova|star.*explod|stellar explosion"),
        ("venus-clouds", "Why Venus is covered in thick clouds", "venus"),
        ("titan-lakes", "Why Titan has lakes of liquid methane", "titan.*lake|methane lake"),
        ("europa-ice", "What lies beneath Europa's icy surface", "europa"),
        ("mercury-temperature", "Why Mercury has extreme temperature swings", "mercury.*temperature|mercury.*heat"),
        ("neutron-stars", "Why neutron stars are so dense", "neutron star|pulsar"),
        ("exoplanets", "How astronomers discover exoplanets", "exoplanet|extrasolar planet"),
    ],
    "Seas": [
        ("coral-reefs", "How coral reefs support marine life", "coral reef|coral ecosystem"),
        ("jellyfish", "How jellyfish survive without a brain", "jellyfish"),
        ("kelp", "How kelp forests shelter marine animals", "kelp|underwater forest"),
        ("octopus", "How octopuses camouflage themselves", "octopus|octopuses|octopi"),
        ("sea-horses", "Why male seahorses carry their young", "seahorse|sea horse"),
        ("sea-stars", "How sea stars regenerate their arms", "sea star|starfish"),
        ("mussels", "How mussels attach to coastal rocks", "mussel"),
        ("sea-urchins", "How sea urchins move along the seabed", "sea urchin"),
        ("cuttlefish", "How cuttlefish change their skin color", "cuttlefish"),
        ("manta-rays", "How manta rays feed on plankton", "manta ray"),
        ("red-sea", "Why the Red Sea has high salinity", "red sea"),
        ("mediterranean", "Why the Mediterranean Sea has unusual tides", "mediterranean"),
        ("mangroves", "How mangroves protect coastlines", "mangrove"),
        ("sea-grass", "How seagrass meadows shelter marine life", "seagrass|sea grass"),
        ("hermit-crabs", "Why hermit crabs look for new shells", "hermit crab"),
        ("nudibranchs", "Why nudibranchs have vivid colors", "nudibranch|sea slug"),
        ("sea-anemones", "How sea anemones capture food", "sea anemone"),
        ("salt-marsh", "How coastal salt marshes withstand flooding", "salt marsh"),
    ],
    "Oceans": [
        ("ocean-waves", "Why ocean waves break near the shore", "ocean wave|wave.*break|surf zone"),
        ("humpback-whales", "How humpback whales communicate", "humpback|whale song"),
        ("ocean-tides", "Why ocean tides rise and fall", "ocean tide|tidal range|tides rise"),
        ("sea-turtles", "How sea turtles navigate across oceans", "sea turtle|marine turtle"),
        ("bioluminescence", "Why some deep sea animals glow", "bioluminescen|deep sea.*glow|glowing.*deep sea"),
        ("sharks", "How sharks sense their surroundings", "shark"),
        ("dolphins", "How dolphins use echolocation", "dolphin"),
        ("ocean-currents", "How ocean currents distribute heat", "ocean current|thermohaline|gulf stream"),
        ("hydrothermal-vents", "How life survives around deep ocean hydrothermal vents", "hydrothermal vent|black smoker"),
        ("ocean-trenches", "How ocean trenches form", "ocean trench|mariana trench"),
        ("ocean-acidification", "Why ocean water becomes more acidic", "ocean acidification|ocean.*acidic"),
        ("sperm-whales", "How sperm whales dive so deep", "sperm whale"),
        ("giant-squid", "How giant squid survive in darkness", "giant squid|colossal squid"),
        ("ocean-pressure", "Why pressure increases in the deep ocean", "ocean.*pressure|pressure.*ocean|deep sea.*pressure|water pressure"),
        ("underwater-volcanoes", "How underwater volcanoes build new islands", "underwater volcano|submarine volcano"),
        ("ocean-upwelling", "How upwelling brings nutrients to the ocean surface", "upwelling"),
        ("anglerfish", "How deep sea anglerfish lure their prey", "anglerfish|angler fish"),
        ("ocean-gyres", "How floating debris collects in ocean gyres", "ocean gyre|garbage patch"),
    ],
    "Forests": [
        ("forest-water", "How tropical rainforests recycle water", "rainforest.*water|water.*rainforest|rainforest.*rain"),
        ("redwoods", "Why redwood trees grow so tall", "redwood|sequoia"),
        ("forest-fungi", "How fungi help forest ecosystems", "forest.*fung|fung.*forest|mycorrhiz|fungal networks"),
        ("forest-canopy", "How forest canopies create their own habitats", "forest.*canop|canop.*forest|rainforest canopy"),
        ("forest-woodpeckers", "How woodpeckers excavate nesting cavities", "woodpecker"),
        ("boreal-forest", "How boreal forests survive harsh winters", "boreal|taiga"),
        ("forest-leaf-litter", "How leaf litter becomes forest soil", "leaf litter|forest soil"),
        ("forest-epiphytes", "How epiphytes live on trees without soil", "epiphyte"),
        ("forest-monkeys", "How gibbons move through rainforest trees", "gibbon"),
        ("forest-bamboo", "How bamboo forests grow so quickly", "bamboo"),
        ("forest-owls", "How owls hunt in dark forests", "owl"),
        ("forest-beavers", "How beavers transform woodland streams", "beaver"),
        ("forest-squirrels", "How squirrels help trees spread their seeds", "squirrel"),
        ("forest-ants", "How leafcutter ants farm fungi", "leafcutter|leaf cutter"),
        ("forest-fern", "How ferns reproduce on the forest floor", "fern"),
        ("forest-moss", "How moss retains moisture in forests", "moss"),
        ("forest-fire", "How some forests regenerate after wildfire", "forest.*fire|wildfire|fire.*forest"),
        ("forest-deadwood", "How fallen trees become habitats for wildlife", "deadwood|fallen tree|decaying log"),
        ("forest-sloth", "How sloths survive in rainforest trees", "sloth"),
        ("forest-jaguar", "How jaguars hunt in tropical forests", "jaguar"),
        ("forest-orangutan", "How orangutans build nests in trees", "orangutan"),
        ("forest-hornbill", "How hornbills disperse seeds across forests", "hornbill"),
        ("forest-maple", "Why maple leaves change color in autumn", "maple|autumn.*leav|leav.*autumn"),
        ("forest-pine", "How pine cones protect their seeds", "pine cone|pinecone"),
    ],
    "Deserts": [
        ("sand-dunes", "How wind shapes desert sand dunes", "sand dune|desert dune"),
        ("desert-fog", "How fog supports life in the Namib Desert", "namib|desert fog"),
        ("desert-bloom", "Why deserts bloom after rain", "deserts?.*bloom|bloom.*deserts?|deserts?.*flower|wildflower.*desert"),
        ("desert-fox", "How fennec foxes survive desert heat", "fennec"),
        ("desert-cactus", "How cacti store water in deserts", "cact[ui]"),
        ("salt-flats", "How desert salt flats form", "salt flat|salt pan"),
        ("desert-wadi", "How flash floods shape desert wadis", "wadi|desert.*flash flood"),
        ("desert-scorpion", "How desert scorpions survive extreme heat", "scorpion"),
        ("desert-oasis", "How desert oases form", "oasis|oases"),
        ("desert-rock", "How wind erodes rocks in deserts", "desert.*erosion|wind erosion|wind.*erodes.*rocks.*desert"),
        ("desert-sandstorm", "How desert sandstorms form", "sandstorm|sand storm|desert dust storm|haboob"),
    ],
}

# One shared calendar day for each category, in Romania's local time.
ROTATION = ("Forests", "Seas and Oceans", "Space", "Deserts")
ROTATION_START = date(2026, 12, 18)
CATALOG["Seas and Oceans"] = CATALOG.pop("Seas") + CATALOG.pop("Oceans")

def daily_category(day=None):
    day = day or datetime.now(ZoneInfo("Europe/Bucharest")).date()
    return ROTATION[(day - ROTATION_START).days % len(ROTATION)]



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
        return [(topic, ())]

    category = daily_category()
    print("Bucharest daily category:", category, flush=True)
    # Prefer today's category, then other approved science categories if exhausted.
    categories = [category] + [c for c in ("Space", "Oceans", "Forests", "Deserts") if c != category and c in CATEGORIES]
    return [
        (topic, ())
        for c in categories
        for topic in CATEGORIES[c]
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

    reference_rules = ""
    if articles:
        url, facts = articles
        reference_rules = (
            "Automotive reporting: use ONLY these verified manufacturer facts for model-specific claims. "
            "Attribute estimates to the manufacturer, state market and model year when relevant, "
            "distinguish announcements from actual sales, and omit unverified prices or specifications. "
            "Do not call older announcements breaking news. "
            "Generic electric/hybrid car footage is illustrative, never imply it shows the exact model. "
            "Use searches for relevant charging, powertrain or driving visuals. "
            f"Official source: {url}\nVerified facts: {facts}\n"
        )

    return f"""
Create an original professional science
documentary for TrendPulse Global.

Language: natural American English.
Topic: {topic}
Category: {category_for(topic)}
Mode: {MODE}
Stay strictly within this selected subject and its daily category.
Do not switch categories or cover unrelated topics.
{reference_rules}
The title must clearly name the selected subject; do not substitute another subject.

Return exactly {SCENE_COUNT} scenes in a single JSON array named scenes. Do not stop early or omit scenes.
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
   Example for a different topic: "Male seahorses are the ones giving birth."
   Do not copy this example unless that is the actual topic.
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
Use concrete natural subjects, habitats and observable phenomena.
For inaccessible astronomical or deep-sea events, use clearly identified scientific visualizations rather than claiming they are authentic camera footage.
Each query must name a concrete visible subject from the narration. Use 2-3 concrete search terms likely to appear as stock tags, not abstract concepts. Every search term describing an object or setting must appear in the actual footage metadata. Do not query climate change, generic weather or landscapes by themselves; for example, use 'desert cactus' rather than 'climate change desert fog'. Avoid speculative predictions, unsupported statistics, and named locations when exact footage is unlikely. Every scene must name a filmable subject in its narration, including the final viewer question. Every shot must illustrate the current sentence, not merely the broad category. Do not query generic landscapes, generic roads, or unrelated animals. Use two distinct query phrases naming observable objects. Do not repeat the same visual concept.
Do not invent footage.

Each scene must contain:
- narration
- visual_description
- search_queries
- overlay_text of 2 to 4 words

Title maximum 65 characters. Put the recognizable subject near the beginning, followed by a concrete curiosity gap or verified contrast. Avoid generic titles and redundant words such as "explained" when a stronger accurate title is possible.
Thumbnail text 2 to 4 words: punchy, readable, and complementary to the title. Use a specific visual clue or meaningful contrast, not generic hype or the full title. Make it understandable at phone size.
Description: open with a one-sentence viewer benefit or specific intriguing fact, followed by a concise accurate summary. Do not include an engagement request in the description: the channel invitation is added automatically.
Provide 3 to 5 relevant hashtags.

No invented statistics. For evergreen topics without supplied facts, do not use digits, percentages, dates, or exact quantities (including numbers written in words) in narration, title, description, or on-screen text. Describe mechanisms qualitatively instead. Use established science and avoid replacing an unsupported figure with a spelled-out figure.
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



# There are no supplied source facts for the evergreen documentary catalog.
# Reject digits and common spelled-out measurements, not merely invented URLs.
# This is a conservative screening rule, not scientific fact verification.
NUMBER_WORD = (
    r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|"
    r"thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|trillion)"
)
MEASUREMENT = re.compile(
    r"\b" + NUMBER_WORD + r"(?:[\s-]+(?:and|" + NUMBER_WORD + r"))*\s+"
    r"(?:percent|degrees?|meters?|metres?|kilometers?|kilometres?|centimeters?|"
    r"millimeters?|miles?|feet|foot|inches?|grams?|kilograms?|pounds?|tons?|"
    r"tonnes?|liters?|litres?|seconds?|minutes?|hours?|days?|weeks?|months?|years?)\b",
    re.I,
)

def unsupported_number(value):
    return bool(re.search(r"\d", value) or MEASUREMENT.search(value))


def validate(item, topic, articles, stock=None):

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

        if stock:
            if any(norm(q) not in stock for q in queries):
                raise ValueError(f"Scene {i}: use only prechecked stock queries")
        elif len(fresh) != len(queries):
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

    if not articles:
        public_texts = [script, str(item.get("title", "")),
                        str(item.get("description", "")), str(item.get("thumbnail_text", ""))]
        public_texts += [scene["overlay_text"] for scene in cleaned]
        for public_text in public_texts:
            if unsupported_number(public_text):
                raise ValueError(
                    "Remove unsupported numeric claims from narration and public text; "
                    "replace exact quantities (including spelled-out measurements) "
                    "with qualitative explanations"
                )

    if not MIN_WORDS <= wc <= MAX_WORDS:
        raise ValueError(
            f"Invalid word count: {wc}; required {MIN_WORDS}-{MAX_WORDS} narration words"
        )

    hook = cleaned[0]["narration"]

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
    if subject not in subject_ids(title):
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

    if articles:
        description += "\nIllustrative footage may not show the specific model. Specifications and availability vary by market."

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
            "#" + category_for(topic).replace(" ", ""),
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
        "content_type": "vehicle_profile" if articles else "evergreen",
        "source_verification":
            "manufacturer_reference_editorial_review_pending" if articles else "editorial_review_pending",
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



def retry_delay(error, strikes):
    """Honor provider Retry-After (seconds or HTTP date); otherwise back off."""
    headers = getattr(getattr(error, "response", None), "headers", {}) or {}
    for key in ("retry-after-ms", "retry-after"):
        value = headers.get(key)
        if value is None:
            continue
        try:
            delay = float(value) / (1000 if key == "retry-after-ms" else 1)
        except (ValueError, TypeError):
            try:
                delay = parsedate_to_datetime(value).timestamp() - time.time()
            except (ValueError, TypeError, OverflowError):
                continue
        if math.isfinite(delay):
            return max(60.0 if getattr(error, "status_code", None) == 429 else 1.0, delay)
    return min(120.0, 60.0 * 2 ** min(strikes - 1, 2)) + random.uniform(0, 1) if getattr(error, "status_code", None) == 429 else min(60.0, 5.0 * 2 ** min(strikes - 1, 4)) + random.uniform(0, 1)


# Repair formatting of the engagement cue locally instead of spending another
# API request. Preserve the narration and keep the original strict validation.
DESERT_QUESTIONS = {
    "desert-bloom": "Would you rather see desert wildflowers or watch their seeds sprout?",
    "desert-fox": "Which fennec fox adaptation would you most like to observe?",
    "salt-flats": "Would you rather explore a salt flat before or after rain?",
    "desert-wadi": "Would you rather explore a dry wadi or its flood-carved cliffs?",
    "desert-scorpion": "Which desert scorpion behavior would you most like to observe?",
    "desert-oasis": "Which oasis feature would you most like to explore?",
    "desert-rock": "Which wind-shaped desert rock formation would you most like to explore?",
    "sand-dunes": "Would you rather watch sand dunes from above or up close?",
    "desert-fog": "Which desert creature using fog would you most like to observe?",
    "desert-cactus": "Which cactus adaptation would you most like to observe?",
}


def normalize_ending(item, topic):
    if not isinstance(item, dict):
        return item
    scenes = item.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != SCENE_COUNT:
        return item
    if not all(isinstance(s, dict) and isinstance(s.get("narration"), str) for s in scenes):
        return item
    # Delete only the exact standardized cue if repeated or misplaced.
    original = [s["narration"] for s in scenes]
    revised = [re.sub(re.escape(SUBSCRIBE_CUE), "", n, flags=re.I).strip() for n in original]
    last = revised[-1]
    sentences = re.split(r"(?<=[.!?])\s+", last)
    question = sentences[-1] if last.endswith("?") else ""
    if not question or norm(question) in {"what do you think", "did you enjoy the video",
                                         "what do you think about it", "what do you think about this"}:
        question = DESERT_QUESTIONS.get(SUBJECT_BY_TOPIC[topic], "")
        if not question:
            return item
        if last.endswith("?"):
            sentences.pop()
        body = " ".join(sentences)
    else:
        body = " ".join(sentences[:-1])
    revised[-1] = " ".join(part for part in (body, SUBSCRIBE_CUE, question) if part)
    if any(not n for n in revised):
        return item
    if len(" ".join(revised).split()) > MAX_WORDS:
        return item
    for scene, narration in zip(scenes, revised):
        scene["narration"] = narration
    return item


def repair_prompt(draft, error):
    return (
        "\nREPAIR THE PREVIOUS RESPONSE FOR THIS SAME TOPIC. "
        "Return the entire corrected JSON, not an explanation. "
        "Keep accurate details and matching visual queries.\n"
        f"Validation error: {error}\n"
        f"Required: {SCENE_COUNT} scenes, {MIN_WORDS}-{MAX_WORDS} narration words. "
        + ("Target 12-13 words per scene on average. " if SHORT else
           "Target 30-33 narration words IN EACH of the twelve scenes; expand explanations, not filler. ")
        + "Remove all unsupported exact quantities rather than spelling numbers out. "
          "If title was rejected, use the exact approved topic as the title. "
          "Recount every scene and the total.\nPrevious response:\n"
        + draft[:10000]
    )


# Verify actual stock availability before spending tokens on rare scenes.
# These are discovery candidates, not promises of available footage.
DESERT_STOCK = {
    "desert-bloom": ["desert flowers", "desert wildflowers", "wildflower bloom desert",
                     "desert rain", "cracked desert soil", "wet sand", "seedling sprout",
                     "wet seed", "wildflower bloom", "sand dune flowers", "flower pollination"],
    "desert-fox": ["fennec fox", "fennec ears", "desert fox", "fennec animal",
                   "desert dune sand", "desert dusk", "fox burrow", "desert sunset"],
    "salt-flats": ["salt flat", "salt desert", "salt lake", "salt crust", "salt crystals",
                   "salt pan", "salt landscape", "white salt", "salt evaporation", "salt water"],
    "desert-wadi": ["desert canyon", "dry riverbed", "desert river", "wadi canyon",
                   "flash flood", "rocky canyon", "sandstone canyon", "desert rocks"],
    "desert-sandstorm": ["desert sandstorm", "sandstorm", "desert dust storm", "dust storm", "blowing desert sand", "wind sand dunes", "desert wind"],
    "desert-scorpion": ["desert scorpion", "scorpion sand", "scorpion closeup",
                        "scorpion macro", "scorpion night", "scorpion rocks"],
    "desert-oasis": ["desert oasis", "oasis palm", "desert palm", "oasis water",
                    "palm grove", "desert spring", "palm trees desert", "desert lake"],
    "desert-rock": ["desert rock", "rock formation", "sandstone canyon", "sandstone rock",
                    "desert canyon", "rock erosion", "sandstone desert", "rock arch",
                    "red sandstone", "desert cliffs", "desert rock arch"],
    "sand-dunes": ["sand dunes", "desert dunes", "wind sand", "sand ripple", "desert sand",
                  "dune ridge", "desert sunset", "blowing sand"],
    "desert-fog": ["desert fog", "fog dunes", "namib desert", "desert beetle",
                   "desert mist", "fog desert"],
    "desert-cactus": ["desert cactus", "cactus stems", "cactus pads", "cactus spines",
                      "prickly pear cactus", "cactus closeup", "cactus plant", "cactus macro"],
}


def discover_stock(topic):
    phrases = DESERT_STOCK.get(SUBJECT_BY_TOPIC[topic])
    if not phrases:
        return None
    stock = {}
    all_ids = set()
    for q in phrases:
        scene = {"narration": q, "visual_description": q, "search_queries": [q]}
        hits = footage.candidates(scene, topic, "video", category_for(topic))
        ids = {hit["id"] for _, kind, hit, _ in hits if hit.get("duration", 0) >= 4.5}
        if ids:
            stock[norm(q)] = {"query": q, "count": len(ids)}
            all_ids.update(ids)
    need = SCENE_COUNT if SHORT else SCENE_COUNT * 3
    print(f"Stock discovery: {topic}: {len(all_ids)} unique tagged clips; need {need}", flush=True)
    if len(stock) < 2 or len(all_ids) < need:
        return {}
    return stock


def check_stock_capacity(item):
    # The long editor cuts every ~4.5 seconds, not just once per scene.
    # Check that all expected cuts can receive different matching video IDs.
    scenes = item["short_scenes" if SHORT else "scenes"]
    pools = []
    scene_numbers = []
    for i, scene in enumerate(scenes, 1):
        pool = footage.candidates(scene, item["topic"], "video", item["category"])
        cuts = 1 if SHORT else max(1, math.ceil(len(scene["narration"].split()) / 2.5 / 4.5))
        ids = {hit["id"] for _, kind, hit, _ in pool if hit.get("duration", 0) >= 4.5}
        if len(ids) < cuts:
            raise ValueError(f"No matching footage for scene {i}: needs {cuts} distinct clips; only {len(ids)} available")
        pools.extend([ids] * cuts)
        scene_numbers.extend([i] * cuts)
    assigned = {}
    def place(slot, visited):
        for ident in sorted(pools[slot]):
            if ident in visited:
                continue
            visited.add(ident)
            if ident not in assigned or place(assigned[ident], visited):
                assigned[ident] = slot
                return True
        return False
    for slot in sorted(range(len(pools)), key=lambda k: len(pools[k])):
        if not place(slot, set()):
            raise ValueError(f"No matching footage for scene {scene_numbers[slot]}: insufficient unique clips across the film")
    print(f"Stock plan: {len(assigned)} distinct moving clips available", flush=True)


def main():
    if MODE not in ("long", "short"):
        raise RuntimeError("Invalid mode")

    OUTPUT.unlink(missing_ok=True)
    jobs = get_jobs()
    if not jobs:
        raise RuntimeError("No unused topics in today's category: " + daily_category())

    preferred = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile",
                 "openai/gpt-oss-20b", "llama-3.1-8b-instant"]
    deadline = time.monotonic() + REQUEST_BUDGET_SECONDS
    try:
        available = {m.id for m in client.models.list(timeout=20).data}
        models = [model for model in preferred if model in available]
    except Exception as error:
        status = getattr(error, "status_code", None)
        if status == 401:
            raise RuntimeError("Check GROQ_API_KEY") from error
        if status not in (408, 429) and not (status and status >= 500) and status is not None:
            raise
        # A temporary discovery failure does not prove that the configured models are unavailable.
        print("Model discovery temporarily unavailable; trying configured models", flush=True)
        models = preferred[:]
    if not models:
        raise RuntimeError("No available models")

    print("TrendPulse Writer", VERSION, "Mode:", MODE, "Models:", models, flush=True)
    attempts = 0
    rate_retries = 0
    disabled = set()
    cooldown = {}
    strikes = {}
    last_error = "no response"
    for topic, articles in jobs:
        if time.monotonic() >= deadline:
            break
        topic_start_attempts = attempts
        stock = discover_stock(topic)
        if stock == {}:
            last_error = "Not enough relevant footage for " + topic
            print("Skip before generation:", last_error, flush=True)
            continue
        stock_prompt = ""
        if stock:
            stock_prompt = (
                "\nSTOCK-VERIFIED OVERRIDE: choose search_queries ONLY from the following exact "
                "phrases. The counts are checked clip options; never claim availability of other visuals. "
                "Write each scene around the visible subject of both queries; name it in the narration "
                "and visual description. Reuse a search phrase only when needed; the footage itself "
                "must be unique. For invisible processes explain them while showing a real observable "
                "subject, without implying the footage directly shows a microscopic process. "
                + json.dumps(list(stock.values()))
            )
        feedback = ""
        responses = 0
        cursor = 0
        draft = None
        patch_index = None
        patch_error = ""
        patch_count = 0
        while attempts < MAX_REQUESTS and attempts - topic_start_attempts < 6 and rate_retries < MAX_RATE_RETRIES and (
            responses < MAX_TOPIC_RESPONSES or (patch_index is not None and patch_count < MAX_SCENE_REPAIRS)
        ):
            now = time.monotonic()
            if now >= deadline:
                break
            active = [m for m in models if m not in disabled]
            if not active:
                break
            ready = [m for m in active if cooldown.get(m, 0) <= now]
            if not ready:
                wait = min(cooldown.get(m, 0) for m in active) - now
                if wait >= deadline - now:
                    break
                print(f"All models cooling down; retrying in {wait:.1f}s", flush=True)
                time.sleep(max(0, wait))
                continue
            # Rotate after each response, but repair the same topic first.
            order = models[cursor:] + models[:cursor]
            model = next(m for m in order if m in ready)
            cursor = (models.index(model) + 1) % len(models)
            attempts += 1
            print("Attempt:", attempts, "Model:", model, "Topic:", topic, flush=True)
            patching = patch_index is not None and patch_count < MAX_SCENE_REPAIRS
            if patching:
                current = draft["scenes"][patch_index]
                count = len(current["narration"].split())
                prompt = (
                    f"Repair ONLY scene {patch_index + 1} of a documentary about {topic}. "
                    f"Problem: {patch_error}. Return a single JSON object with narration, "
                    "visual_description, search_queries and overlay_text, not an array or full script. "
                    f"Keep the original narration meaning and approximate length ({count} words). "
                    "Replace the unfilmable example with a visible, accurate natural phenomenon "
                    "that illustrates the same point. Use two or three distinct, simple two-word "
                    "stock searches naming concrete subjects explicitly mentioned in the narration, "
                    "such as wet sand, desert rain, wildflower bloom, or seedlings, only if relevant. "
                    "No unsupported numbers, generic landscape, or unrelated images. "
                    "If closing scene, preserve the subscription cue and final question. "
                    "When stock-verified queries are supplied, use only those exact phrases; reuse is allowed if needed because clip uniqueness is checked separately. Previously used queries: " + json.dumps([
                        q for i, scene in enumerate(draft["scenes"]) if i != patch_index
                        for q in scene.get("search_queries", [])
                    ]) + "\nOriginal scene: " + json.dumps(current)
                )
            else:
                prompt = make_prompt(topic, articles) + feedback
            prompt += stock_prompt
            params = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "Professional documentary storyteller specializing in accurate science and audience retention. Return valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.35,
                "max_completion_tokens": 1200 if patching else 5000,
                "response_format": {"type": "json_object"},
                "timeout": max(1, min(60, deadline - time.monotonic())),
            }
            if model.startswith("openai/gpt-oss"):
                params["reasoning_effort"] = "low"

            try:
                response = client.chat.completions.create(**params)
            except Exception as error:
                status = getattr(error, "status_code", None)
                last_error = f"{type(error).__name__} {status}"
                print("API error:", last_error, flush=True)
                if status == 401:
                    raise RuntimeError("Check GROQ_API_KEY") from error
                if status == 429:
                    # Rejected requests do not consume the valid-generation budget.
                    attempts -= 1
                    rate_retries += 1
                if status in (400, 403, 404, 422):
                    disabled.add(model)
                elif status in (408, 429) or (status and status >= 500) or status is None:
                    strikes[model] = strikes.get(model, 0) + 1
                    delay = retry_delay(error, strikes[model])
                    cooldown[model] = time.monotonic() + delay
                    print(f"Model cooldown: {model} for {delay:.1f}s", flush=True)
                else:
                    raise
                continue

            strikes[model] = 0
            if patching:
                patch_count += 1
            else:
                responses += 1
            raw = (response.choices[0].message.content or "").strip()
            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)
            try:
                candidate = json.loads(raw)
                if patching:
                    if not isinstance(candidate, dict) or not all(
                        key in candidate for key in ("narration", "visual_description", "search_queries")
                    ):
                        raise ValueError("Expected a single complete scene object")
                    replacement = json.loads(json.dumps(draft))
                    replacement["scenes"][patch_index] = candidate
                    candidate = replacement
                candidate = normalize_ending(candidate, topic)
                item = validate(candidate, topic, articles, stock=stock)
            except ValueError as error:
                last_error = str(error)
                print("Validation:", last_error, flush=True)
                if patching:
                    patch_error = last_error
                    if patch_count >= MAX_SCENE_REPAIRS:
                        break
                else:
                    feedback = repair_prompt(raw, last_error)
                continue
            try:
                preflight(item)
                if stock:
                    check_stock_capacity(item)
            except ValueError as error:
                last_error = str(error)
                print("Visual preflight:", last_error, flush=True)
                missing = re.match(r"No matching footage for scene (\d+):", last_error)
                if missing and 1 <= int(missing.group(1)) <= SCENE_COUNT:
                    draft = candidate
                    patch_index = int(missing.group(1)) - 1
                    patch_error = last_error
                    print("Repair only scene:", patch_index + 1, flush=True)
                    if patch_count >= MAX_SCENE_REPAIRS:
                        break
                else:
                    draft = None
                    patch_index = None
                    feedback = repair_prompt(json.dumps(candidate), last_error)
                continue
            item["writer_model"] = model
            temp = Path("scripts.tmp.json")
            temp.write_text(json.dumps({
                "version": VERSION, "mode": MODE, "generated_at": TODAY,
                "selected_topics": [item]
            }, indent=2, ensure_ascii=False), encoding="utf-8")
            temp.replace(OUTPUT)
            print("SUCCESS:", item["title"], "Scenes:", SCENE_COUNT,
                  "Words:", item["short_word_count"] if SHORT else item["word_count"],
                  "API requests:", attempts, flush=True)
            return

        if attempts >= MAX_REQUESTS or rate_retries >= MAX_RATE_RETRIES or time.monotonic() >= deadline:
            break
        if not any(m not in disabled and cooldown.get(m, 0) < deadline for m in models):
            break
        print("Moving to next unused topic after repair attempts", flush=True)

    raise RuntimeError(f"No valid script after {attempts} generation attempts and {rate_retries} rate-limit responses: {last_error}")


if __name__ == "__main__":
    main()


