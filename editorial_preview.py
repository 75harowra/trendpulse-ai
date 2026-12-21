"""Source-backed preview-only integration test, using run 288's production method."""
import json
import os
from pathlib import Path
from writer import validate, duplicate, seen_subjects, SUBJECT_BY_TOPIC, TODAY, MODE, VERSION
from video import preflight

TOPIC = "How sharks sense their surroundings"
SOURCE = "https://www.fisheries.noaa.gov/feature-story/sharpen-your-shark-facts"
rows = [
  [
    "Sharks can sense the invisible. Their world extends far beyond what their eyes can see.",
    "Underwater shark approaching camera",
    [
      "shark underwater",
      "shark close up",
      "shark swimming"
    ]
  ],
  [
    "A powerful sense of smell guides a shark toward distant prey.",
    "Shark cruising open water",
    [
      "reef shark",
      "shark cruising",
      "shark open water"
    ]
  ],
  [
    "Tiny sensory openings along its body detect vibrations from nearby movement.",
    "Shark side profile swimming",
    [
      "shark side view",
      "sharks swimming",
      "shark fish"
    ]
  ],
  [
    "Special pores around the snout detect weak electrical signals from prey.",
    "Shark swimming toward camera, illustrative view of snout",
    [
      "shark ocean",
      "shark blue water",
      "shark mouth"
    ]
  ],
  [
    "Even in murky water, these senses help sharks locate hidden prey.",
    "Shark swimming over a reef or seabed",
    [
      "shark reef",
      "shark sand",
      "shark coral"
    ]
  ],
  [
    "Subscribe for more visual discoveries. Which shark sense surprises you most?",
    "Shark swimming away underwater",
    [
      "shark sea",
      "underwater sharks",
      "shark predator"
    ]
  ]
]
if MODE != "short" or os.environ.get("AUTO_PUBLISH", "").lower() != "false" or os.environ.get("GITHUB_EVENT_NAME") != "push":
    raise RuntimeError("Editorial fixture is preview short only")
if duplicate(TOPIC) or SUBJECT_BY_TOPIC[TOPIC] in seen_subjects:
    # Explicit retake of the rejected, never-published draft only. Keep original history.
    import writer
    matches = [r for file in ("production_history.json", "upload_history.json")
               if Path(file).exists()
               for r in json.loads(Path(file).read_text()).values()
               if isinstance(r, dict) and (r.get("topic") == TOPIC or r.get("title") == "Sharks Can Sense the Invisible")]
    if not matches or any(r.get("published") or r.get("video_id") or r.get("status") != "produced_not_published" or r.get("visual_review") != "rejected" for r in matches):
        raise RuntimeError("No rejected unpublished fixture eligible for preview retake")
    writer.seen_subjects.discard(SUBJECT_BY_TOPIC[TOPIC])
    writer.seen.discard(writer.norm(TOPIC))
    writer.seen.discard(writer.norm("Sharks Can Sense the Invisible"))
raw = {
    "title": "Sharks Can Sense the Invisible",
    "description": "Discover the extraordinary senses that help sharks detect prey and electrical signals in the ocean.",
    "thumbnail_text": "SENSE THE INVISIBLE",
    "hashtags": ["#Sharks", "#Ocean", "#Science"],
    "scenes": [{"narration": n, "visual_description": v, "search_queries": q, "overlay_text": ""} for n,v,q in rows]
}
item = validate(raw, TOPIC, ())
item["sources"] = [SOURCE]
item["source_verification"] = "source_backed_editorial_preview"
item["writer_model"] = "editorial-preview-fixture"
preflight(item)
Path("scripts.json").write_text(json.dumps({"version": VERSION, "mode": MODE, "selected_topics": [item], "generated_at": TODAY}, indent=2), encoding="utf-8")
