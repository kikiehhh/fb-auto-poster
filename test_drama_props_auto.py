"""BT-62 prop consistency gate + prop library (t875u: 'ketuk piano hantu' but no piano on screen)."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("DRAMA_PROPS_DRIVE", "0")
import drama_props_auto as PA  # noqa: E402

PIANO_SCENE = {"set": "rumah_angker", "cast": ["bayu", "udin"], "lines": [
    {"who": "bayu", "text": "Guys, lihat. Aku ketuk piano hantu, nggak ada apa-apa. Aku memang pemberani!", "dir": "sombong"},
    {"who": "udin", "text": "Bang, sinyalnya tinggal satu garis.", "dir": "takut"}]}


class ExtractTest(unittest.TestCase):
    def test_piano_interact(self):
        got = PA.keyword_extract(PIANO_SCENE, lib={})
        p = [o for o in got if o["slug"] == "piano"]
        self.assertTrue(p)
        self.assertEqual(p[0]["relation"], "interact")
        self.assertEqual(p[0]["who"], "bayu")

    def test_caption_and_names(self):
        sc = {"set": "warkop_pinggir", "cast": ["nicol", "ucil"], "lines": [],
              "steps": [{"do": "caption", "text": "UCIL LARI BAWA AMPLOP ARISAN"}]}
        got = PA.keyword_extract(sc, lib={}, names={"ucil": "Ucil"})
        a = [o for o in got if o["slug"] == "amplop"]
        self.assertTrue(a and a[0]["relation"] == "interact" and a[0]["who"] == "ucil")

    def test_mention_and_negation_ignored(self):
        sc = {"set": "kamar_bayu", "cast": ["bayu"], "lines": [
            {"who": "bayu", "text": "Katanya dia bawa golok. Di sini nggak ada piano.", "dir": ""}]}
        got = [o for o in PA.keyword_extract(sc, lib={}) if o["relation"] != "mention"]
        self.assertFalse([o for o in got if o["slug"] in ("piano",)])
        self.assertFalse([o for o in got if "golok" in o["obj"]])

    def test_find_alias(self):
        self.assertEqual(PA.find("kursi kayu jati"), "kursi")
        self.assertEqual(PA.find("Revo"), "motor_parkir")
        self.assertEqual(PA.find("wheelchair"), "kursi_roda")


class ResolveTest(unittest.TestCase):
    def test_set_piano_known_position(self):
        n = dict(obj="piano hantu", slug="piano", relation="interact")
        self.assertEqual(PA.resolve(n, {"set": "gedung_tua"}, lib={}), "set_pos")
        self.assertEqual(n["set_span"], (1240, 1560))

    def test_missing_without_library(self):
        n = dict(obj="piano", slug="piano", relation="interact")
        self.assertEqual(PA.resolve(n, {"set": "rumah_angker"}, lib={}), "missing")


class LibraryAndStagingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old = PA.LIB
        PA.LIB = self.tmp
        PA._SPR.clear()

    def tearDown(self):
        PA.LIB = self.old
        PA._SPR.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_make_and_reuse(self):
        m = PA.make("piano tua", judge=False, drive=False)
        self.assertEqual(m["slug"], "piano")
        self.assertTrue(Path(m["path"]).exists())
        ok, det = PA.qa_deterministic(__import__("PIL.Image", fromlist=["Image"]).open(m["path"]).convert("RGBA"))
        self.assertTrue(ok, det)
        self.assertTrue(PA.make("piano hantu", judge=False, drive=False)["reused"])
        spr, piv = PA.sprite("lib:piano", 1.0)
        self.assertAlmostEqual(spr.height, 420 * (1 + 2 * 14 / 430) * 1.0, delta=40)

    def test_gate_generates_and_stages_piano(self):
        ep = {"scenes": [dict(PIANO_SCENE)]}
        rep = PA.gate_episode(ep, use_ai=False, generate=True, judge=False, drive=False)
        self.assertIn("piano", rep["generated"])
        self.assertFalse(rep["hold_reasons"])
        scn = dict(bg="rumah_angker", actors={"bayu": dict(x=700), "udin": dict(x=1220)},
                   beats=[("cam", "wide"), ("say", "bayu", PIANO_SCENE["lines"][0]["text"], dict(cam=("med", "bayu")))])
        PA.stage_scene(ep["scenes"][0], scn)
        props = [p for p in scn["props"].values() if p["kind"] == "lib:piano"]
        self.assertEqual(len(props), 1)
        p = props[0]
        self.assertLess(abs(p["x"] - 700), PA.BODY_HALF + 300 + 10)             # right next to Bayu
        self.assertGreater(abs(p["x"] - 1220), 260 + PA.BODY_HALF - 1)          # not on Udin
        self.assertEqual(scn["beats"][1][3]["cam"][0], "pt")                    # the line frames Bayu + piano
        self.assertFalse(PA.staging_problems(ep))

    def test_set_piano_walk(self):
        sc = dict(PIANO_SCENE, set="gedung_tua")
        sc["_prop_needs"] = [dict(obj="piano", slug="piano", who="bayu", relation="interact", status="set_pos",
                                  set_span=(1240, 1560), line_text=sc["lines"][0]["text"])]
        scn = dict(bg="gedung_tua", actors={"bayu": dict(x=500), "udin": dict(x=900)},
                   beats=[("cam", "wide"), ("say", "bayu", sc["lines"][0]["text"], dict(cam=("med", "bayu")))])
        PA.stage_scene(sc, scn)
        walks = [b for b in scn["beats"] if b[0] == "walk" and b[1] == "bayu"]
        self.assertTrue(walks)
        self.assertTrue(1180 <= walks[0][2] <= 1240 or 1560 <= walks[0][2] <= 1620)   # beside the piano
        self.assertGreaterEqual(abs(walks[0][2] - 900), PA.MIN_GAP)                    # never onto Udin

    def test_never_in_water(self):
        PA.make("kursi", judge=False, drive=False)
        lib = PA.library()
        scn = dict(bg="danau_diamond", actors={"bayu": dict(x=700)}, beats=[("say", "bayu", "x", {})])
        x, side, _d = PA._place_beside(scn, "danau_diamond", 700, 1000, {}, lib["kursi"]["width_world"], 1)
        if x is not None:
            import drama_zones as Z
            self.assertFalse(Z.is_water("danau_diamond", x, 986))
            self.assertTrue(Z.is_walkable("danau_diamond", x, 986))

    def test_held_prop_goes_to_hand(self):
        PA.make("amplop arisan", judge=False, drive=False)
        sc = {"set": "warkop_pinggir", "cast": ["ucil"], "lines": [{"who": "ucil", "text": "Aku bawa amplop arisan!", "dir": ""}]}
        PA.gate_episode({"scenes": [sc]}, use_ai=False, generate=True, judge=False, drive=False)
        scn = dict(bg="warkop_pinggir", actors={"ucil": dict(x=900)},
                   beats=[("say", "ucil", "Aku bawa amplop arisan!", dict(prop=None)), ("set", "ucil", dict(gesture="idle", prop=None))])
        PA.stage_scene(sc, scn)
        self.assertEqual(scn["beats"][0][3]["prop"], "lib:amplop")


if __name__ == "__main__":
    unittest.main()
