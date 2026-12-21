"""Seven-day TrendPulse daily science facts campaign (original editorial scripts)."""
import argparse
import json
import os
import re
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SERIES = "one-weird-fact-2026-12"
START = date(2026, 12, 20)
CTA = "Follow for one weird fact every day."
INTRO = "One weird fact:"
FACTS_JSON = r'''[
  {
    "topic": "Why octopuses have three hearts",
    "title": "Why Do Octopuses Have Three Hearts?",
    "thumb": "THREE HEARTS",
    "pattern": "octop(?:us|uses|i).*(?:three|3) hearts?|(?:three|3) hearts?.*octop",
    "sources": [
      "https://www.vanaqua.org/explore/animals/giant-pacific-octopus/",
      "https://www.bbcearth.com/factfiles/animals/molluscs/octopus"
    ],
    "desc": "Discover how three hearts circulate oxygen through an octopus.",
    "tags": [
      "#Octopus",
      "#OceanFacts"
    ],
    "scenes": [
      [
        "One weird fact: an octopus has three hearts, not one. But each heart has a different job.",
        "octopus underwater close up",
        "octopus swimming",
        "octopus reef"
      ],
      [
        "Two hearts send blood through the gills, where it collects oxygen from the water.",
        "octopus breathing underwater",
        "octopus underwater",
        "octopus tentacles"
      ],
      [
        "The third heart sends oxygen-rich blood through the body.",
        "octopus crawling reef",
        "octopus moving",
        "octopus seabed"
      ],
      [
        "Even stranger, its oxygen-carrying blood protein contains copper, which gives oxygenated blood a blue color.",
        "octopus blue water",
        "octopus macro",
        "octopus eyes"
      ],
      [
        "This animal's circulation is a remarkable solution to life underwater. Three hearts, one extraordinary system.",
        "octopus exploring rocks",
        "octopus arms",
        "octopus ocean"
      ],
      [
        "Which animal fact surprised you most? Follow for one weird fact every day.",
        "octopus in ocean",
        "octopus resting",
        "octopus closeup"
      ]
    ]
  },
  {
    "topic": "How cats turn in midair and land on their feet",
    "title": "How Do Cats Land on Their Feet?",
    "thumb": "MIDAIR MAGIC",
    "pattern": "cats?.*(?:land|landing|righting|midair|mid.air).*(?:feet|reflex|midair)|cats?.*righting reflex|cat.*land.*feet",
    "sources": [
      "https://vcahospitals.com/resources/behavior-cat/true-or-false-cats-always-land-on-their-feet"
    ],
    "desc": "A cat's remarkable righting reflex helps it reorient in midair, but doesn't guarantee a safe landing.",
    "tags": [
      "#Cats",
      "#AnimalFacts"
    ],
    "scenes": [
      [
        "One weird fact: cats can turn themselves in midair, without pushing against anything around them.",
        "cat jumping safely",
        "cat jumping",
        "cat agility"
      ],
      [
        "Their inner ears help them sense which way is up, even as their bodies rotate.",
        "cat face closeup",
        "cat ears",
        "cat balancing"
      ],
      [
        "A flexible spine lets them twist the front and back of their body in different directions.",
        "cat stretching",
        "cat movement",
        "cat grooming"
      ],
      [
        "They adjust their legs while rotating, using a remarkable ability called the righting reflex.",
        "cat walking fence",
        "cat paws",
        "cat climbing"
      ],
      [
        "But cats cannot always land safely. A fall can still seriously injure them.",
        "cat resting indoors",
        "cat on floor",
        "pet cat"
      ],
      [
        "Nature's acrobat? Follow for one weird fact every day.",
        "cat walking",
        "cat portrait",
        "cat eyes"
      ]
    ]
  },
  {
    "topic": "Why gentoo penguins collect pebbles",
    "title": "Why Do Penguins Give Each Other Pebbles?",
    "thumb": "PENGUIN PEBBLES",
    "pattern": "penguins?.*(?:pebble|stone)|(?:pebble|stone).*penguins?",
    "sources": [
      "https://oceana.org/marine-life/gentoo-penguin/",
      "https://www.discoverwildlife.com/animal-facts/birds/why-do-penguins-give-stones-to-each-other"
    ],
    "desc": "Gentoo penguins build pebble nests during breeding season. The romantic proposal story is an oversimplification.",
    "tags": [
      "#Penguins",
      "#AnimalFacts"
    ],
    "scenes": [
      [
        "One weird fact: some penguins collect small stones during courtship. But it is more than romance.",
        "gentoo penguin walking",
        "penguin colony",
        "penguin rocks"
      ],
      [
        "Gentoo penguins often build nests from pebbles, because their rocky homes offer few other materials.",
        "gentoo penguin nest",
        "penguin rocky shore",
        "penguin pebbles"
      ],
      [
        "A male may begin a nest, and a female can join him to build it.",
        "gentoo penguin pair",
        "penguin pair",
        "penguins together"
      ],
      [
        "The raised nest protects eggs from the wet or frozen ground beneath them.",
        "penguin nesting",
        "penguin eggs",
        "penguin nest"
      ],
      [
        "So these little stones help prepare a place for a new penguin family.",
        "penguin chicks",
        "penguin family",
        "penguin colony"
      ],
      [
        "Would you choose a pebble? Follow for one weird fact every day.",
        "gentoo penguin closeup",
        "penguin waddling",
        "penguin beach"
      ]
    ]
  },
  {
    "topic": "How elephants remember social groups and places",
    "title": "Do Elephants Really Never Forget?",
    "thumb": "ELEPHANT MEMORY",
    "pattern": "elephants?.*(?:memory|remember|forget)|(?:memory|remember|forget).*elephants?",
    "sources": [
      "https://pubmed.ncbi.nlm.nih.gov/39438402/",
      "https://doi.org/10.1098/rstb.2024.0132"
    ],
    "desc": "Elephants show impressive long-term social knowledge, but scientists do not claim their memory is perfect.",
    "tags": [
      "#Elephants",
      "#WildlifeFacts"
    ],
    "scenes": [
      [
        "One weird fact: elephants can remember important information for years, but they do sometimes forget.",
        "elephant herd savanna",
        "elephant herd",
        "elephant closeup"
      ],
      [
        "Research suggests experienced elephants can use knowledge gained over many years to guide their families.",
        "elephants walking",
        "elephant family",
        "elephant matriarch"
      ],
      [
        "Older leaders may recognize social situations and respond more effectively to possible threats.",
        "elephant group",
        "elephants interacting",
        "elephant ears"
      ],
      [
        "That experience can matter especially when food and water become difficult to find during droughts.",
        "elephant watering hole",
        "elephant dry savanna",
        "elephant drinking"
      ],
      [
        "Their memory is impressive, not perfect, and scientists are still investigating how it works.",
        "elephant face",
        "elephant trunk",
        "elephant grazing"
      ],
      [
        "Incredible, right? Follow for one weird fact every day.",
        "elephant sunset",
        "elephants walking grassland",
        "elephant calf"
      ]
    ]
  },
  {
    "topic": "Whether dogs dream during REM sleep",
    "title": "Do Dogs Dream Like Humans?",
    "thumb": "DOG DREAMS",
    "pattern": "dogs?.*(?:dream|rem sleep)|(?:dream|rem sleep).*dogs?",
    "sources": [
      "https://www.akc.org/expert-advice/training/what-do-dogs-dream-about/",
      "https://www.akc.org/expert-advice/lifestyle/do-dogs-dream/"
    ],
    "desc": "Dogs experience REM sleep, which gives scientists clues about dreaming, although the exact contents remain unknown.",
    "tags": [
      "#Dogs",
      "#AnimalFacts"
    ],
    "scenes": [
      [
        "One weird fact: sleeping dogs can twitch, whimper, and move their paws as if running.",
        "sleeping dog closeup",
        "dog asleep",
        "dog resting"
      ],
      [
        "Like humans, dogs go through different sleep stages, including rapid eye movement, or REM sleep.",
        "dog sleeping bed",
        "dog closed eyes",
        "dog sleep"
      ],
      [
        "This is a stage strongly associated with vivid dreams in humans and other mammals.",
        "sleeping puppy",
        "puppy resting",
        "dog lying down"
      ],
      [
        "Scientists think dogs probably dream about experiences, but cannot tell us exactly what they dream.",
        "dog playing ball",
        "dog running grass",
        "dog playing"
      ],
      [
        "Those paw movements may give clues, but cannot reveal a dream's precise contents.",
        "dog sleeping paws",
        "dog napping",
        "dog face"
      ],
      [
        "What might your dog dream about? Follow for one weird fact every day.",
        "dog resting couch",
        "sleeping golden retriever",
        "dog portrait"
      ]
    ]
  },
  {
    "topic": "Why properly stored honey lasts so long",
    "title": "Why Does Honey Last So Long?",
    "thumb": "HONEY THAT LASTS",
    "pattern": "honey.*(?:last|expir|spoil|bad|shelf|preserv)|(?:last|expir|spoil|shelf).*honey",
    "sources": [
      "https://extension.msstate.edu/blogs/extension-for-real-life/does-honey-go-bad",
      "https://extension.oregonstate.edu/catalog/pub/em9885"
    ],
    "desc": "Pure, properly stored honey has an exceptional shelf life, but added moisture or contamination can cause spoilage.",
    "tags": [
      "#Honey",
      "#ScienceFacts"
    ],
    "scenes": [
      [
        "One weird fact: properly stored honey can stay good for years, sometimes even decades.",
        "honey pouring jar",
        "honey jar",
        "golden honey"
      ],
      [
        "Its high sugar concentration and low available moisture make it difficult for many microbes to grow.",
        "honey dripping spoon",
        "honey macro",
        "honey texture"
      ],
      [
        "Honey may become cloudy or form crystals over time, but that alone does not mean spoilage.",
        "crystallized honey",
        "honey crystals",
        "honey jar closeup"
      ],
      [
        "If too much moisture enters the jar, however, honey can ferment and eventually spoil.",
        "honey pouring",
        "honey in bowl",
        "glass honey jar"
      ],
      [
        "Clean utensils and a tightly sealed container help preserve its quality.",
        "honey jar lid",
        "honey spoon",
        "honey glass container"
      ],
      [
        "Have you seen crystallized honey? Follow for one weird fact every day.",
        "honeycomb closeup",
        "beekeeper honey",
        "honeycomb dripping"
      ]
    ]
  },
  {
    "topic": "Whether sharks get sick and develop disease",
    "title": "Can Sharks Really Get Sick?",
    "thumb": "SHARK MYTH BUSTED",
    "pattern": "sharks?.*(?:sick|disease|cancer|immune|infection)|(?:sick|disease|cancer|immune).*sharks?",
    "sources": [
      "https://australian.museum/learn/animals/fishes/shark-myths-and-facts/",
      "https://www.thetech.org/ask-a-geneticist/articles/2025/shark-disease/"
    ],
    "desc": "Sharks are not immune to disease. Researchers have documented cancer and infections in sharks.",
    "tags": [
      "#Sharks",
      "#OceanFacts"
    ],
    "scenes": [
      [
        "One weird fact: sharks have survived for an incredibly long time, but they are not invincible.",
        "shark swimming ocean",
        "shark underwater",
        "shark reef"
      ],
      [
        "A popular myth claims sharks cannot get sick or develop cancer. That simply is not true.",
        "shark cruising reef",
        "shark swimming",
        "shark closeup"
      ],
      [
        "Scientists have documented tumors in sharks, including a reported case in a great white shark.",
        "great white shark swimming",
        "great white shark",
        "shark ocean"
      ],
      [
        "Like other animals, sharks can also develop infections, despite having remarkable biological defenses.",
        "shark gills closeup",
        "shark movement",
        "shark underwater reef"
      ],
      [
        "Studying sharks helps researchers understand how different animals respond to disease.",
        "shark in open ocean",
        "shark silhouette",
        "shark diving"
      ],
      [
        "Did this myth fool you? Follow for one weird fact every day.",
        "shark swimming away",
        "shark blue water",
        "shark sea"
      ]
    ]
  }
]'''
FACTS = json.loads(FACTS_JSON)


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def history_rows():
    for name in ("production_history.json", "upload_history.json"):
        path = Path(name)
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise RuntimeError(f"Invalid history: {name}")
        for item in data.values():
            if isinstance(item, dict):
                yield item


def seen(day):
    fact = FACTS[day - 1]
    for item in history_rows():
        if item.get("series_id") == SERIES and item.get("series_day") == day:
            return True
        text = " ".join(str(item.get(k, "")) for k in ("topic", "title", "short_title", "long_title"))
        if re.search(fact["pattern"], text, re.I):
            return True
    return False


APPROVED_DAYS = (1, 7)  # Octopuses and sharks only; other campaign topics are outside scope.


def decide(event, requested, today):
    if event == "schedule":
        day = (today - START).days + 1
        if day not in APPROVED_DAYS:
            return None
        return None if seen(day) else day
    if requested == "auto":
        return next((day for day in APPROVED_DAYS if not seen(day)), None)
    if requested not in {str(i) for i in range(1, len(FACTS) + 1)}:
        raise ValueError("Invalid campaign day")
    day = int(requested)
    return None if day not in APPROVED_DAYS or seen(day) else day


def select():
    day = decide(
        os.environ.get("EVENT_NAME", "workflow_dispatch"),
        os.environ.get("REQUESTED_DAY", "auto") or "auto",
        datetime.now(ZoneInfo("Europe/Bucharest")).date(),
    )
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as file:
        file.write(f"run={'true' if day else 'false'}\n")
        file.write(f"day={day or 0}\n")
    if day is None:
        print("No unused campaign topic for this run. No production or publishing.")
        return
    with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf-8") as file:
        file.write(f"UPLOAD_MODE=short\nDAILY_FACT_DAY={day}\n")
    print(f"Campaign day {day}: {FACTS[day - 1]['title']}")


def item_for(day):
    if day not in range(1, len(FACTS) + 1):
        raise ValueError("Day must be 1-7")
    fact = FACTS[day - 1]
    scenes = []
    queries_seen = set()
    for i, raw in enumerate(fact["scenes"], 1):
        narration, *queries = raw
        if len(queries) < 2 or not (set(queries) - queries_seen):
            raise ValueError("Missing or repeated visual queries")
        queries_seen.update(queries)
        scenes.append({
            "scene_id": i,
            "narration": narration,
            "visual_description": queries[0],
            "search_queries": queries,
            "overlay_text": fact["thumb"] if i == 1 else "",
        })
    script = " ".join(scene["narration"] for scene in scenes)
    wc = len(script.split())
    if not (len(scenes) == 6 and 65 <= wc <= 85 and script.startswith(INTRO) and script.endswith(CTA)):
        raise ValueError(f"Invalid campaign script day {day}, words {wc}")
    description = fact["desc"] + "\n\n" + CTA
    return {
        "series_id": SERIES, "series_day": day,
        "topic_id": f"{SERIES}-{day}", "topic": fact["topic"],
        "category": "Seas and Oceans", "title": fact["title"],
        "short_title": fact["title"], "description": description,
        "short_description": description, "hashtags": ["#Shorts", "#TrendPulseGlobal", "#WeirdFacts"] + fact["tags"],
        "thumbnail_text": fact["thumb"], "thumbnail_idea": fact["topic"],
        "visual_keywords": sorted(queries_seen), "opening_hook": scenes[0]["narration"],
        "sources": fact["sources"], "generated_at": datetime.now(timezone.utc).isoformat(),
        "review_required": True, "content_type": "evergreen",
        "source_verification": "editorial_sources_included", "script": "", "scenes": [],
        "short_script": script, "short_scenes": scenes, "word_count": 0, "short_word_count": wc,
        "writer_model": "editorial-fixed-campaign",
    }


def generate():
    day = int(os.environ["DAILY_FACT_DAY"])
    if day not in APPROVED_DAYS or seen(day):
        raise RuntimeError("Campaign topic already produced or uploaded; refusing repeat")
    item = item_for(day)
    write_json("scripts.json", {
        "version": SERIES, "mode": "short", "selected_topics": [item],
        "generated_at": item["generated_at"],
    })
    print(f"Script ready: {item['title']} ({item['short_word_count']} words)")


def probe(path):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", str(path),
    ], text=True).strip())


def srt_seconds(stamp):
    hh, mm, ss = stamp.split(":")
    return int(hh) * 3600 + int(mm) * 60 + float(ss.replace(",", "."))


def stamp(seconds):
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def normalize_voice():
    """Adapt narration to ~40 s; scale real word and scene timings with it."""
    audio = Path("audio/short_1.mp3")
    timing_file = Path("audio/short_1_timing.json")
    srt = Path("subtitles/short_1.srt")
    temp = audio.with_name("short_1_normalized.mp3")
    original = probe(audio)
    if not 27.5 <= original <= 52:
        raise RuntimeError(f"Unexpected narration length: {original:.2f} seconds")
    tempo = original / 39.95
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(audio),
        "-af", f"atempo={tempo:.9f},apad", "-t", "39.95",
        "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", str(temp),
    ], check=True, timeout=120)
    total = probe(temp)
    if not 39.5 <= total <= 40.5:
        raise RuntimeError(f"Voice normalization failed: {total}")
    factor = 1 / tempo
    timing = json.loads(timing_file.read_text(encoding="utf-8"))
    scenes = timing["scenes"]
    if len(scenes) != 6:
        raise RuntimeError("Invalid voice timeline")
    for i, scene in enumerate(scenes):
        scene["start_seconds"] = 0 if i == 0 else scenes[i-1]["end_seconds"]
        scene["end_seconds"] = total if i == len(scenes)-1 else min(total, round(scene["end_seconds"] * factor, 6))
        scene["duration_seconds"] = round(scene["end_seconds"] - scene["start_seconds"], 6)
        if scene["duration_seconds"] <= 0:
            raise RuntimeError("Invalid normalized scene")
    timing["duration_seconds"] = total
    timing["timing_method"] = "actual_audio_duration_scaled_to_40s"
    timing["tempo_factor"] = tempo
    def scale_match(match):
        return stamp(min(total, srt_seconds(match.group()) * factor))
    captions = re.sub(r"\d{2}:\d{2}:\d{2},\d{3}", scale_match, srt.read_text(encoding="utf-8"))
    audio.unlink()
    temp.replace(audio)
    srt.write_text(captions, encoding="utf-8")
    Path("audio/short_1.srt").write_text(captions, encoding="utf-8")
    write_json(timing_file, timing)
    print(f"Narration normalized: {original:.2f}s -> {total:.2f}s")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["select", "script", "normalize", "validate"])
    args = parser.parse_args()
    if args.command == "validate":
        for day in APPROVED_DAYS:
            item = item_for(day)
            print(day, item["short_word_count"], item["title"])
    else:
        {"select": select, "script": generate, "normalize": normalize_voice}[args.command]()


if __name__ == "__main__":
    main()
