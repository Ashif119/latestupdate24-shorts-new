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

from shorts import articles, policy, scriptgen, state  # noqa: E402

ART = articles.load_json_article(ROOT / "examples" / "sample_article.json", ROOT / "examples" / "sample_article.jpg")
SCRIPT = json.loads((ROOT / "examples" / "sample_script.json").read_text(encoding="utf-8"))


class ScriptValidation(unittest.TestCase):
    def test_sample_script_is_clean(self):
        _, errors, warnings = scriptgen.validate(copy.deepcopy(SCRIPT), ART.text)
        self.assertEqual(errors, [])
        self.assertEqual([w for w in warnings if 'words' not in w and 'clip' not in w], [], warnings)  # old sample predates clip scenes / the 60-85 word target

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


class GamingMode(unittest.TestCase):
    GART = articles.load_json_article(ROOT / "examples" / "sample_gaming_article.json")
    GSCRIPT = json.loads((ROOT / "examples" / "sample_gaming_script.json").read_text(encoding="utf-8"))

    def test_gaming_sample_validates_clean(self):
        _, errors, warnings = scriptgen.validate(copy.deepcopy(self.GSCRIPT), self.GART.text)
        self.assertEqual((errors, [w for w in warnings if 'clip' not in w]), ([], []))

    def test_new_template_errors_and_fact_check(self):
        s = copy.deepcopy(self.GSCRIPT)
        s["scenes"][1]["rows"] = [{"label": "Only one", "value": "x"}]
        _, errors, _ = scriptgen.validate(s, self.GART.text)
        self.assertTrue(any("facts" in e for e in errors))
        s = copy.deepcopy(self.GSCRIPT)
        s["scenes"][2]["events"][1]["what"] = "Moved to 30 May 2027"
        _, errors, warnings = scriptgen.validate(s, self.GART.text)
        self.assertEqual(errors, [])
        self.assertTrue(any("2027" in w for w in warnings), warnings)

    def test_policy_drops_photo_for_game_topics_only(self):
        self.assertEqual(policy.graphic_only_reason(self.GART), "gta")
        self.assertIsNone(policy.graphic_only_reason(ART))  # PM Surya Ghar article keeps its photo
        with mock.patch.dict("os.environ", {"KEEP_PHOTO": "1"}):
            self.assertIsNone(policy.graphic_only_reason(self.GART))
        with mock.patch.dict("os.environ", {"NO_PHOTO_KEYWORDS": "solar"}):
            self.assertEqual(policy.graphic_only_reason(ART), None)  # keyword only checked in title/keyword/description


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
        self.assertEqual([w for w in warnings if 'words' not in w and 'clip' not in w], [])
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
        fake.status_code = 200; fake.content = b"[]"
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


class TopicTests(unittest.TestCase):
    def test_everyday_topics_beat_institutional_ones(self):
        from shorts import topics
        good = topics.score("PM Surya Ghar Muft Bijli Yojana: Online Apply", "", "")
        mid = topics.score("PM Kisan Beneficiary Status aur eKYC", "", "")
        dry = topics.score("SEBI Remittance Order: Jalaj Agrawal", "", "")
        dry2 = topics.score("RBI Foreign Exchange Turnover Data", "", "")
        self.assertGreater(good, 0)
        self.assertGreater(mid, 0)
        self.assertLess(dry, 0)
        self.assertLess(dry2, 0)

    def test_selection_prefers_demand_and_skips_dry(self):
        import tempfile
        from unittest import mock
        from pathlib import Path
        from shorts import articles

        def post(i, title, date):
            return {"id": i, "date_gmt": date, "link": f"https://x/{i}", "title": {"rendered": title},
                    "content": {"rendered": "<p>body</p>"}, "excerpt": {"rendered": ""}}
        now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        iso = lambda d: (now - __import__("datetime").timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%S")
        posts = [post(1, "SEBI Order against Jalaj Agrawal", iso(0.1)),
                 post(2, "PM Kisan 22nd Installment Date: eKYC Deadline", iso(1)),
                 post(3, "Lok Sabha session productivity", iso(0.2))]
        resp = mock.Mock(status_code=200, content=b"x")
        resp.json.return_value = posts
        resp.raise_for_status = lambda: None
        with mock.patch.object(articles.requests, "get", return_value=resp), tempfile.TemporaryDirectory() as d:
            a = articles.fetch_wp_latest(set(), Path(d))
            self.assertEqual(a.id, "2")  # newest are dry -> skipped, demand topic wins
            self.assertIsNone(articles.fetch_wp_latest({"2"}, Path(d)))  # only dry ones left -> no video


class ClipScenes(unittest.TestCase):
    def _script(self):
        s = copy.deepcopy(SCRIPT)
        s["scenes"].insert(1, {"template": "clip", "label": "SOLAR ON ROOFTOPS", "visual": "stock",
                               "stock_query": "rooftop solar panels india!!", "narration_hinglish": "Chhat par solar lagwaiye.",
                               "narration_tts": "छत पर सोलर लगवाइए।"})
        return s

    def test_clip_scene_valid_and_query_sanitised(self):
        s, errors, warnings = scriptgen.validate(self._script(), ART.text, ART.links)
        self.assertEqual(errors, [])
        self.assertEqual(s["scenes"][1]["stock_query"], "rooftop solar panels india")
        self.assertFalse([w for w in warnings if "clip" in w])

    def test_screen_url_must_come_from_article(self):
        s = self._script()
        s["scenes"][1].update(visual="screen", screen_url="https://evil.example/login")
        s, errors, warnings = scriptgen.validate(s, ART.text, ART.links)
        self.assertEqual(errors, [])
        self.assertEqual((s["scenes"][1]["visual"], s["scenes"][1]["screen_url"]), ("stock", ""))
        self.assertTrue([w for w in warnings if "screen_url" in w])

    def test_clip_needs_visual(self):
        s = self._script()
        s["scenes"][1]["visual"] = "movie"
        _, errors, _ = scriptgen.validate(s, ART.text, ART.links)
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()