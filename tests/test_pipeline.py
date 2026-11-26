"""Offline tests (no API keys, no internet): python -m unittest discover -s tests"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shorts import articles, scriptgen, state  # noqa: E402

ART = articles.load_json_article(ROOT / "examples" / "sample_article.json", ROOT / "examples" / "sample_article.jpg")
SCRIPT = json.loads((ROOT / "examples" / "sample_script.json").read_text(encoding="utf-8"))


class ScriptValidation(unittest.TestCase):
    def test_sample_script_is_clean(self):
        _, errors, warnings = scriptgen.validate(copy.deepcopy(SCRIPT), ART.text)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [], warnings)

    def test_wrong_number_is_flagged(self):
        s = copy.deepcopy(SCRIPT)
        s["scenes"][2]["footer1"] = "Max ₹87,000 per home"
        _, errors, warnings = scriptgen.validate(s, ART.text)
        self.assertEqual(errors, [])
        self.assertTrue(any("87000" in w for w in warnings), warnings)

    def test_structure_errors(self):
        s = copy.deepcopy(SCRIPT)
        s["scenes"][0]["template"] = "stat"
        _, errors, _ = scriptgen.validate(s, ART.text)
        self.assertTrue(any("hook" in e for e in errors))
        s = copy.deepcopy(SCRIPT)
        del s["scenes"][3]["items"]
        _, errors, _ = scriptgen.validate(s, ART.text)
        self.assertTrue(any("items" in e for e in errors))


class GeminiProvider(unittest.TestCase):
    def _resp(self, parts, ok=True, code=200):
        r = mock.Mock(); r.ok = ok; r.status_code = code; r.text = "err"
        r.json.return_value = {"candidates": [{"content": {"parts": parts}, "finishReason": "STOP"}]}
        return r

    def test_provider_auto_selection(self):
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "", "GEMINI_API_KEY": "g"}):
            self.assertEqual(scriptgen._provider(), "gemini")
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "a", "GEMINI_API_KEY": "g"}):
            self.assertEqual(scriptgen._provider(), "anthropic")
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "", "GEMINI_API_KEY": ""}):
            with self.assertRaises(RuntimeError):
                scriptgen._provider()

    def test_gemini_generate_end_to_end_with_mock(self):
        good = json.dumps(SCRIPT, ensure_ascii=False)
        resp = self._resp([{"text": "thinking...", "thought": True}, {"text": good}])
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "", "GEMINI_API_KEY": "g"}), \
                mock.patch("requests.post", return_value=resp) as post:
            script, warnings = scriptgen.generate(ART)
        self.assertEqual(warnings, [])
        self.assertEqual(len(script["scenes"]), 6)
        sent = post.call_args.kwargs
        self.assertEqual(sent["headers"]["x-goog-api-key"], "g")
        self.assertEqual(sent["json"]["generationConfig"]["responseMimeType"], "application/json")


class Sources(unittest.TestCase):
    def test_article_json_loaded(self):
        self.assertIn("PM Surya Ghar", ART.title)
        self.assertTrue(ART.image and ART.image.exists())
        self.assertGreater(len(ART.text), 1000)

    def test_wordpress_picks_newest_unprocessed(self):
        posts = [
            {"id": 3, "date_gmt": "2999-01-01T00:00:00", "title": {"rendered": "Done &amp; dusted"},
             "content": {"rendered": "<p>x</p>"}, "link": "https://e/3"},
            {"id": 2, "date_gmt": "2999-01-01T00:00:00", "title": {"rendered": "Fresh"},
             "content": {"rendered": "<p>Subsidy <a href='https://pmsuryaghar.gov.in'>portal</a></p>"},
             "link": "https://e/2"},
        ]
        fake = mock.Mock(); fake.json.return_value = posts; fake.raise_for_status.return_value = None
        with mock.patch.object(articles.requests, "get", return_value=fake), tempfile.TemporaryDirectory() as d:
            a = articles.fetch_wp_latest({"3"}, Path(d))
            self.assertEqual(a.id, "2")
            self.assertEqual(a.links, ["https://pmsuryaghar.gov.in"])
            self.assertIsNone(articles.fetch_wp_latest({"2", "3"}, Path(d)))


class Ledger(unittest.TestCase):
    def test_mark_and_lookup(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(state, "STATE_FILE", Path(d) / "p.json"):
            self.assertEqual(state.done_ids(), set())
            state.mark("a1", "built", title="t")
            state.mark("a1", "uploaded", video_id="v")
            self.assertEqual(state.done_ids(), {"a1"})
            self.assertEqual(state.load()[0]["status"], "uploaded")
            self.assertEqual(state.load()[0]["title"], "t")  # earlier fields are kept


if __name__ == "__main__":
    unittest.main()
