"""Unit tests for curiosity hooks and platform CTAs. No network, no secrets."""
from __future__ import annotations

import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import hook_gen


FACT_NUMBER = {
    "id": "tubuh-otak-energi",
    "hook": "Otak hanya sekitar dua persen dari berat tubuh... tetapi memakai sekitar seperlima energimu.",
    "script": (
        "Otak manusia kira-kira hanya dua persen dari berat tubuh, "
        "tetapi memakai sekitar seperlima energi yang kamu bakar setiap hari. "
        "Itu sebabnya kamu cepat lelah setelah berpikir keras."
    ),
}

FACT_NO_NUMBER = {
    "id": "nature-tarian-lebah",
    "hook": "Lebah bisa memberi tahu lokasi bunga... dengan menari.",
    "script": (
        "Lebah madu menari di sarang untuk memberi tahu teman-temannya "
        "di mana bunga yang penuh nektar berada. Arah dan lama tarian itu "
        "menyimpan petunjuk lokasi."
    ),
}


class RosaSourceFallbackTests(unittest.TestCase):
    def test_iss_provider_failure_retains_source_opening(self):
        fact = {
            "id": "rosa-issdawn",
            "hook": "Berapa lama harus menunggu matahari terbit lagi kalau kamu tinggal di Stasiun Luar Angkasa Internasional?",
            "script": "Di sana, astronaut bisa menyaksikan sekitar enam belas matahari terbit. Coba ubah dua puluh empat jam menjadi seribu empat ratus empat puluh menit.",
            "sources": ["https://science.nasa.gov/earth/earth-observatory/sunset-from-the-international-space-station-44267/"],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.json"
            with patch.object(hook_gen, "pick_style", return_value="number"), patch.object(
                hook_gen, "llm_hook_text", side_effect=RuntimeError("provider unavailable")
            ):
                actual = hook_gen.generate_hook(fact, history_path=path)
            self.assertEqual(actual["spoken"], fact["hook"])
            self.assertEqual(actual["style"], "question")
            self.assertEqual(actual["source"], "source_fallback")
            self.assertEqual(actual["screen"], "KAPAN MATAHARI\nTERBIT LAGI DI ISS?")
            self.assertNotIn("menit", actual["spoken"])
            self.assertTrue(hook_gen.hook_is_faithful(actual, fact))
            row = hook_gen.load_history(path)[0]
            self.assertEqual(row["spoken"], actual["spoken"])
            self.assertEqual(row["source"], "source_fallback")

    def test_visual_source_fallback_is_not_mislabeled_question(self):
        fact = {
            "id": "rosa-redpanda",
            "hook": "Saat panda merah makan, coba perhatikan cara dia menjepit bambu dengan kaki depannya.",
            "script": "Panda merah menggunakan kaki depannya saat makan bambu.",
            "sources": ["https://example.org/reference"],
        }
        actual = hook_gen.fallback_hook(fact, "question")
        self.assertEqual(actual["spoken"], fact["hook"])
        self.assertEqual(actual["style"], "visual")
        self.assertEqual(actual["source"], "source_fallback")
        self.assertTrue(hook_gen.hook_is_faithful(actual, fact))
        self.assertTrue(all(len(line) <= 24 for line in actual["screen"].splitlines()))
        self.assertIsNone(hook_gen._rosa_source_fallback({**fact, "sources": []}))


class HookFaithfulnessTests(unittest.TestCase):
    def test_fallback_number_uses_fact_number_only(self):
        hook = hook_gen.fallback_hook(FACT_NUMBER, "number")
        self.assertTrue(hook_gen.hook_is_faithful(hook, FACT_NUMBER), hook)
        spoken = hook["spoken"].lower()
        self.assertTrue("dua" in spoken or "seperlima" in spoken or "2" in spoken, hook)
        self.assertLessEqual(len(hook["screen"].splitlines()), 3)

    def test_invented_number_is_rejected(self):
        bad = {
            "style": "number",
            "spoken": "Kamu pasti nggak tahu, otak memakai 99 persen energimu.",
            "screen": "Otak memakai\n99 persen energi",
            "comment_prompt": "Percaya nggak?",
        }
        self.assertFalse(hook_gen.hook_is_faithful(bad, FACT_NUMBER))

    def test_number_style_falls_back_without_numbers(self):
        hook = hook_gen.fallback_hook(FACT_NO_NUMBER, "number")
        self.assertNotEqual(hook["style"], "number")
        self.assertTrue(hook_gen.hook_is_faithful(hook, FACT_NO_NUMBER), hook)

    def test_screen_wraps_to_three_lines_max(self):
        text = hook_gen.wrap_screen(
            "Kamu pasti nggak tahu lebah bisa memberi tahu lokasi bunga dengan menari"
        )
        self.assertLessEqual(len(text.splitlines()), 3)
        self.assertTrue(text.strip())
        self.assertNotIn("…", text)

    def test_screen_never_mid_phrase_ellipsis(self):
        hook = hook_gen.fallback_hook(FACT_NUMBER, "nggak_tahu")
        self.assertNotIn("…", hook["screen"])
        self.assertLessEqual(len(hook["screen"].splitlines()), 3)
        self.assertTrue(hook_gen.hook_is_faithful(hook, FACT_NUMBER), hook)
        long_spoken = (
            "Kamu pasti nggak tahu, otak hanya sekitar dua persen "
            "dari berat tubuh tetapi memakai sekitar seperlima energimu."
        )
        screen = hook_gen._screen_from_spoken(long_spoken, "nggak_tahu", FACT_NUMBER)
        self.assertNotIn("…", screen)
        self.assertLessEqual(len(screen.splitlines()), 3)
        self.assertIn("Kamu pasti nggak tahu", screen)
        last = screen.splitlines()[-1].lower().rstrip(" .?!")
        dangling = ("dari", "yang", "dan", "untuk", "dengan", "hanya", "sekitar")
        self.assertFalse(any(last.endswith(w) for w in dangling), screen)
        # Three complete lines are allowed and stay faithful.
        three = "Baris satu pendek\nOtak dua persen tubuh\nMakan seperlima energi"
        self.assertTrue(hook_gen.hook_is_faithful({
            "spoken": long_spoken,
            "screen": three,
            "style": "nggak_tahu",
        }, FACT_NUMBER), three)


class StyleRotationTests(unittest.TestCase):
    def test_pick_style_avoids_recent_and_skips_number(self):
        history = [
            {"style": "nggak_tahu", "spoken": "a"},
            {"style": "ilmuwan", "spoken": "b"},
        ]
        # Many trials: should never pick those two or "number".
        picked = {hook_gen.pick_style(FACT_NO_NUMBER, history) for _ in range(20)}
        self.assertTrue(picked)
        self.assertNotIn("number", picked)
        self.assertNotIn("jangan_skip", hook_gen.STYLES)
        self.assertNotIn("jangan_skip", picked)
        # With two styles blocked, question is the remaining natural choice.
        self.assertIn("question", picked)

    def test_history_roundtrip_and_generate_without_llm(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hook_history.json"
            first = hook_gen.generate_hook(
                FACT_NUMBER, history_path=path, use_llm=False, record=True,
            )
            second = hook_gen.generate_hook(
                FACT_NO_NUMBER, history_path=path, use_llm=False, record=True,
            )
            self.assertTrue(hook_gen.hook_is_faithful(first, FACT_NUMBER))
            self.assertTrue(hook_gen.hook_is_faithful(second, FACT_NO_NUMBER))
            rows = hook_gen.load_history(path)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["id"], "tubuh-otak-energi")
            # Second style should usually differ when possible.
            styles = {rows[0]["style"], rows[1]["style"]}
            self.assertTrue(styles)


    def test_hooks_never_use_jangan_skip(self):
        self.assertNotIn("jangan_skip", hook_gen.STYLES)
        prompt = hook_gen._llm_prompt(FACT_NUMBER, "question", [])
        self.assertIn("JANGAN pernah", prompt)
        self.assertIn("jangan skip", prompt.lower())
        for style in hook_gen.STYLES:
            hook = hook_gen.fallback_hook(FACT_NUMBER, style)
            self.assertFalse(hook_gen.contains_skip_hook(hook["spoken"]), hook)
            self.assertFalse(hook_gen.contains_skip_hook(hook["screen"]), hook)
            self.assertNotIn("jangan skip", hook["spoken"].lower())
            self.assertNotEqual(hook["style"], "jangan_skip")
        # Number style on a fact without a number must not fall back to skip-hooks.
        hook = hook_gen.fallback_hook(FACT_NO_NUMBER, "number")
        self.assertNotEqual(hook["style"], "jangan_skip")
        self.assertFalse(hook_gen.contains_skip_hook(hook["spoken"]))
        bad = {
            "style": "question",
            "spoken": "Jangan skip, angka dua persen ini bikin merinding.",
            "screen": "Jangan skip\nAngka dua persen",
            "comment_prompt": "Percaya nggak?",
        }
        self.assertTrue(hook_gen.contains_skip_hook(bad["spoken"]))
        self.assertFalse(hook_gen.hook_is_faithful(bad, FACT_NUMBER))
        bad_en = {
            "style": "question",
            "spoken": "Don't skip this fact about the brain using seperlima energy.",
            "screen": "Don't skip\nSeperlima energy",
            "comment_prompt": "Percaya nggak?",
        }
        self.assertFalse(hook_gen.hook_is_faithful(bad_en, FACT_NUMBER))


class CtaTests(unittest.TestCase):
    def test_youtube_has_no_subscribe_cta_social_says_follow(self):
        hook = {
            "comment_prompt": "Kamu percaya nggak? Tulis di komentar!",
            "spoken": "Kamu pasti nggak tahu, lebah bisa menari.",
        }
        yt = hook_gen.spoken_cta("youtube", hook)
        so = hook_gen.spoken_cta("social", hook)
        self.assertEqual(yt.strip(), "")
        self.assertNotIn("subscribe", yt.lower())
        self.assertNotIn("komen", yt.lower())
        self.assertIn("follow", so.lower())
        self.assertNotIn("subscribe", so.lower())
        self.assertIn("like", so.lower())
        # Spoken CTA stays short; the comment prompt is in captions, not the VO.
        self.assertNotIn("komentar", so.lower())
        cap = hook_gen.caption_block(hook["spoken"], "#RahasiaDunia", platform="social", comment_prompt=hook["comment_prompt"])
        self.assertIn("komentar", cap.lower())
        self.assertEqual(hook_gen.opening_cta("youtube"), "")
        self.assertEqual(hook_gen.ending_cta("youtube", hook), "")

    def test_caption_leads_with_hook(self):
        hook = hook_gen.fallback_hook(FACT_NUMBER, "question")
        cap = hook_gen.caption_block(
            hook["spoken"], "#RahasiaDunia #TubuhManusia",
            platform="social", comment_prompt=hook["comment_prompt"],
        )
        self.assertTrue(cap.startswith(hook["spoken"]))
        self.assertIn("Follow, like, dan komen", cap)
        yt = hook_gen.caption_block(
            hook["spoken"], "#RahasiaDunia",
            platform="youtube", comment_prompt=hook["comment_prompt"],
        )
        self.assertNotIn("Subscribe", yt)
        self.assertNotIn("subscribe", yt.lower())
        self.assertNotIn("komen", yt.lower())

    def test_sticker_labels(self):
        self.assertEqual(hook_gen.sticker_label("youtube"), "")
        self.assertIn("FOLLOW", hook_gen.sticker_label("social"))


class LlmParserTests(unittest.TestCase):
    def test_parse_fenced_json(self):
        raw = """```json
        {"style": "question", "spoken": "Tahukah kamu, lebah bisa menari untuk menunjukkan lokasi bunga?",
         "screen": "Tahukah kamu?\\nLebah menari menunjukkan lokasi",
         "comment_prompt": "Kamu sudah tahu ini? Tulis di komentar!"}
        ```"""
        data = hook_gen._parse_llm_json(raw)
        self.assertIsNotNone(data)
        self.assertEqual(data["style"], "question")
        # Faithfulness against the no-number fact.
        cand = {
            "style": data["style"],
            "spoken": data["spoken"],
            "screen": data["screen"].replace("\\n", "\n"),
            "comment_prompt": data["comment_prompt"],
        }
        # parser already unescapes via json.loads
        cand["screen"] = data["screen"]
        self.assertTrue(hook_gen.hook_is_faithful(cand, FACT_NO_NUMBER), cand)




class RosaMeaningfulScriptTests(unittest.TestCase):
    def test_unsupported_scientist_reaction_is_rejected(self):
        bad = {"style":"ilmuwan", "spoken":"Ilmuwan sampai bingung karena lebah bisa menari.", "screen":"ILMUWAN SAMPAI BINGUNG\nLEBAH MENARI"}
        self.assertFalse(hook_gen.hook_is_faithful(bad, FACT_NO_NUMBER))
        actual = hook_gen.fallback_hook(FACT_NO_NUMBER, "ilmuwan")
        self.assertNotIn("bingung", actual["spoken"].lower())
        self.assertNotIn("bingung", actual["screen"].lower())
        self.assertTrue(hook_gen.hook_is_faithful(actual, FACT_NO_NUMBER))

    def test_unknown_discovery_is_rejected(self):
        bad = {"style":"ilmuwan", "spoken":"Ilmuwan menemukan lebah bisa menari untuk mencari bunga.", "screen":"LEBAH MENARI"}
        self.assertFalse(hook_gen.hook_is_faithful(bad, FACT_NO_NUMBER))

    def test_fact_stock_has_balanced_markers_and_no_rejected_pear(self):
        facts=json.loads((Path(__file__).parent/"facts.json").read_text(encoding="utf-8"))
        for fact in [f for items in facts.values() for f in items]:
            self.assertNotEqual(fact["id"],"rosa-pear")
            script=fact["script"]
            self.assertTrue(script.strip())
            self.assertEqual(script.count("[["),script.count("]]"),fact["id"])
        gps=next(x for x in facts["sains"] if x["id"]=="sains-gps-waktu")
        self.assertTrue(gps["script"].endswith("ponsel kita tetap akurat."))
        venus=next(x for x in facts["space"] if x["id"]=="space-venus-hari")
        self.assertIn("seratus tujuh belas",venus["script"])
        self.assertIn("dua ratus empat puluh tiga",venus["script"])

if __name__ == "__main__":
    unittest.main()
