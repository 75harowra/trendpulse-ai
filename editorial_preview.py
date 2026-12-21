"""Source-backed preview-only integration test, using run 288's production method."""
import json
import os
from pathlib import Path
from writer import validate, duplicate, seen_subjects, SUBJECT_BY_TOPIC, TODAY, MODE, VERSION
from video import preflight

TOPIC = "How desert scorpions survive extreme heat"
SOURCE = "https://desertmuseum.org/books/nhsd_scorpions_new.php"
rows = [
  [
    "Desert scorpions avoid the daytime heat. Their secret is a life spent mostly in hiding.",
    "Desert scorpion on sand",
    [
      "desert scorpion",
      "scorpion sand"
    ]
  ],
  [
    "Many shelter beneath rocks, while some dig burrows in the dry ground.",
    "Scorpion sheltered near rocks",
    [
      "scorpion rock",
      "scorpion ground",
      "scorpion stone"
    ]
  ],
  [
    "As darkness falls, scorpions emerge to search for their next meal.",
    "Scorpion crawling at night",
    [
      "scorpion night",
      "scorpion crawling",
      "scorpion walking"
    ]
  ],
  [
    "Their pincers grasp prey, and a curved tail can deliver venom.",
    "Scorpion pincers and curved tail",
    [
      "scorpion pincers",
      "scorpion tail",
      "scorpion claws"
    ]
  ],
  [
    "A scorpion's outer shell can even glow brilliantly under ultraviolet light.",
    "Scorpion exoskeleton closeup",
    [
      "scorpion ultraviolet",
      "scorpion glow",
      "scorpion exoskeleton"
    ]
  ],
  [
    "Subscribe for more visual discoveries. Which scorpion adaptation surprises you most?",
    "Scorpion macro view",
    [
      "scorpion macro",
      "scorpion closeup",
      "scorpion arachnid"
    ]
  ]
]
if MODE != "short" or os.environ.get("AUTO_PUBLISH", "").lower() != "false" or os.environ.get("GITHUB_EVENT_NAME") != "push":
    raise RuntimeError("Editorial fixture is preview short only")
if duplicate(TOPIC) or SUBJECT_BY_TOPIC[TOPIC] in seen_subjects:
    raise RuntimeError("Topic already exists in production or upload history")
raw = {
    "title": "Desert Scorpions: Surviving the Heat",
    "description": "Discover how desert scorpions avoid the heat, hunt after dark, and fluoresce under ultraviolet light.",
    "thumbnail_text": "DESERT NIGHT HUNTER",
    "hashtags": ["#Scorpion", "#Desert", "#Science"],
    "scenes": [{"narration": n, "visual_description": v, "search_queries": q, "overlay_text": ""} for n,v,q in rows]
}
item = validate(raw, TOPIC, ())
item["sources"] = [SOURCE]
item["source_verification"] = "source_backed_editorial_preview"
item["writer_model"] = "editorial-preview-fixture"
preflight(item)
Path("scripts.json").write_text(json.dumps({"version": VERSION, "mode": MODE, "selected_topics": [item], "generated_at": TODAY}, indent=2), encoding="utf-8")
