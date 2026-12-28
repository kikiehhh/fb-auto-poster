"""Offline regression tests for live Rosa safety; no provider or network calls."""
import ast
import copy
import sys
import unittest
from contextlib import nullcontext
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

# Load real function definitions without importing renderer/credential dependencies.
source = globals().get("_SOURCE") or Path(__file__).with_name("post_one.py").read_text()
names = {"_verify_final_mix", "_try_platform", "_share_to_other_platforms", "assemble_episode", "main"}
tree = ast.parse(source)
actual = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)]
                    + [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names], type_ignores=[])
ast.fix_missing_locations(actual)

class PostError(Exception):
    pass

def fresh():
    ns = dict(Path=Path, PostError=PostError, log=Mock(), scrub=lambda s: s, register_secret=Mock(), now_wita=lambda:None, post_slot=lambda t:"test-pagi", BASE=Path("."),
              BACKFILL=False, HASHTAGS={}, load_posted=lambda: [],
              current_slot_youtube=lambda records, now=None: None, current_slot_tiktok=lambda records, now=None: None,
              current_slot_instagram=lambda records, now=None: None, _instagram_caption=lambda meta: "caption")
    exec(compile(actual, "actual-post_one.py", "exec"), ns)
    return ns

class FakePath:
    def __init__(self, value): self.value = str(value)
    @property
    def name(self): return self.value.rsplit("/", 1)[-1]
    @property
    def stem(self): return self.name.rsplit(".", 1)[0]
    def __truediv__(self, piece): return FakePath(self.value + "/" + piece)
    def with_name(self, name): return FakePath(self.value.rsplit("/", 1)[0] + "/" + name)
    def __str__(self): return self.value
    def __repr__(self): return self.value
    def is_file(self): return True
    def stat(self): return NS(st_size=5000)
    def mkdir(self): pass

class Tests(unittest.TestCase):
    def providers(self):
        yt = NS(publish_youtube_short=Mock(return_value={"ok": True,"video_id":"yt1"}),
                write_job_summary=Mock(), yt_title=lambda h: h)
        tt = NS(publish_tiktok=Mock(return_value={"ok":True,"publish_id":"tt1"}))
        ig = NS(publish_instagram_reel=Mock(return_value={"ok":True,"media_id":"ig1"}))
        mail = NS(send_alert=Mock())
        return yt, tt, ig, mail, patch.dict(sys.modules, dict(youtube_upload=yt,tiktok_upload=tt,
                                                        ig_upload=ig,mailer=mail))
    def share(self, ns, path, meta, **kwargs):
        class P:
            def __init__(self, p): self.p = str(p)
            def is_file(self): return self.p != "missing"
            def stat(self): return NS(st_size=2000)
        ns["Path"] = P
        return ns["_share_to_other_platforms"](path, meta, **kwargs)
    def test_missing_exact_mix_never_substitutes_social(self):
        ns=fresh(); yt,tt,ig,mail,ctx=self.providers()
        with ctx:
            a,b,c=self.share(ns, "social", {"video_yt":"missing"})
        self.assertEqual(a["kind"],"media"); yt.publish_youtube_short.assert_not_called()
        self.assertTrue(b["ok"]); self.assertTrue(c["ok"])
    def test_later_provider_exception_preserves_prior_success(self):
        ns=fresh(); yt,tt,ig,mail,ctx=self.providers(); checkpoints=[]
        tt.publish_tiktok.side_effect=RuntimeError("unknown put result")
        yt.write_job_summary.side_effect=OSError("unavailable summary")
        with ctx:
            a,b,c=self.share(ns, "social", {"video_yt":"youtube"}, checkpoint=lambda k,v: checkpoints.append((k,v)))
        self.assertEqual(a["video_id"],"yt1"); self.assertEqual(b["kind"],"upload_unknown")
        self.assertEqual(c["media_id"],"ig1")
        self.assertEqual([k for k,v in checkpoints],["youtube","tiktok","instagram"])
        self.assertIs(checkpoints[0][1],a)
    def test_manual_youtube_only_never_contacts_social(self):
        ns=fresh(); yt,tt,ig,mail,ctx=self.providers()
        with ctx:
            a,b,c=self.share(ns, "youtube", {}, youtube_only=True)
        self.assertTrue(a["ok"]); self.assertTrue(b["skipped"]); self.assertTrue(c["skipped"])
        tt.publish_tiktok.assert_not_called(); ig.publish_instagram_reel.assert_not_called()
    def test_checkpoint_failure_stops_downstream_uploads(self):
        ns=fresh(); yt,tt,ig,mail,ctx=self.providers()
        with ctx:
            with self.assertRaises(OSError):
                self.share(ns,"social",{"video_yt":"youtube"},checkpoint=Mock(side_effect=OSError("ledger full")))
        yt.publish_youtube_short.assert_called_once()
        tt.publish_tiktok.assert_not_called(); ig.publish_instagram_reel.assert_not_called()
    def assembly(self, fail=False):
        ns=fresh(); episode=NS(MIN_CLIPS=2, MAX_CLIPS=2, MIN_PIECE=0.8, TTS_RATE="x",TTS_PITCH="x",
                      MUSIC_DUCK_DB=3, strict_rosa_short_voice=nullcontext, reset_narration_engine=Mock(),
                      synthesize_voice=Mock(return_value="Charon"), ffprobe_duration=lambda p:20.0,
                      load_timeline=lambda p:[], allocate_pieces=lambda duration,durs:[10.0,10.0],
                      vertical_segment=Mock(), concat_segments=Mock(), find_font=lambda:"font",
                      mux_voice_music_captions=Mock(), assert_narration_audible=Mock(),
                      assert_mix_contains_voice=Mock(return_value=0.95),
                      assert_mix_contains_music=Mock(return_value={"mix_low":-10.0,"delta":1.0}))
        hookgen=NS(generate_hook=lambda fact:{"spoken":"hook"},spoken_cta=lambda *args:"",caption_block=lambda *a,**k:"")
        ns.update(episode=episode,hook_gen=hookgen,sort_hits_striking_first=lambda x:x,download=Mock(),
                  pick_video_url=lambda x:"source",duration_of=lambda x:20.0,
                  pick_music=lambda *a,**k:FakePath("/music/bed"),_short_overlays=lambda *a:{},
                  audio_stream_ok=Mock(return_value=(True,"verified")))
        if fail:
            episode.assert_narration_audible.side_effect=lambda p,**kwargs: (_ for _ in ()).throw(RuntimeError("missing voice")) if p.name=="episode_yt.mp4" else None
        def run():
            return ns["assemble_episode"]("nature",[{"id":1},{"id":2}],{"id":"test","script":"s"},FakePath("/fake"),FakePath("/fake/episode.mp4"))
        return ns, episode, run
    def test_both_exact_outputs_pass_independent_audio_checks(self):
        ns,e,run=self.assembly(); meta=run()
        self.assertEqual(meta["video_yt"],"/fake/episode_yt.mp4")
        self.assertEqual([c.args[0].name for c in e.assert_narration_audible.call_args_list],["episode.mp4","episode_yt.mp4"])
        self.assertEqual([(c.args[0].name,c.args[1].name) for c in e.assert_mix_contains_voice.call_args_list],
                         [("episode.mp4","voice_social.mp3"),("episode_yt.mp4","voice_yt.mp3")])
        self.assertEqual([c.args[0].name for c in ns["audio_stream_ok"].call_args_list],["episode.mp4","episode_yt.mp4"])
    def test_identical_visual_parameters_compile_only_once(self):
        ns,e,run=self.assembly(); meta=run()
        self.assertEqual(e.vertical_segment.call_count,2)
        self.assertEqual(e.concat_segments.call_count,2)
        social, youtube = e.concat_segments.call_args_list
        self.assertEqual([str(p) for p in social.args[0]],[str(p) for p in youtube.args[0]])
        self.assertEqual(e.mux_voice_music_captions.call_count,2)
        self.assertEqual(meta["clip_ids"],[1,2])
    def test_different_exact_duration_does_not_reuse_segment(self):
        ns,e,run=self.assembly()
        e.allocate_pieces=Mock(side_effect=[[10.0,10.0],[10.00001,9.99999]])
        run()
        self.assertEqual(e.vertical_segment.call_count,4)
    def test_logo_zoom_and_black_are_separate_cache_keys(self):
        ns,e,run=self.assembly()
        e.load_timeline=lambda p:[p.name]
        e.plan_visual_shots=lambda timeline:(
            [{"kind":"clip","duration":2.0},{"kind":"black","duration":1.2},{"kind":"clip","duration":2.0}]
            if timeline[0]=="voice_social.srt" else
            [{"kind":"logo","duration":2.0},{"kind":"black","duration":1.2},{"kind":"clip","duration":2.0}]
        )
        e.make_black_segment=Mock()
        run()
        self.assertEqual(e.vertical_segment.call_count,3)  # only second clip identical
        self.assertEqual(e.make_black_segment.call_count,1)
        self.assertEqual([c.kwargs for c in e.vertical_segment.call_args_list],
                         [{"logo":False,"zoom":True},{"logo":False,"zoom":False},{"logo":True,"zoom":False}])
    def test_bad_youtube_mix_blocks_episode(self):
        ns,e,run=self.assembly(fail=True)
        with self.assertRaises(PostError): run()
        self.assertEqual(e.assert_narration_audible.call_count,2)
    def test_slot_history_anchors_completion_after_boundary(self):
        defs = {"post_slot","parse_posted_time","records_in_slot","successful_facebook_post","posts_in_slot",
                "current_slot_post","current_slot_attempt","successful_youtube_post","current_slot_youtube",
                "successful_tiktok_post","current_slot_tiktok","successful_instagram_post","current_slot_instagram"}
        slot_tree=ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)]
              + [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in defs],type_ignores=[])
        zone=ZoneInfo("Asia/Makassar"); day="2026-12-28"
        ns=dict(datetime=datetime, timedelta=timedelta, ZONE=zone, SLOT_MORNING_START=5,SLOT_EVENING_START=16)
        exec(compile(ast.fix_missing_locations(slot_tree),"slots","exec"),ns)
        before=datetime(2026,12,28,15,59,tzinfo=zone)
        after=datetime(2026,12,28,16,10,tzinfo=zone)
        yesterday=datetime(2026,12,27,23,59,tzinfo=zone)
        midnight=datetime(2026,12,28,0,10,tzinfo=zone)
        record={"timestamp":after.isoformat(),"slot":day+"-pagi","reel_id":"fb",
                "youtube":{"ok":True,"video_id":"y"},"tiktok":{"ok":True,"publish_id":"t"},
                "instagram":{"ok":True,"media_id":"i"}}
        for selector in ("current_slot_post","current_slot_attempt","current_slot_youtube","current_slot_tiktok","current_slot_instagram"):
            self.assertIs(ns[selector]([record],before),record)
            self.assertIsNone(ns[selector]([record],after))
        legacy={"timestamp":after.isoformat(),"youtube":{"ok":True,"video_id":"z"}}
        self.assertIs(ns["current_slot_youtube"]([legacy],after),legacy)
        self.assertIsNone(ns["current_slot_youtube"]([legacy],before))
        self.assertEqual(ns["post_slot"](yesterday),ns["post_slot"](midnight))
        backfill=dict(record,backfill=True)
        self.assertIsNone(ns["current_slot_youtube"]([backfill],before))
    def test_share_uses_original_slot_for_all_platforms(self):
        ns=fresh(); yt,tt,ig,mail,ctx=self.providers()
        start=datetime(2026,12,28,15,59,tzinfo=ZoneInfo("Asia/Makassar"))
        ns["now_wita"]=lambda:datetime(2026,12,28,16,30,tzinfo=start.tzinfo)
        check=Mock(return_value=None)
        for k in ("youtube","tiktok","instagram"): ns[f"current_slot_{k}"]=check
        with ctx:
            self.share(ns,"social",{"video_yt":"youtube"},now=start)
        self.assertEqual([c.args[1] for c in check.call_args_list],[start,start,start])
    def test_main_persists_earlier_ids_before_later_failure(self):
        ns=fresh(); records=[]; snapshots=[]
        args=NS(dry_run=False,fill_queue=False,test_local=False,youtube_only=False,backfill=False,theme=None)
        def append(rows,record):
            rows.append(record); snapshots.append(copy.deepcopy(rows))
        def share(dest,meta,checkpoint,now=None):
            checkpoint("youtube",{"ok":True,"video_id":"actual-youtube-id"})
            raise RuntimeError("later provider unavailable")
        ns.update(parse_args=lambda argv:args,Path=FakePath,tempfile=NS(mkdtemp=lambda **k:"/fake/work"),
                  shutil=NS(rmtree=Mock()),load_token=lambda:"mock", load_pixabay_key=lambda:"mock",
                  load_posted=lambda:records,now_wita=lambda:None,post_slot=lambda now:"today-pagi",
                  current_slot_post=lambda r,now=None:None,current_slot_attempt=lambda r,now=None:None,publish_short_reserve=lambda r,now=None:None,
                  os=NS(environ={}),pick_theme=lambda t:"nature",posted_ids=lambda r:set(),
                  make_episode=lambda *a,**k:{"caption":"caption"}, publish_pair=lambda *a:({"video_id":"facebook1"},{"ok":True}),
                  record_from_meta=lambda *a:{"reel_id":"facebook1"}, append_record=append,
                  save_posted=lambda r:snapshots.append(copy.deepcopy(r)),_clean_platform=lambda d:d,
                  _share_to_other_platforms=share)
        with patch.dict(sys.modules,{"rosa_gemini_lane":NS(configure_job=lambda *a,**k:None)}):
            self.assertEqual(ns["main"]([]),1)
        self.assertEqual(len(records),1)
        self.assertEqual(snapshots[0][0]["facebook_attempted"],True)
        self.assertEqual(snapshots[0][0]["slot"],"today-pagi")
        self.assertEqual(snapshots[-1][0]["youtube"]["video_id"],"actual-youtube-id")

if __name__ == "__main__":
    unittest.main()
