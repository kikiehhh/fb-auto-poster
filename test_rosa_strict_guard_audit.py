"""Rosa strict upload safety regression tests. All provider/network calls mocked."""
import json
import sys
import unittest
import urllib.request
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
from unittest.mock import Mock, patch

def module(name, source):
    mod=ModuleType(name)
    mod.__file__=str(Path.cwd()/f"{name}.py")
    sys.modules[name]=mod
    exec(compile(source, mod.__file__, "exec"),mod.__dict__)
    return mod

g=module("guard_audit_fixture",globals().get("_GUARD") or Path(__file__).with_name("yt_guard.py").read_text())
with patch.dict(sys.modules,{"yt_guard":g}):
    y=module("upload_audit_fixture",globals().get("_UPLOADER") or Path(__file__).with_name("youtube_upload.py").read_text())

class GuardTests(unittest.TestCase):
    def state(self, uploads=()):
        return {"version":1,"uploads":list(uploads)}
    def live(self, items=()):
        return list(items)
    def preflight(self):
        return g.preflight("rosa","short",Path(sys.executable), "new title", "new description",token="mock",strict=True)
    def test_persistent_state_missing_blocks_preflight(self):
        with patch.object(g,"load_state",return_value=(self.state(),None)):
            with self.assertRaisesRegex(RuntimeError,"Persistent guard"): self.preflight()
    def test_cap_is_still_enforced_before_network_and_fingerprint(self):
        entries=[{"ch":"rosa","kind":"short","id":x,"day":g.today_wita()} for x in ("a","b")]
        with patch.object(g,"load_state",return_value=(self.state(entries),"sha")), patch.object(g,"recent_from_youtube") as live:
            result=self.preflight()
        self.assertFalse(result.ok); self.assertIn("batas harian",result.reasons[0]); live.assert_not_called()
    def test_live_history_unavailable_holds(self):
        with patch.object(g,"load_state",return_value=(self.state(),"sha")), patch.object(g,"recent_from_youtube",side_effect=OSError):
            with self.assertRaises(OSError): self.preflight()
    def test_untracked_upload_today_holds(self):
        with patch.object(g,"load_state",return_value=(self.state(),"sha")), patch.object(g,"recent_from_youtube",return_value=[{"id":"manual","day":g.today_wita()}]):
            result=self.preflight()
        self.assertFalse(result.ok); self.assertIn("outside today's",result.reasons[0])
    def test_missing_fingerprint_holds(self):
        with patch.object(g,"load_state",return_value=(self.state(),"sha")), patch.object(g,"recent_from_youtube",return_value=[]), patch.object(g,"fingerprint",return_value={"sha":"x","dur":20,"vh":[],"env":""}):
            with self.assertRaisesRegex(RuntimeError,"fingerprint incomplete"): self.preflight()
    def test_valid_remote_live_and_fingerprint_pass(self):
        fp={"sha":"x","dur":20,"vh":["0"]*16,"env":"123","asha":"e"}
        with patch.object(g,"load_state",return_value=(self.state(),"sha")), patch.object(g,"recent_from_youtube",return_value=[]) as live, patch.object(g,"fingerprint",return_value=fp):
            result=self.preflight()
        self.assertTrue(result.ok); self.assertEqual(result.fp,fp); live.assert_called_once_with("mock",strict=True,expected_channel_id=g.ROSA_CHANNEL_ID)
    def test_wrong_channel_token_rejected(self):
        def reply(data):
            r=Mock(); r.__enter__=Mock(return_value=r); r.__exit__=Mock(return_value=False);r.read=Mock(return_value=json.dumps(data).encode());return r
        with patch.object(urllib.request,"urlopen",return_value=reply({"items":[{"id":"wrong","contentDetails":{"relatedPlaylists":{"uploads":"wrong"}}}]})):
            with self.assertRaisesRegex(RuntimeError,"channel identity"): g.recent_from_youtube("mock",strict=True,expected_channel_id=g.ROSA_CHANNEL_ID)
    def test_live_wita_boundary_date(self):
        def reply(data):
            r=Mock(); r.__enter__=Mock(return_value=r); r.__exit__=Mock(return_value=False);r.read=Mock(return_value=json.dumps(data).encode());return r
        ch={"items":[{"id":g.ROSA_CHANNEL_ID,"contentDetails":{"relatedPlaylists":{"uploads":"playlist"}}}]}
        pl={"items":[{"snippet":{"resourceId":{"videoId":"live"},"title":"Title","publishedAt":"2026-12-27T16:01:00Z"}}]}
        with patch.object(urllib.request,"urlopen",side_effect=[reply(ch),reply(pl)]):
            items=g.recent_from_youtube("mock",strict=True,expected_channel_id=g.ROSA_CHANNEL_ID)
        self.assertEqual(items[0]["day"],"2026-12-28")
    def test_strict_record_cannot_treat_local_mirror_as_remote(self):
        with patch.object(g,"load_state",return_value=(self.state([{"id":"known"}]),None)):
            with self.assertRaisesRegex(RuntimeError,"Persistent guard"): g.append_entry({"id":"known"},strict=True)

class UploadTests(unittest.TestCase):
    def setUp(self):
        self.files={}
        files=self.files
        class P:
            def __init__(self,p): self.p=str(p)
            def __str__(self):return self.p
            def __truediv__(self,other):return P(self.p+"/"+other)
            def is_file(self):return self.p in files or self.p=="video"
            def stat(self):return NS(st_size=2000)
            def write_text(self,s,**k):files[self.p]=s
            def read_text(self,**k):return files[self.p]
            def chmod(self,*a):pass
        self.P=P
        self.pre=NS(ok=True,changed=[],reasons=[],title="title",description="description",tags=[])
        self.guard=NS(preflight=Mock(return_value=self.pre),jitter_sleep=Mock(),record=Mock(return_value=True))
        self.patches=[patch.object(y,"Path",P),patch.object(y,"yt_guard",self.guard),
                      patch.object(y.tempfile,"mkdtemp",return_value="/fake"),
                      patch("shutil.rmtree"),patch.object(y,"_log")]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
    def run_upload(self):return y.upload_short(self.P("video"),"title","description",access_token="mock")
    def test_missing_guard_never_initiates_upload(self):
        with patch.object(y,"yt_guard",None), patch.object(y.subprocess,"run") as run:
            result=self.run_upload()
        self.assertEqual(result["kind"],"guard");run.assert_not_called()
    def test_guard_error_never_initiates_upload(self):
        self.guard.preflight.side_effect=RuntimeError("Persistent guard state unavailable")
        with patch.object(y.subprocess,"run") as run:result=self.run_upload()
        self.assertEqual(result["kind"],"guard");run.assert_not_called()
    def test_http_400_never_strips_disclosure(self):
        def request(cmd,**kwargs):
            self.files["/fake/init.hdr"]="HTTP/1.1 400 Bad Request"
            return NS(returncode=0,stdout="bad",stderr="")
        with patch.object(y.subprocess,"run",side_effect=request) as run:
            result=self.run_upload()
        self.assertFalse(result["ok"]);self.assertEqual(run.call_count,1)
        self.assertTrue(json.loads(self.files["/fake/meta.json"])["status"]["containsSyntheticMedia"])
    def test_upload_id_survives_status_or_ledger_failure(self):
        def request(cmd,**kwargs):
            if "-X" in cmd and cmd[cmd.index("-X")+1]=="POST":
                self.files["/fake/init.hdr"]="HTTP/1.1 200 OK\nLocation: https://upload.invalid/example"
                return NS(returncode=0,stdout="",stderr="")
            return NS(returncode=0,stdout='{"id":"known-id"}',stderr="")
        self.guard.record.side_effect=OSError
        with patch.object(y.subprocess,"run",side_effect=request),patch.object(y,"_fetch_status",side_effect=OSError):
            result=self.run_upload()
        self.assertEqual(result["video_id"],"known-id");self.assertTrue(result["ok"])
        self.assertEqual(result["privacy_status"],"unknown");self.assertFalse(result["guard_recorded"])
        self.guard.record.assert_called_once_with(self.pre,"known-id","https://www.youtube.com/shorts/known-id",strict=True)

if __name__=="__main__":
    unittest.main()
