"""Source-backed preview-only integration test, using run 288's production method."""
import json
import os
from pathlib import Path
from writer import validate, duplicate, seen_subjects, SUBJECT_BY_TOPIC, TODAY, MODE, VERSION
from video import preflight

TOPIC = "Why maple leaves change color in autumn"
SOURCE = "https://www.fs.usda.gov/media/217554"
rows = [
  [
    "Maple leaves hide a secret rainbow. Their brilliant autumn colors begin with an invisible chemical change.",
    "Maple tree autumn foliage",
    [
      "maple tree",
      "autumn maple"
    ]
  ],
  [
    "During summer, green chlorophyll helps maple leaves capture energy from sunlight.",
    "Green maple leaves",
    [
      "green maple",
      "maple green leaf"
    ]
  ],
  [
    "As days shorten, that green pigment fades, revealing golden yellow pigments already there.",
    "Yellow and golden maple leaves",
    [
      "yellow maple",
      "golden maple"
    ]
  ],
  [
    "Some maples also produce red pigments, turning their leaves fiery scarlet.",
    "Red maple foliage",
    [
      "red maple leaves",
      "scarlet maple",
      "red maple"
    ]
  ],
  [
    "Eventually, the tree sheds those colorful leaves as it prepares for winter.",
    "Falling autumn leaves",
    [
      "falling leaves",
      "autumn falling leaves",
      "maple falling leaves"
    ]
  ],
  [
    "Subscribe for more visual discoveries. Which maple color would you choose?",
    "Colorful maple canopy",
    [
      "maple foliage",
      "colorful maple",
      "maple autumn forest"
    ]
  ]
]
if MODE != "short" or os.environ.get("AUTO_PUBLISH", "").lower() != "false" or os.environ.get("GITHUB_EVENT_NAME") != "push":
    raise RuntimeError("Editorial fixture is preview short only")
if duplicate(TOPIC) or SUBJECT_BY_TOPIC[TOPIC] in seen_subjects:
    raise RuntimeError("Topic already exists in production or upload history")
raw = {
    "title": "Why Maple Leaves Reveal Hidden Colors",
    "description": "Explore the science behind maple leaves turning yellow and red in autumn.",
    "thumbnail_text": "HIDDEN AUTUMN COLORS",
    "hashtags": ["#Maple", "#Autumn", "#Science"],
    "scenes": [{"narration": n, "visual_description": v, "search_queries": q, "overlay_text": ""} for n,v,q in rows]
}
item = validate(raw, TOPIC, ())
item["sources"] = [SOURCE]
item["source_verification"] = "source_backed_editorial_preview"
item["writer_model"] = "editorial-preview-fixture"
preflight(item)
Path("scripts.json").write_text(json.dumps({"version": VERSION, "mode": MODE, "selected_topics": [item], "generated_at": TODAY}, indent=2), encoding="utf-8")
