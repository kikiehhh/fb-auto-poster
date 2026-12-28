"""Rosa experiment publisher. Prepared, verified media remain in private Drive.

The regular uploader is reused only after live identity, private queue, media QA,
daily cap and durable reservation checks. Never falls back to browser/other channel.
"""
from __future__ import annotations
import argparse, base64, hashlib, json, os, re, subprocess, tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import youtube_upload as yt
import yt_guard as guard

CHANNEL = "UCKw7gffrMga3jMh8Z4GVZvg"
SLOT_FILE = "rosa-experiment-attempt.json"
MANIFEST = "rosa-experiment-ready.json"
MAX_MEDIA = 100 * 1024 * 1024
LICENSES = {"https://creativecommons.org/licenses/by/3.0/",
            "https://creativecommons.org/licenses/by/4.0/",
            "https://creativecommons.org/publicdomain/zero/1.0/",
            "https://creativecommons.org/publicdomain/mark/1.0/"}
QA = {"full_decode","visual_review","actual_result","voice_identity","audio_review",
      "caption_sync","license_verified","approved_music","hook_review"}

class Hold(Exception): pass

def require(ok, reason):
    if not ok: raise Hold(reason)

def get_json(url, token, **params):
    request=Request(url+("?" + urlencode(params) if params else ""),
                    headers={"Authorization":"Bearer "+token},method="GET")
    try:
        with urlopen(request,timeout=45) as r: return json.load(r)
    except HTTPError as e:
        raise Hold(f"Authorized API unavailable (HTTP {e.code})") from None

def youtube_history(token):
    root = "https://www.googleapis.com/youtube/v3/"
    mine = get_json(root+"channels",token,part="id,contentDetails",mine="true")
    rows=mine.get("items",[])
    require(len(rows)==1 and rows[0].get("id")==CHANNEL,"Wrong or ambiguous Rosa channel")
    playlist=rows[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    items=get_json(root+"playlistItems",token,part="snippet",playlistId=playlist,maxResults=50)["items"]
    ids=[x["snippet"]["resourceId"]["videoId"] for x in items]
    if not ids: return []
    return get_json(root+"videos",token,part="snippet,status",id=",".join(ids))["items"]

def is_exp(row):
    sn=row.get("snippet",{})
    return "beneran bisa?" in (sn.get("title","")+" "+sn.get("description","")).casefold()

def published_day(row):
    t=row.get("snippet",{}).get("publishedAt")
    return datetime.fromisoformat(t.replace("Z","+00:00")).astimezone(guard.WITA).date().isoformat() if t else ""

def validate_manifest(m, today):
    require(m.get("series")=="rosa-experiment" and m.get("channel_id")==CHANNEL, "Queue target mismatch")
    require(m.get("ready_day")==today, "No reviewed experiment for today's WITA slot")
    require(re.fullmatch(r"[0-9a-f]{64}",str(m.get("sha256",""))), "Missing media checksum")
    require(isinstance(m.get("size"),int) and 1000<m["size"]<=MAX_MEDIA,"Invalid size")
    require(m.get("voice")=="Charon" and m.get("engine")=="gemini", "Wrong narrator")
    require(all(m.get("qa",{}).get(k) is True for k in QA),"Review evidence incomplete")
    require(isinstance(m.get("file_id"),str) and re.fullmatch(r"[A-Za-z0-9_-]{10,}",m["file_id"]), "Invalid private file ID")
    title=m.get("title",""); desc=m.get("description","")
    require(isinstance(title,str) and 12<=len(title)<=100 and "Beneran Bisa?" in title and "#Shorts" in title,"Invalid title")
    require(isinstance(desc,str) and len(desc)>=120 and "Beneran Bisa?" in desc,"Invalid description")
    require(m.get("license_url") in LICENSES,"Unverified reuse license")
    for k in ("source_url","author","license_url","modifications"):
        require(isinstance(m.get(k),str) and bool(m[k].strip()) and m[k] in desc,"Attribution incomplete")
    require(m["source_url"].startswith("https://"),"Invalid source URL")
    return m

def check_video(video,m):
    require(video.stat().st_size==m["size"],"MP4 size mismatch")
    require(guard.sha256_file(video)==m["sha256"],"MP4 checksum mismatch")
    proc=subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(video)],capture_output=True,text=True,timeout=40)
    require(proc.returncode==0,"ffprobe failed")
    p=json.loads(proc.stdout); streams=p["streams"]
    v=[s for s in streams if s.get("codec_type")=="video"]; a=[s for s in streams if s.get("codec_type")=="audio"]
    require(len(v)==len(a)==1 and v[0]["width"]*16==v[0]["height"]*9,"Not one vertical video and audio")
    require(v[0].get("codec_name")=="h264" and a[0].get("codec_name")=="aac","Unexpected codec")
    require(30<=float(p["format"]["duration"])<=45.5,"Duration outside 30-45 sec")
    dec=subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(video),"-map","0:v:0","-map","0:a:0","-f","null","-"],capture_output=True,timeout=180)
    require(dec.returncode==0,"Full decode failed")

def drive_token():
    creds={k:os.getenv("LOKI_GDRIVE_"+k.upper(),"") for k in ("client_id","client_secret","refresh_token")}
    require(all(creds.values()),"Private Drive queue OAuth not configured; no upload")
    req=Request("https://oauth2.googleapis.com/token",
                data=urlencode({**creds,"grant_type":"refresh_token"}).encode(),
                headers={"Content-Type":"application/x-www-form-urlencoded"},method="POST")
    try:
        with urlopen(req,timeout=45) as r: data=json.load(r)
    except HTTPError:
        raise Hold("Private Drive OAuth refresh failed") from None
    require(bool(data.get("access_token")),"Private Drive access unavailable")
    return data["access_token"]

def private_queue(folder, token, today, work):
    root="https://www.googleapis.com/drive/v3/files"
    require(re.fullmatch(r"[A-Za-z0-9_-]{10,}",folder or ""),"Private queue folder not configured")
    meta=get_json(root+"/"+folder,token,fields="id,mimeType,trashed,shared")
    require(meta.get("mimeType")=="application/vnd.google-apps.folder" and not meta.get("trashed") and meta.get("shared") is False,"Queue must be private")
    items=get_json(root,token,q=f"'{folder}' in parents and name='{MANIFEST}' and trashed=false",
                   fields="files(id,mimeType,shared,size),nextPageToken",pageSize=2)
    found=items.get("files",[])
    require(len(found)==1 and not items.get("nextPageToken") and found[0].get("mimeType")=="application/json" and found[0].get("shared") is False,"No unique private ready manifest")
    require(int(found[0].get("size",0))<=32*1024,"Manifest too large")
    m=validate_manifest(get_json(root+"/"+found[0]["id"],token,alt="media"),today)
    f=get_json(root+"/"+m["file_id"],token,fields="parents,mimeType,trashed,shared,size")
    require(folder in f.get("parents",[]) and f.get("mimeType")=="video/mp4" and f.get("shared") is False and not f.get("trashed") and int(f["size"])==m["size"],"Private queue media mismatch")
    video=work/"experiment.mp4"
    req=Request(root+"/"+m["file_id"]+"?alt=media",headers={"Authorization":"Bearer "+token})
    try:
        with urlopen(req,timeout=120) as r:
            n=0
            with video.open("wb") as w:
                while True:
                    chunk=r.read(1024*1024)
                    if not chunk: break
                    n+=len(chunk); require(n<=m["size"],"Unexpected media size"); w.write(chunk)
    except HTTPError:
        raise Hold("Private queue media unavailable") from None
    check_video(video,m)
    return m,video

def reservation_state():
    st,info=guard._gh("GET",f"contents/{SLOT_FILE}?ref={guard.STATE_BRANCH}")
    if st==404: return None,None
    require(st==200 and bool(info.get("sha")),"Persistent experiment ledger unavailable")
    return json.loads(base64.b64decode(info["content"])),info["sha"]

def save_reservation(value,sha):
    body={"message":"guard: Rosa experiment attempt state",
          "branch":guard.STATE_BRANCH,"content":base64.b64encode(json.dumps(value).encode()).decode()}
    if sha: body["sha"]=sha
    st,_=guard._gh("PUT",f"contents/{SLOT_FILE}",body)
    require(st in (200,201),"Could not persist experiment attempt; no retry or upload")

def reserve(today, checksum, source_sha1=None):
    prev,sha=reservation_state()
    if prev:
        require(prev.get("state")=="verified","Previous upload outcome unresolved; reconcile before retry")
        require(prev.get("day")!=today,"Experiment already attempted today")
        require(prev.get("sha256")!=checksum and checksum not in prev.get("used_hashes",[]),"Experiment content already used")
        require(not source_sha1 or source_sha1 not in prev.get("used_sources",[]),"Experiment source already used")
    used_hashes=list((prev or {}).get("used_hashes",[]))
    used_sources=list((prev or {}).get("used_sources",[]))
    val={"state":"reserved","day":today,"sha256":checksum,"source_sha1":source_sha1,
         "used_hashes":used_hashes,"used_sources":used_sources}
    save_reservation(val,sha)
    reread,newsha=reservation_state()
    require(reread==val and bool(newsha),"Reservation readback failed")
    return val,newsha

def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--publish",action="store_true")
    p.add_argument("--source-mode", choices=("private","direct"),default="private")
    args=p.parse_args(argv)
    today=guard.today_wita()
    with tempfile.TemporaryDirectory(prefix="rosa-experiment-") as tmp:
        creds=yt.load_yt_credentials(Path(__file__).resolve().parent)
        require(bool(creds),"Rosa YouTube OAuth unavailable")
        access,_=yt.refresh_access_token(creds)
        require(bool(access),"Rosa YouTube OAuth refresh failed")
        recent=youtube_history(access)
        require(not any(is_exp(r) and published_day(r)==today for r in recent),"Experiment already exists today")
        prev,_=reservation_state()
        if prev:
            require(prev.get("state")=="verified","Previous upload outcome unresolved")
            require(prev.get("day")!=today,"Experiment already attempted today")
        if args.source_mode=="direct":
            import rosa_experiment_render as renderer
            m,video=renderer.render(recent,Path(tmp),today,used_sources=(prev or {}).get("used_sources",[]))
        else:
            m,video=private_queue(os.getenv("ROSA_EXPERIMENT_FOLDER_ID",""),drive_token(),today,Path(tmp))
        require(not any(is_exp(r) and r.get("snippet",{}).get("title")==m["title"] for r in recent),"Experiment already exists")
        state,sha=guard.load_state()
        require(bool(sha),"Persistent guard state unavailable")
        pre=guard.preflight("rosa","experiment",video,m["title"],m["description"],["Rahasia Dunia","Beneran Bisa","Eksperimen","Shorts"],token=access,seed=m["sha256"],strict=True)
        require(pre.ok,"Content guard held experiment")
        print("Ready: exact private media, attribution, target, live history and QA passed")
        if not args.publish: return 0
        val,rsha=reserve(today,m["sha256"],m.get("source_sha1"))
        result=yt.upload_short(video,m["title"],m["description"],access_token=access,
            guard_kind="experiment",strict_guard=True,tags=["Rahasia Dunia","Beneran Bisa","Eksperimen","Shorts"])
        # Do not retry any ambiguous result. No public claim until live readback.
        require(result.get("ok") and result.get("video_id"),"Upload unverified; reservation remains held")
        vid=result["video_id"]
        pending={**val,"state":"uploaded_pending","video_id":vid}
        save_reservation(pending,rsha)
        observed,rsha=reservation_state()
        require(observed==pending and bool(rsha),"Uploaded ID ledger readback failed")
        check=get_json("https://www.googleapis.com/youtube/v3/videos",access,part="snippet,status",id=vid).get("items",[])
        require(len(check)==1 and check[0]["snippet"].get("channelId")==CHANNEL and check[0]["status"].get("privacyStatus")=="public","Public status unverified; reservation remains held")
        state,sha=guard.load_state()
        require(sha and any(x.get("id")==vid and x.get("kind")=="experiment" for x in state.get("uploads",[])),"Guard record unverified; reservation remains held")
        save_reservation({**val,"state":"verified","video_id":vid,
            "used_hashes":[*val["used_hashes"],m["sha256"]],
            "used_sources":[*val["used_sources"],*([m["source_sha1"]] if m.get("source_sha1") else [])]},rsha)
        print("PUBLIC: https://www.youtube.com/shorts/"+vid)
        return 0

if __name__=="__main__":
    try:
        raise SystemExit(main())
    except Hold as e:
        print("HOLD:",e)
        raise SystemExit(2)
    except Exception as e:
        # Do not print request URL, tokens, private media identifiers, or response.
        print("HOLD: unexpected",type(e).__name__)
        raise SystemExit(2)
