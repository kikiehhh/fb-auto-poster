"""Render the Diamond episode with the Loki drama renderer on PYTHONPATH."""

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import drama_keys
import drama_auto_review as review
import drama_rig as rig
import drama_satpam as qa
import drama_v3_tts as speech
import drama_yt as video

ACTORS = {
    'Nicol': ('nicol', 'Algieba', 'Cowok Jakarta umur 30, suara berat agak serak, santai, humor kering.'),
    'Sarah': ('sarah', 'Despina', 'Perempuan Indonesia umur 27, lembut dan tegas, nada hangat.'),
    'Udin': ('udin', 'Alnilam', 'Cowok Indonesia, polos dan antusias. Bicaranya natural, komedi dengan nada serius.'),
    'Pak Burhan': ('burhan', 'Schedar', 'Bapak satpam umur 55, suara berat, ramah dan agak mengantuk.'),
    'Om Dedi': ('dedi', 'Enceladus', 'Om Indonesia umur 40, humoris dan bijak, santai.'),
    'Petugas': ('petugas', 'Charon', 'Petugas loket Indonesia, profesional dan tenang. Dialog sehari-hari.'),
}
CLEARED = ('hair2', 'chubby', 'belly', 'graphic', 'head_wear', 'blush', 'shoe2', 'headset', 'headset_led')
LOOKS = {
    'nicol': dict(name='Nicol', skin=(176,120,82), face='wide', head_wear='shiny', beard=None,
                  stache='thin', rest_mouth='flat', brow_w=1.9, brow_c=(30,24,22), stern=1,
                  top='kaos', graphic='pad', top_c=(30,30,36), top_c2=(70,230,170),
                  sleeve='short', lower='pants', low_c=(56,66,58), shoe=(30,30,34),
                  shoe2=(70,230,170), tattoo=(22,120,136), height=1.03, width=1.15),
    'sarah': dict(name='Sarah', skin=(222,170,128), face='oval', head_wear='hijab', hijab_style='pashmina',
                  hijab=(120,70,160), hijab2=(236,222,246), pin=(250,230,120), top='gamis',
                  top_c=(236,236,240), top_c2=(170,130,200), sleeve='long', lower='dress',
                  low_c=(236,236,240), low_c2=(210,206,222), shoe=(120,80,110), blush=True,
                  height=0.93, width=0.97),
    'burhan': dict(name='Pak Burhan', skin=(182,126,86), hair=(120,118,114), face='wide',
                   head_wear='cap', cap=(30,56,110), top='kemeja', top_c=(120,170,214),
                   top_c2=(90,140,190), badge=(240,202,92), sleeve='short', lower='pants',
                   low_c=(30,50,96), shoe=(24,24,28), stache='thick', belly=True,
                   height=0.98, width=1.12),
    'dedi': dict(name='Om Dedi', skin=(196,140,98), hair=(30,26,24), face='wide',
                 head_wear='bald', beard='goatee', top='kemeja', top_c=(30,150,150),
                 top_c2=(250,210,70), sleeve='short', lower='pants', low_c=(210,200,170),
                 shoe=(80,60,50), glasses=True, glasses_c=(30,30,34), belly=True,
                 height=1.0, width=1.15),
    'petugas': dict(name='Petugas', skin=(176,125,86), head_wear='cap', cap=(58,65,78),
                    top='kemeja', top_c=(171,181,189), top_c2=(105,129,157),
                    lower='pants', low_c=(63,68,80), shoe=(35,37,41)),
}
STAGING = [
    ('ruang_tamu', 'PAGI DI RUMAH NICOL', ('sarah','nicol','udin')),
    ('polres_skck', 'LOKET PELAYANAN SKCK', ('petugas','nicol','udin')),
    ('bengkel_mobil', 'BEBERAPA TAHUN LALU', ('nicol',)),
    ('polres_skck', 'KEMBALI KE LOKET', ('petugas','nicol','udin')),
    ('rental_ps', 'OM DEDI MENYERAHKAN KUNCI', ('dedi','nicol','udin')),
    ('pos_ronda', 'GERBANG KOMPLEK DIAMOND', ('burhan','nicol','udin')),
]


def dialogue(scene):
    for cue in scene['dialogue']:
        actor, voice, style = ACTORS[cue['character']]
        yield cue, actor, voice, style


def restore_audio(manifest, archive):
    if archive is None:
        return
    with zipfile.ZipFile(archive) as sources:
        files = set(sources.namelist())
        for section in manifest['scenes']:
            for cue, actor, _, _ in dialogue(section):
                name = cue.get('archived_file')
                if not name or name not in files:
                    continue
                data = sources.read(name)
                if hashlib.md5(data).hexdigest() != cue['md5']:
                    raise ValueError(f"Checksum failed for {cue['id']}")
                target = speech.line_path(actor, cue['text'])
                if not target.exists():
                    target.write_bytes(data)


def render_plan(manifest, preview):
    scenes = []
    for index, section in enumerate(manifest['scenes']):
        place, title, cast = STAGING[index]
        cues = list(dialogue(section))
        if preview:
            if index != 5:
                continue
            cues = [x for x in cues if x[0]['text'].startswith('Dulu gue nyari ribut.')]
            cast = ('nicol',)
        x_positions = (960,) if len(cast) == 1 else (400, 960, 1510)
        actors = {actor: {'x': x, 'gesture': 'idle'} for actor, x in zip(cast, x_positions)}
        if not preview:
            scenes.append({'kind':'card','bg':place,'text':title,'dur':2.2})
        beats = [('cam','wide'),('wait',0.35 if preview else 1.1)]
        for ordinal, (cue, actor, _, _) in enumerate(cues):
            expr = 'worried' if index in (1, 2) and actor == 'nicol' else 'normal'
            gesture = 'explain' if (ordinal+index)%3==1 else 'idle'
            beats.append(('say', actor, cue['text'],
                          {'cam':('med',actor),'expr':expr,'gesture':gesture}))
            beats.append(('set',actor,{'gesture':'idle'}))
        beats.append(('wait',0.65 if preview else 1.5))
        scenes.append({'bg':place,'actors':actors,'beats':beats})
    if not preview:
        scenes.insert(0, {'kind':'title','bg':'ruang_tamu','dur':3.2})
        scenes.append({'kind':'card','bg':'pos_ronda','dur':4.5,
                       'text':'BERSAMBUNG • PESANAN PERTAMA'})
    return scenes


def verify_visual_review(plan, compiled, output):
    """Review frames from every acted scene before the master can be archived."""
    frames = output.with_name("nd02-visual-review.jpg")
    for index, (scene, timing) in enumerate(zip(plan, compiled["scenes"], strict=True)):
        if scene.get("kind") in ("title", "card"):
            continue
        start, end = timing["t0"], timing["t1"]
        times = review.sample_times(start, end, 6)
        if not review.contact_sheet(output, times, frames):
            raise SystemExit(f"Visual review could not sample Home scene {index + 1}.")
        dialogue_text = "\n".join(
            f"{op[1]}: {op[2]}" for op in scene["beats"] if op[0] == "say"
        )
        brief = (f"Home Komplek Diamond, scene {index + 1}, set {scene['bg']}. "
                 "Check visible character separation, hand placement and continuity. "
                 "Dialogue about off-screen or past events is not an instruction to animate them.\n"
                 f"{dialogue_text}")
        try:
            report = review.review_scene_sheet(frames, brief, f"nd02-{index}", use_cache=False)
        except RuntimeError:
            raise SystemExit(f"Visual review unavailable for Home scene {index + 1}.") from None
        if report.get("ok") is not True or any(
            issue.get("severity") in review.SEVERE for issue in report.get("issues", [])
            if isinstance(issue, dict)
        ):
            raise SystemExit(f"Visual review held Home scene {index + 1}.")


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('manifest', type=Path)
    cli.add_argument('--voice-archive', type=Path)
    cli.add_argument('--audio-dir', type=Path, required=True)
    cli.add_argument('--out', type=Path, required=True)
    cli.add_argument('--preview', action='store_true')
    cli.add_argument('--generate-voices', action='store_true')
    args = cli.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    if manifest.get('episode_id') != 'nd02' or manifest.get('channel') != '@homestorye':
        cli.error('Manifest harus untuk Komplek Diamond Eps. 2 di @homestorye.')
    if len(manifest['scenes']) != len(STAGING):
        cli.error('Jumlah adegan manifest tidak cocok dengan staging.')
    speech.CACHE = args.audio_dir.resolve()
    speech.CACHE.mkdir(parents=True, exist_ok=True)
    restore_audio(manifest, args.voice_archive)

    if args.generate_voices and not args.preview:
        keys = drama_keys.gemini_key_names([], [])
        if not keys:
            print('Gemini belum dikonfigurasi pada runner Home.')
            return 2
        for actor, voice, style in ACTORS.values():
            takes = [(cue['text'], cue.get('direction','Bicara natural.')) for scene in manifest['scenes']
                     for cue, cid, _, _ in dialogue(scene) if cid == actor]
            if len(speech.DEAD_KEYS) >= len(keys):
                break
            speech.gen_lines(actor, voice, style, takes, keyvars=tuple(keys), max_per_req=3)

    for actor, appearance in LOOKS.items():
        base = {key:value for key,value in rig.CAST['udin'].items() if key not in CLEARED}
        rig.CAST[actor] = dict(base, **appearance)
    for _, (actor, voice, _) in ACTORS.items():
        rig.CAST[actor]['voice'] = voice

    plan = render_plan(manifest,args.preview)
    required = {(op[1], op[2]) for scene in plan for op in scene.get('beats',[]) if op[0]=='say'}
    missing = sorted((actor,text) for actor,text in required if not speech.line_path(actor,text).is_file())
    if missing:
        print(f'{len(missing)} dialog belum ada:')
        for actor, text in missing:
            print(f'- {actor}: {text}')
        return 2

    video.VOICE_ENGINE = 'gemini'
    video.CACHE = args.out.resolve().parent / 'nd02-render-cache'
    video._WM = False
    video.FPS = 16 if args.preview else 24
    video.EPMETA.update(series='Komplek Diamond', logo='KOMPLEK DIAMOND', title=manifest['title'],
                         part='EPISODE 2', epid='nd02')
    compiled = video.compile_episode(plan)
    if video.MISSING_LINES:
        sys.exit(f'{len(video.MISSING_LINES)} dialog tidak bisa dimuat')
    issues, stats = qa.check_compiled(compiled,video,fps=8)
    if issues:
        sys.exit('\n'.join(issues))
    print(stats)
    video.render(compiled,args.out.resolve(),workers=6)
    if not args.preview:
        verify_visual_review(plan, compiled, args.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
