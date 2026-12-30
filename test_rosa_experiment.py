import unittest, tempfile, hashlib, subprocess
from pathlib import Path
from unittest.mock import patch
import rosa_experiment as e
import yt_guard as guard
import youtube_upload as yt

def fixture():
    desc="Beneran Bisa? Eksperimen dengan rekaman asli sumber. " + "Author: Example. https://example.org/video https://creativecommons.org/licenses/by/4.0/ Edited vertically and narrated."
    return {"series":"rosa-experiment","channel_id":e.CHANNEL,"ready_day":"2026-12-28","sha256":"a"*64,"size":2000,
        "voice":"Charon","engine":"gemini","file_id":"file_example_12345","qa":{k:True for k in e.QA},
        "title":"Contoh Eksperimen? | Beneran Bisa? #Shorts","description":desc,
        "author":"Example","source_url":"https://example.org/video","license_url":"https://creativecommons.org/licenses/by/4.0/",
        "modifications":"Edited vertically and narrated."}
class Test(unittest.TestCase):
    def test_valid(self): self.assertEqual(e.validate_manifest(fixture(),"2026-12-28")["voice"],"Charon")
    def test_wrong_channel(self):
        m=fixture();m["channel_id"]="other"
        with self.assertRaises(e.Hold): e.validate_manifest(m,"2026-12-28")
    def test_missing_qa(self):
        m=fixture(); m["qa"]["audio_review"]=False
        with self.assertRaises(e.Hold): e.validate_manifest(m,"2026-12-28")
    def test_stale_and_wrong_license(self):
        with self.assertRaises(e.Hold): e.validate_manifest(fixture(),"2026-12-29")
        m=fixture();m["license_url"]="https://creativecommons.org/licenses/by-nc/4.0/"
        with self.assertRaises(e.Hold): e.validate_manifest(m,"2026-12-28")
    def test_reservation_unknown(self):
        with patch.object(e,"reservation_state",return_value=({"state":"reserved","day":"2026-12-27"}, "sha")):
            with self.assertRaises(e.Hold):e.reserve("2026-12-28","a"*64)
    def test_reservation_same_day(self):
        with patch.object(e,"reservation_state",return_value=({"state":"verified","day":"2026-12-28","sha256":"b"*64}, "sha")):
            with self.assertRaises(e.Hold):e.reserve("2026-12-28","a"*64)
    def test_wita_day(self):
        self.assertEqual(e.published_day({"snippet":{"publishedAt":"2026-12-27T16:01:00Z"}}),"2026-12-28")
    def test_experiment_not_regular(self):
        today=guard.today_wita()
        records=[{"ch":"rosa","kind":k,"day":today} for k in ("short","short","long")]
        with patch.object(guard,"load_state",return_value=({"uploads":records},"sha")):
            self.assertTrue(guard.preflight("rosa","experiment",None,"Experiment test", "Long enough "*15).ok)
            self.assertFalse(guard.preflight("rosa","short",None,"Short test", "Long enough "*15).ok)
        records.append({"ch":"rosa","kind":"experiment","day":today})
        with patch.object(guard,"load_state",return_value=({"uploads":records},"sha")):
            self.assertFalse(guard.preflight("rosa","experiment",None,"Experiment test", "Long enough "*15).ok)
    def test_exp_does_not_reduce_regular_limit(self):
        records=[{"ch":"rosa","kind":k,"day":guard.today_wita()} for k in ("short","experiment")]
        with patch.object(guard,"load_state",return_value=({"uploads":records},"sha")):
            self.assertTrue(guard.preflight("rosa","short",None,"Regular", "Long enough "*15).ok)
    def test_strict_guard_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"test.mp4";f.write_bytes(b"x"*2000)
            with patch.object(yt.yt_guard,"load_state",return_value=({"uploads":[]},None)):
                res=yt.upload_short(f,"Title","Description",access_token="dummy",guard_kind="experiment",strict_guard=True)
                self.assertFalse(res["ok"]);self.assertEqual(res["kind"],"guard")
    def test_source_catalog_and_old_duplicate(self):
        import json
        import rosa_experiment_render as renderer
        entries=json.loads(Path("rosa_experiment_sources.json").read_text())
        entry=entries[0]
        renderer.validate(entry)
        self.assertEqual(renderer.choose([],entries),entry)
        with self.assertRaises(e.Hold):
            renderer.choose([],entries,[entry["source_sha1"]])
        with self.assertRaises(e.Hold):
            renderer.choose([{"snippet":{"description":"Sumber SHA-1: "+entry["source_sha1"]}}],entries)
    def test_direct_music_must_be_approved(self):
        import rosa_experiment_render as renderer
        with patch.dict("os.environ",{"ROSA_EXPERIMENT_MUSIC":""}):
            with self.assertRaises(e.Hold): renderer.render([],Path("."),"2026-12-28")
    def test_source_reservation_old_content(self):
        with patch.object(e,"reservation_state",return_value=({"state":"verified","day":"2026-12-27","used_sources":["c"*40]}, "sha")):
            with self.assertRaises(e.Hold):e.reserve("2026-12-28","a"*64,"c"*40)
    def test_wrong_kind_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"test.mp4";f.write_bytes(b"x"*2000)
            self.assertFalse(yt.upload_short(f,"title","desc",access_token="dummy",guard_kind="experiment")["ok"])

if __name__=="__main__": unittest.main()
