"""Deterministic, source-backed fixture for preview-only integration tests."""
import json
import os
from pathlib import Path
from writer import validate, duplicate, seen_subjects, SUBJECT_BY_TOPIC, TODAY, MODE, VERSION
from video import preflight

TOPIC = "How cacti store water in deserts"
SOURCE = "https://www.desertmuseum.org/center/edu/docs/3-5_discovery_quest_game.pdf"
rows = [
    ("Cacti are living water tanks. Their thick green stems hide a remarkable survival strategy.", "Desert cactus stems", ["desert cactus", "cactus stems"]),
    ("Prickly pears store moisture in their fleshy green pads rather than in ordinary leaves.", "Prickly pear cactus pads", ["prickly pear cactus", "cactus pads"]),
    ("A waxy outer surface helps reduce water loss from these living reservoirs.", "Cactus surface closeup", ["green cactus", "cactus close up", "cactus surface"]),
    ("Sharp cactus spines discourage hungry animals and give the plant a little shade.", "Cactus spines", ["cactus spines", "cactus thorns"]),
    ("These adaptations help desert cacti endure long dry stretches between rainstorms.", "Desert cactus landscape", ["cactus landscape", "arid cactus"]),
    ("Subscribe for more visual discoveries. Which cactus adaptation surprises you most?", "Cactus closeup and spines", ["cactus plant", "cactus macro"]),
]
if MODE != "short":
    raise RuntimeError("Editorial fixture is preview short only")
if duplicate(TOPIC) or SUBJECT_BY_TOPIC[TOPIC] in seen_subjects:
    # Explicit preview retake only: never regenerate a published fixture.
    if os.environ.get("GITHUB_EVENT_NAME") != "push" or os.environ.get("AUTO_PUBLISH", "").lower() != "false":
        raise RuntimeError("Editorial fixture already produced")
    matches = [r for file in ("production_history.json", "upload_history.json")
               if Path(file).exists()
               for r in json.loads(Path(file).read_text()).values()
               if isinstance(r, dict) and (r.get("topic") == TOPIC or r.get("title") == "Cacti: How Desert Plants Store Water")]
    if not matches or any(r.get("published") or r.get("video_id") or r.get("status") != "produced_not_published" for r in matches):
        raise RuntimeError("No unpublished fixture eligible for preview retake")
    import writer
    writer.seen_subjects.discard(SUBJECT_BY_TOPIC[TOPIC])
    writer.seen.discard(writer.norm(TOPIC))
    writer.seen.discard(writer.norm("Cacti: How Desert Plants Store Water"))
raw = {
    "title": "Cacti: How Desert Plants Store Water",
    "description": "Discover how fleshy cactus stems, waxy surfaces and spines help these plants retain moisture.",
    "thumbnail_text": "LIVING WATER TANKS",
    "hashtags": ["#Cactus", "#Desert", "#Science"],
    "scenes": [{"narration": n, "visual_description": v, "search_queries": q, "overlay_text": ""} for n,v,q in rows]
}
item = validate(raw, TOPIC, ())
item["sources"] = [SOURCE]
item["source_verification"] = "source_backed_editorial_preview"
item["writer_model"] = "editorial-preview-fixture"
preflight(item)
Path("scripts.json").write_text(json.dumps({"version": VERSION, "mode": MODE, "selected_topics": [item], "generated_at": TODAY}, indent=2), encoding="utf-8")
