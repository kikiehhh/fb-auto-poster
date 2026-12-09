# BT-62 Prop consistency gate + auto prop library (owner t875u)

ep14 had Bayu saying "Aku ketuk piano hantu" while no piano was in the shot. Since BT-62, any physical object
a character **touches, uses, holds, sits on, carries or points at** must be drawn on screen, next to that
character. Missing objects are generated into a persistent prop library automatically.

## Files
| file | what |
|---|---|
| `drama_props_auto.py` | gate + library + generator + staging + CLI (self-contained; stdlib + Pillow + numpy) |
| `drama_props/recipes.py` | 36 procedural vector recipes in the set style (INK `#261C1E`, set stroke widths, muted palette) |
| `drama_assets/props/<slug>/prop.png` + `meta.json` | the library: transparent PNG + `{name, slug, aliases (id), aliases_en, anchor, height_world, width_world, scale, anchor_px, px_per_world, grip, style_tags, source, qa, created}` |
| `test_drama_props_auto.py` | 11 unit tests (piano repro, set-piano walk, water, hand-held, alias reuse) |

Hooks (small, guarded with try/except so they can never break a render):
* `drama_auto_produce.finish_episode`: `PA.gate_episode()` before the satpam gate -> `<out>_props.json`; unresolved
  objects become `(produser) PROPS ...` HOLD reasons (`cfg.props_gate_mode`: `hold` (default) / `flag`;
  `cfg.props_gate: false` turns it off; `cfg.props_judge` toggles the vision judge). After the render loop
  `PA.staging_problems()` adds staging failures to HOLD. The per-run plan (`_prop_needs`) is removed before the JSON is saved.
* `drama_auto_produce.build_module`: `PA.stage_scene(sc, scn)` per scene.
* `drama_yt.compile_episode / draw_prop_world`: prop `lift` (on a table) and `kind="lib:<slug>"` sprites.
* `drama_rig.draw_character`: actor `prop="lib:<slug>"` is drawn in the hand.
* workflow: `git add ... drama_assets/props` so props generated in Actions persist.

## How it works
1. **Extract** (per scene: `action/card`, captions in `intro/steps/before/after`, every line `text` + `dir`):
   deterministic Indonesian keyword pass (always) + Gemini flash-lite JSON (`gemini-3.1-flash-lite` ->
   `gemini-flash-lite-latest` -> ..., rotating `GEMINI_API_KEY*`, 150 s budget, cached in
   `drama_cache/props/extract`). Relation: `interact` (ketuk/pegang/duduk/buka/bawa/angkat/...), `point`
   (itu/ini/lihat/tunjuk), `mention` (ignored; also negations "nggak ada piano" and mention-only words:
   golok, kulkas, kantong plastik, plat nomor, ...). Phone-screen things, the vlog camera, body parts and
   location architecture are not props.
2. **Resolve** against what the renderer draws: set (`SET_POS` known spans, e.g. gedung_tua piano x 1240-1560,
   else set docstring inventory) -> rig hand props (phone/cup/eslilin/senter/box/cat) -> vehicles (ride /
   cabin sets) -> ambient creatures -> library (alias lookup id+en, `find("kursi kayu jati") == "kursi"`).
3. **Generate** if missing: recipe (exact house style) -> Gemini image (`gemini-2.5-flash-image`,
   `gemini-3.1-flash-image`) -> Pollinations; AI pictures are stylised (border flood-fill bg removal,
   14-colour palette, INK contour). **QA**: deterministic (alpha coverage, semi-alpha halo, INK ratio,
   size) + Gemini vision judge (recognisable, style_match >= 6, clean_cutout >= 6). AI outputs that fail
   are rejected; next generator is tried. Copy to Drive `Prop Library` in a daemon thread (replaces a
   same-name file; needs `LOKI_GDRIVE_CLIENT_ID/SECRET/REFRESH_TOKEN` in the job env; silently skipped
   otherwise, never blocks).
4. **Stage** (build_module): set object too far -> the actor walks to its side (a character standing there
   steps aside, never crossing, never in front of the object); library prop -> placed beside the actor on
   walkable floor (never water, never over another character; tier 2: half behind the actor so he stands at
   its edge); `table` items get an auto table underneath (`lift`); `held` items go into the hand for that
   line. The line's camera becomes `("pt", x, y, z)` framing actor + object.
5. **Verdict**: keyword-confirmed / lexicon `interact` objects that cannot be resolved or staged -> HOLD;
   Gemini-only unknown objects, pointed-at objects, vehicles and creatures -> flags in `<out>_props.json`
   and `producer.json["props"]`.

## CLI (Loki v1 / humans)
```
python drama_props_auto.py make "kursi kayu jati" --style pararel        # reuse or create; prints JSON {ok, slug, path, qa, drive}
python drama_props_auto.py make "vas bunga retak" --english "cracked flower vase" --anchor table --height 120 --ai
python drama_props_auto.py find piano            # alias lookup
python drama_props_auto.py list                  # library
python drama_props_auto.py check drama_auto/episodes/ep14.json [--no-ai] [--no-generate] [--out rep.json]   # gate only, exit 1 = HOLD
python drama_props_auto.py sheet /tmp/props.jpg  # contact sheet
```

## Integration for bayu-projek / nicolas-projek / rahasiadunia
Vendor these paths unchanged (shared code, same as drama_zones / drama_vehicles):
`drama_props_auto.py`, `drama_props/`, `drama_assets/props/`, `test_drama_props_auto.py`, plus the four hook
diffs above (drama_yt.py, drama_rig.py, drama_auto_produce.py, workflow `git add drama_assets/props`).
* One library per repo is fine; to share one library set `DRAMA_PROPS_LIB=/path/to/shared/props` (e.g. a
  checked-out common repo or submodule) - slugs/aliases are global so props never collide.
* Env: `GEMINI_API_KEY*` (already there), optional `LOKI_GDRIVE_*` for the Drive copy,
  optional `DRAMA_PROPS_DRIVE_ROOT` (default review root `1iQsya1gm8SFU2J8XYW7_f-gZVfO1lPkX`), `DRAMA_PROPS_DRIVE=0` to disable.
* rahasiadunia has no character staging: only `make` / the library are useful there.
* New sets: add a known span to `SET_POS[(set, slug)]` when the plate paints an object characters touch
  (otherwise the docstring inventory is used and the object counts as present but un-located).

## Loki v1 (`/props` / "bikin aset") - snippet for the owner of /workspace/myai
```python
# myai: register a command / tool "bikin_aset" (and /props <nama>)
import json, subprocess
def bikin_aset(nama: str, english: str = "", repo_dir: str = "/workspace/fb-auto-poster") -> dict:
    cmd = ["python3", "drama_props_auto.py", "make", nama, "--style", "pararel"]
    if english:
        cmd += ["--english", english]
    r = subprocess.run(cmd, cwd=repo_dir, capture_output=True, text=True, timeout=600)
    out = json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
    # reply: "Aset <slug> siap (sumber: recipe/gemini/pollinations), QA: ..." + send out["path"] as photo;
    # then commit drama_assets/props/<slug> on a branch + PR (never push to drama-yt directly).
    return out
```
`/props` without args -> `python drama_props_auto.py list`; `/props cek ep17` -> `check drama_auto/episodes/ep17.json --no-generate`.

## t876u library (Nicol arcs nc01-07 + RS ep17-21)
Generated: pas_foto, berkas_folder (map SKCK), peta, amplop (arisan), botol_minyak, genangan_oli (oil puddle decal),
rantai_putus, karung_beras, panci, termos_jamu, rempeyek, nasi_uduk, gerobak, cermin, helm_fullface, jaket_ojol,
motor_parkir (= `bebek_biru` vehicle rig, aliases revo/motor nicol), plus piano, kursi, kursi_plastik, meja, ranjang,
ranjang_rs, kursi_roda, tiang_infus, lemari, pintu, lilin, kompor, galon, ember, sapu, tv, kipas, gitar, peti, sofa.
Not covered here (other owners): `nicol_fullface` / ojol jacket **looks** (cast_looks), `motor_pass` / `oil_slip` FX,
switching Nicol's ride from `matic_ojol_polos` to `bebek_biru`.
