"""Render a curated, licensed silent demo using the existing Rosa Charon lane.

No source is accepted solely from a search result; every catalog entry requires
a verified license, file checksum, reviewed source and honest observed-result script.
"""
from __future__ import annotations
import hashlib,json,os,re,subprocess
from pathlib import Path
from urllib.parse import quote,urlparse
from urllib.request import Request,urlopen
import rosa_experiment as gate

BASE=Path(__file__).resolve().parent
CATALOG=BASE/"rosa_experiment_sources.json"
MUSIC_ROOT=BASE/"music"/"rosa-original"
ALLOWED_MUSIC="rosa-bed-01-bengkel-kecil.mp3"
MAX_SOURCE=80*1024*1024

def ff(args,timeout=180):
    p=subprocess.run(args,capture_output=True,timeout=timeout)
    gate.require(p.returncode==0,"Render/inspection failed")
    return p.stdout

def source_url(filename):
    name=filename.replace(" ","_")
    digest=hashlib.md5(name.encode()).hexdigest()
    return "https://upload.wikimedia.org/wikipedia/commons/"+digest[0]+"/"+digest[:2]+"/"+quote(name)

def choose(recent,entries,used_sources=()):
    for item in entries:
        if item.get("source_sha1") in used_sources:
            continue
        title=item.get("title","")
        marker="Sumber SHA-1: "+item.get("source_sha1","")
        if any(r.get("snippet",{}).get("title")==title or marker in r.get("snippet",{}).get("description","") for r in recent):
            continue
        if item.get("source_reviewed") is True:
            return item
    raise gate.Hold("No new reviewed licensed source in catalog")

def validate(item):
    gate.require(item.get("source_reviewed") is True,"Source review missing")
    gate.require(item.get("license_url") in gate.LICENSES,"Invalid catalog license")
    gate.require(re.fullmatch("[a-f0-9]{40}",item.get("source_sha1","")),"Invalid source checksum")
    gate.require(item.get("silent_verified") is True,"Source audio not verified silent")
    gate.require(item.get("source_url","").startswith("https://commons.wikimedia.org/wiki/File:"),"Invalid source page")
    gate.require(3<=len(item["hook_lines"])<=3 and all(len(x)<=32 for x in item["hook_lines"]),"Title template exceeds width")
    gate.require(100<=len(item["narration"])<=650,"Narration length invalid")
    gate.require(len(item["title"])<=100 and "#Shorts" in item["title"],"Invalid title")

def download_verified(item,work):
    validate(item)
    path=work/"source.webm"
    url=source_url(item["filename"])
    req=Request(url,headers={"User-Agent":"RahasiaDunia verified educational media/1.0"})
    h=hashlib.sha1();n=0
    with urlopen(req,timeout=120) as r, path.open("wb") as w:
        gate.require(urlparse(r.geturl()).hostname=="upload.wikimedia.org","Unexpected source host")
        while True:
            b=r.read(1024*1024)
            if not b: break
            n+=len(b);gate.require(n<=MAX_SOURCE,"Source too large");h.update(b);w.write(b)
    gate.require(h.hexdigest()==item["source_sha1"],"Source checksum changed")
    p=json.loads(ff(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)]))
    gate.require(any(x.get("codec_type")=="video" for x in p["streams"]),"No source video")
    gate.require(not any(x.get("codec_type")=="audio" for x in p["streams"]),"Source is not silent")
    return path,float(p["format"]["duration"])

def visual_filter(source_seconds,duration):
    # Preserve the full source picture, never crop out the result; slow/fast
    # adjustment is explicitly disclosed on screen and in description.
    ratio=duration/source_seconds
    return (f"setpts={ratio:.8f}*PTS,scale=720:720:force_original_aspect_ratio=decrease,"
      "pad=720:1280:(ow-iw)/2:(oh-ih)/2:color=0x101820,setsar=1,fps=30,"
      "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
      "textfile=hook.txt:fontcolor=white:fontsize=38:line_spacing=12:"
      "x=(w-tw)/2:y=155:box=1:boxcolor=0x101820@0.8:boxborderw=18:enable='lt(t,3)',"
      "subtitles=narration.srt:force_style='FontName=DejaVu Sans,FontSize=17,"
      "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=3,Outline=3,"
      "Alignment=2,MarginV=145'")

def make_preview(source,source_seconds,voice,music,srt,hook_lines,work):
    import episode
    duration=episode.ffprobe_duration(voice)+0.6
    gate.require(30<=duration<=45,"Narration does not fit 30-45 seconds")
    (work/"hook.txt").write_text("\n".join(hook_lines),encoding="utf8")
    (work/"narration.srt").write_text(srt,encoding="utf8")
    out=work/"experiment.mp4"
    af=(f"[0:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=1.0,"
        f"apad,atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,asplit=2[vo][sc];"
        f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=-11dB,"
        f"afade=t=in:st=0:d=0.5,afade=t=out:st={duration-.5:.3f}:d=0.5,atrim=0:{duration:.3f},asetpts=PTS-STARTPTS[mus];"
        "[mus][sc]sidechaincompress=threshold=0.08:ratio=4.5:attack=25:release=150:level_sc=1:mix=0.75[duck];"
        "[vo][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
    args=["ffmpeg","-v","error","-y","-i",str(voice),"-stream_loop","-1","-i",str(music),
          "-i",str(source),"-filter_complex",af+";[2:v]"+visual_filter(source_seconds,duration)+"[v]",
          "-map","[v]","-map","[a]","-t",str(duration),"-c:v","libx264","-pix_fmt","yuv420p",
          "-preset","fast","-crf","21","-c:a","aac","-b:a","160k","-movflags","+faststart",str(out)]
    p=subprocess.run(args,cwd=work,capture_output=True,timeout=240)
    gate.require(p.returncode==0,"Experiment render failed")
    episode.assert_mix_contains_voice(out,voice);episode.assert_mix_contains_music(out,voice,music)
    # Verify the opening and result portions actually decode, separate from full decode.
    for t in (.4,2.6,duration*.5,duration-1.1):
        img=ff(["ffmpeg","-v","error","-ss",str(t),"-i",str(out),"-frames:v","1","-f","image2pipe","-vcodec","png","-"])
        gate.require(len(img)>1500,"Missing frame")
    return out

def render(recent,work,today,used_sources=()):
    # No silent music substitution. This mode is activated only after the owner
    # approves using the already-authorized original Rosa catalog track.
    gate.require(os.getenv("ROSA_EXPERIMENT_MUSIC","")==ALLOWED_MUSIC,"Experiment-specific music choice not approved")
    music=MUSIC_ROOT/ALLOWED_MUSIC
    gate.require(music.is_file() and not music.is_symlink(),"Approved repo music missing")
    item=choose(recent,json.loads(CATALOG.read_text(encoding="utf8")),used_sources)
    source,secs=download_verified(item,work)
    import episode, rosa_gemini_lane
    os.environ["ROSA_ALLOW_EDGE_TTS"]="0"
    rosa_gemini_lane.configure_job("short")
    episode.reset_narration_engine()
    with episode.strict_rosa_short_voice():
        voice,srt,duration,timeline=episode.render_script_with_pauses(item["narration"],episode.NARRATOR_VOICE,work,"experiment",pace="shorts")
    episode.assert_narration_audible(voice,label="experiment",min_dur=25)
    out=make_preview(source,secs,voice,music,srt,item["hook_lines"],work)
    desc=(item["description"]+"\n\nBeneran Bisa? | Rekaman demonstrasi: "+item["author"]+
          "\nSumber: "+item["source_url"]+"\nLisensi: "+item["license_url"]+
          "\nSuntingan: "+item["modifications"]+"\nSumber SHA-1: "+item["source_sha1"])
    m={"title":item["title"],"description":desc,"sha256":gate.guard.sha256_file(out),"size":out.stat().st_size,"source_sha1":item["source_sha1"]}
    gate.check_video(out,m)
    return m,out
