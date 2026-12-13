"""t859u / t861u: expression logic, Bayu openers, Suzuki full-volume trait, arc RS scripts."""
import json
import unittest
from pathlib import Path

import drama_expr as EX
import drama_openers as OP
import drama_suzuki as SZ

ROOT = Path(__file__).resolve().parent


def _sc(lines, **kw):
    d = dict(set="rs_lorong", time="night", cast=sorted({l["who"] for l in lines}), lines=lines)
    d.update(kw)
    return d


class ExprInference(unittest.TestCase):
    def test_ghost_scene_turns_smiles_into_fear(self):
        ep = dict(scenes=[_sc([dict(who="suster_ngesot", text="Pasien baru?", emo="normal"),
                               dict(who="bayu", text="Halo, Sus.", emo="happy"),
                               dict(who="iqbal", text="Hehe, lucu ya.", emo="happy", beat="joke")], mood="spooky")])
        EX.infer_episode(ep)
        sc = ep["scenes"][0]
        self.assertNotIn(sc["lines"][1]["emo"], EX.SMILE)
        self.assertEqual(sc["lines"][0]["emo"], "normal")         # ghosts keep their own face
        self.assertEqual(sc["lines"][2]["emo"], "happy")          # explicit joke beat may smile
        self.assertEqual(sc["face_rest"], "scared")

    def test_running_line_gets_effort_face(self):
        ep = dict(scenes=[_sc([dict(who="bayu", text="Ayo!", emo="happy",
                                    after=[dict(do="run", who="bayu", direction="left", distance=1000, dur=1.5)])],
                              set="jalan", time="day")])
        EX.infer_episode(ep)
        self.assertIn(ep["scenes"][0]["lines"][0]["emo"], ("strain", "scared"))

    def test_daytime_comedy_untouched(self):
        ep = dict(scenes=[_sc([dict(who="bayu", text="Warkop Mbak Tari!", emo="happy")], set="warung_kopi", time="day")])
        EX.infer_episode(ep)
        self.assertEqual(ep["scenes"][0]["lines"][0]["emo"], "happy")
        self.assertNotIn("face_rest", ep["scenes"][0])

    def test_apply_beats(self):
        beats = [("set", "bayu", {"expr": "smug"}), ("run", "bayu", 100, 1.0),
                 ("say", "udin", "hehe", {"expr": "happy", "joy": True}), ("say", "bayu", "wah", {"expr": "happy"})]
        out = EX.apply_beats(beats, "scared")
        self.assertEqual(out[0][2]["expr"], "scared")
        self.assertEqual(out[1][0], "set")                         # effort face before the run
        self.assertNotIn(out[1][2]["expr"], EX.SMILE)
        joy = [b for b in out if b[0] == "say" and b[1] == "udin"][0]
        self.assertEqual(joy[3]["expr"], "happy")
        self.assertIn(("set", "udin", {"expr": "scared"}), out)    # back to fear after the joke
        self.assertEqual([b for b in out if b[0] == "say" and b[1] == "bayu"][0][3]["expr"], "scared")

    def test_check_episode_flags_smile(self):
        ep = dict(scenes=[_sc([dict(who="hantu_dokter", text="Operasi.", emo="angry"), dict(who="bayu", text="Hai", emo="happy")])])
        self.assertTrue(EX.check_episode(ep))


class Openers(unittest.TestCase):
    def test_stale_formula_rejected(self):
        self.assertTrue(OP.problems("Halo guys, balik lagi sama Bayu! Penonton dua orang, rekor baru!", []))

    def test_repeat_rejected_and_fresh_ok(self):
        self.assertTrue(OP.problems("Psst guys aku bisik-bisik ya", ["Psst guys, aku bisik-bisik ya."]))
        self.assertFalse(OP.problems("MUNDUR, MAS! MUNDUR! Kami di sini!", ["Psst guys, aku bisik-bisik ya."]))

    def test_rule_text(self):
        self.assertIn("rekor", OP.prompt_rule(30, recent=["a"]).lower())


class Suzuki(unittest.TestCase):
    def test_random_full_volume_track(self):
        ep = dict(id="epX", scenes=[dict(set="angkot_dalam", cast=["suzuki", "bayu"], lines=[
            dict(who="suzuki", text="Naik, Cong!", dir=""), dict(who="bayu", text="Mas, kecilin!", dir="")])])
        fixes = SZ.apply(ep)
        self.assertTrue(fixes)
        cue = ep["scenes"][0]["lines"][0]["before"][0]
        self.assertTrue(cue["track"].startswith("dj_"))
        self.assertGreaterEqual(cue["gain"], 1.0)
        self.assertIn("BERTERIAK", ep["scenes"][0]["lines"][1]["dir"])
        self.assertEqual(SZ.apply(ep), [])                         # idempotent


class ArcRS(unittest.TestCase):
    def test_arc_scripts(self):
        import drama_arc_rs as A
        import drama_satpam as SP
        eps = A.build()
        self.assertEqual([e["id"] for e in eps], ["ep17", "ep18", "ep19", "ep20", "ep21"])
        openers = []
        for ep in eps:
            self.assertEqual(SP.check_script(json.loads(json.dumps(ep))), [], ep["id"])
            self.assertEqual(EX.check_episode(ep), [], ep["id"])
            o = OP.first_bayu_line(ep)
            self.assertFalse(OP.problems(o, openers), (ep["id"], o))
            openers.append(o)
            for sc in ep["scenes"]:
                if sc["set"] == "warung_kopi" and any(l["who"] == "tari" for s in ep["scenes"] for l in s["lines"]):
                    pass
                runs = [x for x in (sc.get("steps") or []) if x.get("do") == "run"]
                if sc.get("run_continuation"):
                    self.assertTrue(runs and runs[0]["distance"] >= 900, (ep["id"], sc["set"]))
        self.assertTrue(eps[-1]["final"])


if __name__ == "__main__":
    unittest.main()
