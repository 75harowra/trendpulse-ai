"""Offline regression checks for the Impossible Survivors editorial gates."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest

ROOT = Path(__file__).resolve().parent

class SurvivorsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cwd = Path.cwd()
        self.env = os.environ.copy()
        self.saved_modules = {name: sys.modules.get(name) for name in ("groq", "video")}
        os.chdir(self.temp.name)
        os.environ.update(UPLOAD_MODE="short", VIDEO_TOPIC="", GROQ_API_KEY="offline")
        sys.modules["groq"] = types.SimpleNamespace(Groq=lambda **kw: object())
        sys.modules["video"] = types.SimpleNamespace(preflight=lambda item: None)
        Path("production_history.json").write_text(json.dumps({
            "old": {"topic": "How fennec foxes survive desert heat", "topic_id": "desert-fox"},
            "other": {"topic": "How jellyfish survive without a brain", "status": "produced_not_published"},
        }))
        spec = importlib.util.spec_from_file_location("writer_check", ROOT / "writer.py")
        self.writer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.writer)

    def tearDown(self):
        os.chdir(self.cwd)
        os.environ.clear()
        os.environ.update(self.env)
        for name, old in self.saved_modules.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old
        self.temp.cleanup()

    def sample(self):
        lines = [
            "Polar bears can actually overheat. How does an Arctic hunter stay warm?",
            "Their Arctic habitat is brutally cold, yet polar bear fur traps body heat.",
            "Two layers of fur reduce heat loss, keeping warmth close to the skin.",
            "Their thick fat adds insulation, even when polar bears enter freezing seas.",
            "Huge paws spread their weight across sea ice, helping them move safely.",
            "Subscribe for more Impossible Survivors. Which polar bear adaptation surprises you most?",
        ]
        return {"title": "Polar Bears: Built for Extreme Cold", "description": "How their insulation protects them.",
                "hashtags": ["#PolarBear"], "thumbnail_text": "BUILT FOR COLD",
                "scenes": [{"narration": line, "visual_description": "Polar bear in the Arctic",
                            "search_queries": ["polar bear", "polar bear arctic"],
                            "overlay_text": "Polar bear"} for line in lines]}

    def test_curated_catalog_and_history(self):
        w = self.writer
        self.assertEqual(set(w.CATEGORIES), {"Impossible Survivors"})
        self.assertEqual(set(w.REFERENCES), set(w.TOPICS))
        self.assertTrue(all(url.startswith("https://") and facts for url, facts in w.REFERENCES.values()))
        jobs = w.get_jobs()
        ids = {w.SUBJECT_BY_TOPIC[topic] for topic, _ in jobs}
        self.assertNotIn("fennec-fox", ids)
        self.assertNotIn("jellyfish", ids)
        self.assertEqual(w.SUBJECT_BY_TOPIC[jobs[0][0]], "polar-bear")
        w.MANUAL_TOPIC = "How black holes bend light"
        with self.assertRaises(RuntimeError):
            w.get_jobs()
        w.MANUAL_TOPIC = "How fennec foxes survive desert heat"
        with self.assertRaises(RuntimeError):
            w.get_jobs()

    def test_short_main_without_groq_client(self):
        w = self.writer
        w.main()
        report = json.loads(Path('scripts.json').read_text())
        self.assertEqual(report['selected_topics'][0]['writer_model'], 'curated-editorial')
        self.assertEqual(report['selected_topics'][0]['topic_id'], 'polar-bear')

    def test_all_curated_short_scripts(self):
        w = self.writer
        w.seen.clear()
        w.seen_subjects.clear()
        for topic in w.TOPICS:
            with self.subTest(topic=topic):
                item = w.validate(w.curated_short(topic), topic, w.REFERENCES[topic])
                self.assertEqual(len(item['short_scenes']), 6)
                self.assertEqual(item['series_id'], 'impossible-survivors')

    def test_script_validation(self):
        w = self.writer
        topic = w.TOPICS[0]
        ref = w.REFERENCES[topic]
        item = w.validate(self.sample(), topic, ref)
        self.assertEqual(item["series_id"], "impossible-survivors")
        self.assertEqual(item["topic_id"], "polar-bear")
        self.assertEqual(item["sources"], [ref[0]])
        self.assertIn("#ImpossibleSurvivors", item["hashtags"])
        bad = self.sample()
        bad["scenes"][1]["search_queries"] = ["brown bear", "forest snow"]
        with self.assertRaises(ValueError):
            w.validate(bad, topic, ref)
        bad = self.sample()
        bad["scenes"][0]["narration"] = "Cold is a real danger. How does an Arctic hunter stay warm?"
        with self.assertRaises(ValueError):
            w.validate(bad, topic, ref)
        with self.assertRaises(ValueError):
            w.validate(self.sample(), topic, None)

if __name__ == "__main__":
    unittest.main()
