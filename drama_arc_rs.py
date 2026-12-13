#!/usr/bin/env python3
# NOTE (t876u, 2026-12-09): this generator is LEGACY for ep17/ep20/ep21. drama_auto/episodes/ep17|20|21.json were hand-patched so Nicol uses a MOTOR
# (ojol motor, max 2 per bike; Joko/Ujang convoy), not the MPV. Do not regenerate those episodes from this file.
"""Hand-written arc 'Uji Nyali Rumah Sakit Harapan Kota' (owner t859u) - crossover Bayu Vlog x Komplek Diamond.

5 episodes, internal ep17..ep21 (public Eps.15..19), starting right after arc_udin (Hantu Gedung Tua, TAMAT ep16).
  * Iqbal (18, gamer anak Blok C Komplek Diamond, rambut Goku, kacamata keren, sneakers) joins Bayu & Udin.
  * Daytime opener at Warkop Mbak Tari (Tari = permanent warung_kopi owner), meet Nicol at the pos before his SKCK
    (same day as Diamond Ep2 'SKCK dan Masa Lalu'); Suzuki overshoots them, reverses, funkot full volume.
  * Night: RS Harapan Kota old wing - suster ngesot + hantu dokter; real cross-set chases (run_continuation).
  * Nicol, holding his new MPV keys, rescues them as a free 'bukan order' ride (wrong-pickup gag, Udin sleeps in the
    back) - consistent with Diamond Ep3 where his FIRST paid order is Udin.
Run once to (re)write drama_auto/episodes/ep17..ep21.json (status 'script') and make this the current arc.
Never overwrites an episode that already has voices (status != 'script') unless --force."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from drama_arc_udin import L, S, SIL, fx, music, react, walk, cap, ZZZ, HUD, MADURA  # noqa: F401

ROOT = Path(__file__).resolve().parent
A = ROOT / "drama_auto"
FIRST = 17
ARC = dict(id="arc_rs", title="Uji Nyali Rumah Sakit Harapan Kota", eps=5,
           logline=("Bayu dan Udin kedatangan anggota tim baru: Iqbal, gamer delapan belas tahun dari Komplek Diamond yang pintar "
                    "berhitung tapi penakut parah. Setelah kenalan dengan Bang Nicol yang mau bikin SKCK, mereka diantar Angkot "
                    "Goyang Mas Suzuki ke gedung lama Rumah Sakit Harapan Kota, lalu dikejar suster ngesot dan hantu dokter jaga. "
                    "Bang Nicol, yang baru pegang kunci mobil, datang menjemput... di titik yang salah."),
           beats=["Siang di Warkop Mbak Tari: kenalan dengan Iqbal; ke pos depan, kenalan dengan Bang Nicol yang mau bikin SKCK; angkot Suzuki kelewatan.",
                  "Angkot mundur; funkot full volume, semua salah dengar; Nicol turun di polres; malam tiba di rumah sakit lama; ada suara seretan di lobi.",
                  "Lorong lantai dua: bekas seretan; suster ngesot muncul; kejar-kejaran pindah ke bangsal; Udin tidur di ranjang pasien; ada yang visite.",
                  "Hantu dokter jaga; kabur, terjepit di lorong; sembunyi di kamar mayat; Udin menelepon Bang Nicol.",
                  "Funkot Mas Suzuki mengusir hantu; kabur ke parkiran - salah titik jemput; Nicol menjemput, bukan order; pagi di warkop. TAMAT."],
           sets=["warung_kopi", "pos_perbatasan", "jalan_angkot", "angkot_dalam", "polres_skck", "jalan", "rumah_sakit",
                 "rs_lobi", "rs_lorong", "rs_bangsal", "rs_kamar_mayat", "rs_parkir", "mobil_depan"], ghost=True,
           new_cast=["iqbal", "tari", "nicol", "suster_ngesot", "hantu_dokter"])

TAGS = ["bayu vlog", "kartun lucu", "animasi indonesia", "komedi indonesia", "udin", "iqbal", "angkot goyang",
        "uji nyali", "rumah sakit", "komplek diamond"]

SHOUT = "BERTERIAK keras karena musik angkot Mas Suzuki full volume"
WH = "berbisik, gemetar"
J = dict(beat="joke")          # explicit funny beat: the only place a smile is allowed in a tense scene


def IN(who, text, emo="worried", **kw):
    """Tekotok-style inner voice (lips closed, '(dalam hati)' subtitle)."""
    return L(who, text, emo, "think_r", "suara hati, pelan dan heboh di dalam kepala", inner=True, **kw)


def run(who, direction, distance=1100, dur=1.6, with_=()):
    return dict(do="run", who=who, direction=direction, distance=distance, dur=dur, **{"with": list(with_)})


def shadow(ghost, x0=1750, x1=250, dur=4.0, sfx="ghost_reveal"):
    return fx("ghost_shadow", dur, ghost=ghost, x0=x0, x1=x1, y=990, sfx=sfx)


FLICK = lambda d=1.6: fx("flicker", d, sfx="hum")  # noqa: E731
HOROR = lambda: music("rs_horor_lorong", gain=0.7)  # noqa: E731
CHASE = lambda: music("chase_ngeri", gain=0.85)  # noqa: E731

# ======================================================================= EP 17
EP17 = dict(
    title="KENALAN DI WARKOP MBAK TARI",
    yt_title="Ketemu Abang Bertato di Pos Satpam, Ternyata Abangnya Udin",
    thumb_text="ABANG UDIN SEREM BANGET!",
    description=("Siang santai di Warkop Mbak Tari berubah rame: Iqbal, gamer rambut Goku dari Blok C, ngitung semuanya pakai persen. "
                 "Di pos depan komplek, Bayu ketemu abang bertato yang lagi ngopi sebelum bikin SKCK... dan Udin malah memeluknya."),
    tags=TAGS + ["warkop", "nicol", "skck"],
    end_question="KAMU PERNAH DILEWATIN ANGKOT PAS UDAH MELAMBAI?",
    recap="BAYU PUNYA SEMBILAN BELAS SUBSCRIBER",
    summary=("Di Warkop Mbak Tari, Bayu dan Udin kenalan dengan Iqbal, gamer 18 tahun dari Blok C Komplek Diamond yang pintar tapi penakut. "
             "Mereka sepakat live uji nyali di gedung lama RS Harapan Kota. Di pos depan, Udin bertemu abangnya dari terminal, Bang Nicol, "
             "yang mau bikin SKCK untuk daftar Gojek mobil; Iqbal menyebut syarat SKCK dan Nicol sadar lupa pas foto. Angkot Suzuki malah kelewatan."),
    cliffhanger="Angkot Goyang Mas Suzuki melesat melewati mereka di depan pos.",
    facts=["Tari sekarang pemilik tetap Warkop Mbak Tari; kucing jahenya bernama Jahe.",
           "Iqbal, 18 tahun, gamer anak Blok C Komplek Diamond: pintar berhitung, ramah, suka hal baru, tapi penakut.",
           "Nicol, abang Udin dari terminal, hari ini bikin SKCK untuk daftar Gojek mobil.",
           "Iqbal memberi nomornya ke Nicol."],
    memory=[dict(who="iqbal", remembers="Ikut tim uji nyali Bayu walau penakut; channel Bayu naik 171 persen."),
            dict(who="nicol", remembers="Kenalan dengan Bayu dan Iqbal di pos; lupa pas foto latar merah untuk SKCK."),
            dict(who="tari", remembers="Bayu menyebut Warkop Mbak Tari tiga kali demi kopi gratis.")],
    relations=[dict(a="bayu", b="iqbal", note="Anggota tim baru; Iqbal suka statistik channel Bayu."),
               dict(a="bayu", b="nicol", note="Baru kenal; Bayu takut tapi pengin bikin konten, Nicol menolak direkam."),
               dict(a="udin", b="nicol", note="Abang-adik dari terminal; Udin langsung memeluknya.")],
    events=["Iqbal bergabung dengan Bayu dan Udin.", "Bayu dan Iqbal kenalan dengan Nicol di pos depan Komplek Diamond."],
    short=dict(scene=2, from_line=0, to_line=6, hook="COWOK RAMBUT GOKU INI NGITUNG SEMUANYA!"),
    subs_after=21, live_viewers=[3],
    scenes=[
        S("warung_kopi", ["bayu", "udin", "tari"], [
            L("bayu", "STOP, Din! Kopinya jangan diminum dulu! Ini konten Ngopi Estetik!", "shock", "both_out",
              "panik heboh menahan tangan Udin, cepat", before=[HUD(3, 19, 6.0)], **J),
            L("udin", "Tapi Bang, kopinya keburu dingin. Udin sudah tiup tiga kali.", "worried", "scratch_r", "polos, lambat"),
            L("tari", "Mas Bayu, kopi itu saya bikin pakai hati. Kalau dingin, hati saya ikut dingin.", "sad", "clasp",
              "lembut, medok Klaten, sedikit merajuk"),
            L("bayu", "Tenang, Mbak Tari. Warkop Mbak masuk YouTube. Penonton saya sembilan belas!", "smug", "akimbo", "pamer", **J),
            L("tari", "Sembilan belas itu... sama kayak jumlah kucing di gang belakang, nggih?", "normal", "think_r", "polos, medok", **J),
            L("udin", "Lebih banyak kucingnya, Bang. Udin hitung dua puluh.", "normal", "point_l", "polos bangga", **J),
            L("bayu", "Jangan dibandingin sama kucing!", "angry", "facepalm_r", "kesal, cepat"),
            L("tari", "Ya sudah, saya bikinin baru. Gratis... asal warkop saya disebut tiga kali.", "happy", "explain", "manis, medok", **J),
            L("bayu", "Warkop Mbak Tari! Warkop Mbak Tari! Warkop Mbak Tari!", "happy", "phone_r", "super cepat seperti iklan radio", **J),
            L("udin", "Bang... Udin ngantuk dengar iklan.", "normal", "idle", "lambat, menguap", after=[ZZZ("udin")], **J),
        ], card="SIANG DI WARKOP MBAK TARI..."),
        SIL("warung_kopi", ["iqbal", "bayu"], [
            walk("iqbal", "center", 1.8, sfx="whoosh"),
            react("bayu", "shock", 1.2, sfx="boing"),
            react("iqbal", "happy", 1.4, gesture="wave_r", sfx="pop"),
        ], pos={"bayu": 1450, "iqbal": 960}, card="PELANGGAN BARU DATANG..."),
        S("warung_kopi", ["iqbal", "bayu", "tari"], [
            L("iqbal", "Permisi! Ini warkop baru, kan? Aku wajib coba. Semua yang baru, pasti aku coba!", "happy", "wave_r",
              "ceria, cepat, antusias, ramah", **J),
            L("bayu", "Eh, kamu anak Blok C, kan? Yang rambutnya kayak Goku!", "shock", "point_r", "kaget senang"),
            L("iqbal", "Betul! Iqbal, delapan belas tahun, gamer. Rank Mythic. Mental... masih Warrior.", "smug", "fist_up",
              "bangga lalu turun malu", **J),
            IN("bayu", "Rambutnya tinggi banget. Kalau naik angkot, pasti nyangkut di atap.", "normal", **J),
            L("iqbal", "Kak Bayu yang live di gedung tua itu, kan? Aku nonton. Sambil tutup mata.", "worried", "clasp",
              "ceria tapi ngaku takut"),
            L("bayu", "Kamu penonton aku? Mbak Tari, catat! Ini penggemar!", "happy", "both_out", "girang", **J),
            L("iqbal", "Bukan penggemar, Kak. Aku suka statistik. Channel Kakak naik dari tujuh ke sembilan belas. Seratus tujuh puluh satu persen!",
              "happy", "explain", "cepat dan lancar seperti analis, pintar", **J),
            L("tari", "Wah, Mas Iqbal pintar. Mau coba menu baru? Kopi jahe kucing.", "happy", "explain", "ramah, medok", **J),
            L("iqbal", "Kopi jahe kucing?! Kucingnya ikut diseduh?!", "shock", "shock", "kaget, suara melonjak", sfx="boing", **J),
            L("tari", "Ndak, Mas! Jahe itu nama kucing saya.", "normal", "point_l", "malu, medok, tertawa kecil", **J),
        ]),
        S("warung_kopi", ["bayu", "iqbal", "udin"], [
            L("bayu", "Bal, malam ini aku live uji nyali di gedung lama Rumah Sakit Harapan Kota. Ikut?", "smug", "akimbo", "sok berani"),
            L("iqbal", "Rumah sakit? Malam? Peluang ketemu sesuatu... delapan puluh tujuh persen.", "worried", "scratch_r",
              "suara turun, takut"),
            L("udin", "Udin nggak ikut. Bapak bilang jangan ke rumah sakit kalau nggak sakit.", "worried", "clasp",
              "baru bangun, lambat, takut"),
            L("bayu", "Din... ada tiga Chocolatos.", "smug", "point_r", "merayu pelan"),
            L("udin", "Udin... tiba-tiba sakit perut, Bang. Jadi boleh ke rumah sakit.", "normal", "fist_up", "polos, cepat setuju", **J),
            L("iqbal", "Aku penakut parah. Tapi penasaran juga parah. Ini namanya dilema gamer.", "worried", "both_out", "bingung lucu", **J),
            L("iqbal", "Oke, ikut! Tapi aku jalan di tengah. Paling tengah.", "scared", "clasp", "cepat, gugup"),
            L("bayu", "Sip! Tim baru: Bayu, Udin, Iqbal. Kita tunggu angkot di pos depan.", "happy", "fist_up", "semangat", **J),
        ]),
        S("pos_perbatasan", ["nicol", "burhan"], [
            L("burhan", "Nic, kopinya diminum. Mukamu tegang kayak mau sidang.", "normal", "explain", "berat, ngantuk, ramah"),
            L("nicol", "Bukan sidang, Pak. SKCK. Hari ini gue bikin SKCK, buat daftar Gojek mobil.", "worried", "scratch_r",
              "berat, gugup tapi ditahan"),
            IN("nicol", "Tenang, Nicol. Dulu lo preman. Masa takut sama loket.", "worried"),
            L("burhan", "Kopi Warkop Mbak Tari itu manjur. Bikin berani. Bikin melek juga.", "happy", "explain", "santai, sok bijak", **J),
        ], card="POS DEPAN KOMPLEK DIAMOND..."),
        S("pos_perbatasan", ["udin", "nicol", "bayu"], [
            L("udin", "Bang Nicol!", "happy", "both_out", "girang, lambat", enter=True, **J),
            L("nicol", "Udin? Adik gue dari terminal!", "happy", "wave_r", "sangar tapi senang", **J),
            L("bayu", "Din... kamu kenal abang yang tatonya banyak ini?", "scared", "clasp", WH, enter=True),
            L("udin", "Ini Bang Nicol. Dulu yang jagain Udin waktu nyasar di terminal.", "normal", "explain", "polos, bangga"),
            L("nicol", "Nicol. Mantan... ya, mantan aja.", "normal", "idle", "berat, singkat, humor kering", **J),
            L("bayu", "Bayu, Bang. Bayu Vlog. Boleh direkam?", "worried", "phone_r", "sopan tapi gemetar"),
            L("nicol", "Jangan. Muka gue lagi gugup. Nanti jadi thumbnail.", "angry", "cross", "tegas, pendek", **J),
        ], pos={"bayu": 380, "udin": 900, "nicol": 1460}),
        S("pos_perbatasan", ["iqbal", "nicol", "bayu"], [
            L("iqbal", "Bang... eh, Om... eh, Abang mau bikin SKCK? Aku hafal syaratnya!", "worried", "scratch_r",
              "takut tapi ramah, cepat", enter=True),
            L("iqbal", "KTP, KK, akta lahir, pas foto empat kali enam, latar merah, enam lembar!", "happy", "explain",
              "lancar sekali, bangga", **J),
            L("nicol", "...Pas foto?", "shock", "shock", "pelan, syok", sfx="sting"),
            IN("nicol", "Mampus. Foto gue cuma satu. Itu pun foto KTP tahun dua ribu lima belas.", "shock", **J),
            L("bayu", "Bang, di dekat polres ada tukang foto kilat. Searah sama angkot kita!", "happy", "point_r", "membantu", **J),
            L("nicol", "Ya udah. Gue ikut angkot kalian.", "normal", "akimbo", "berat, pasrah"),
            L("iqbal", "Asyik! Abang naik angkot ini pertama kali? Aku suka semua yang pertama!", "happy", "fist_up", "girang", **J),
        ]),
        SIL("pos_perbatasan", ["bayu", "iqbal", "nicol"], [
            cap("ITU DIA... ANGKOT GOYANG!", sfx="whoosh"),
            music("dj_funkot_jedag", "", 1.0, "pass", 1.6),
            fx("angkot_pass", 1.5, x0=-900, x1=2900, y=1040, sfx="horn"),
            react("bayu", "happy", 1.2, gesture="wave_r", sfx="skid"),
            react("iqbal", "shock", 1.2, gesture="shock", sfx="boing"),
            cap("...KELEWATAN?!", 2.2, sfx="sad_trombone"),
            react("nicol", "shock", 1.4, gesture="cross"),
        ], card="TIBA-TIBA...", pos={"bayu": 520, "iqbal": 960, "nicol": 1400}),
    ])

# ======================================================================= EP 18
EP18 = dict(
    title="ANGKOT MUNDUR, MUSIK MENTOK",
    yt_title="Angkotnya Kelewatan Terus Mundur, Musiknya Bikin Budek",
    thumb_text="KECILIN, MAS! BUKAN GEDEIN!",
    description=("Angkot Goyang kelewatan, lalu mundur lebih cepat dari majunya. Mas Suzuki punya lagu funkot baru, volumenya mentok, "
                 "dan semua penumpang salah dengar. Bang Nicol turun di polres... lalu malam tiba di gedung lama Rumah Sakit Harapan Kota."),
    tags=TAGS + ["funkot", "angkot", "salah dengar"],
    end_question="KAMU BERANI MASUK RUMAH SAKIT LAMA MALAM-MALAM?",
    recap="KENALAN SAMA BANG NICOL",
    summary=("Angkot Suzuki mundur menjemput Bayu, Udin, Iqbal dan Nicol. Di dalam, Suzuki memutar funkot baru full volume sehingga semua "
             "salah dengar; Nicol turun di polres untuk SKCK dan berpesan agar mereka hati-hati. Malam hari mereka tiba di gedung lama "
             "RS Harapan Kota, Suzuki langsung kabur, dan di lobi terdengar suara seretan."),
    cliffhanger="Bayangan yang lewat sambil duduk menyeret badan di lobi rumah sakit.",
    facts=["Suzuki selalu memutar lagu acak full volume di angkot; kali ini Funkot Kentongan Ronda.",
           "Nicol turun di polres untuk bikin SKCK.", "Suzuki meninggalkan mereka di rumah sakit karena 'ada setoran'."],
    memory=[dict(who="nicol", remembers="Berpesan pada Bayu, Udin dan Iqbal untuk hati-hati di rumah sakit."),
            dict(who="iqbal", remembers="Merekam lagu funkot Mas Suzuki di HP."),
            dict(who="suzuki", remembers="Kelewatan menjemput lalu mundur; menurunkan Nicol di polres.")],
    relations=[dict(a="nicol", b="suzuki", note="Nicol menahan sabar di angkot yang musiknya mentok."),
               dict(a="iqbal", b="suzuki", note="Iqbal suka lagu baru Suzuki dan merekamnya.")],
    events=["Angkot Suzuki mundur menjemput.", "Nicol turun di polres untuk SKCK.", "Tim tiba di gedung lama RS Harapan Kota."],
    short=dict(scene=3, from_line=1, to_line=7, hook="SALAH DENGAR GARA-GARA FUNKOT!"),
    subs_after=22, live_viewers=[5],
    scenes=[
        S("pos_perbatasan", ["bayu", "nicol", "iqbal"], [
            L("bayu", "MUNDUR, MAS! MUNDUR! Kami di sini!", "shock", "both_out", "berteriak sambil melambai heboh",
              before=[fx("angkot_pass", 2.4, x0=2900, x1=1250, y=1040, ease="out", sfx="brake")], **J),
            L("iqbal", "Angkotnya mundur lebih cepat dari majunya!", "shock", "point_r", "takjub", **J),
            L("nicol", "Gue pernah ditilang polisi. Nggak sengebut ini.", "shock", "cross", "datar, kering", **J),
        ], card="SEDETIK KEMUDIAN..."),
        S("jalan_angkot", ["suzuki", "bayu", "nicol"], [
            L("suzuki", "Maaaaf, Cong! Remnya kalah sama bass! Naik, naik!", "happy", "wave_r", "energik, keras", enter=True, **J),
            L("bayu", "Mas, ke Rumah Sakit Harapan Kota. Lewat polres dulu.", "normal", "explain", "santai"),
            L("suzuki", "Polres? Engkok ta' salah apa-apa, Cong! SIM engkok lengkap... kayaknya.", "scared", "shock", "panik", **J),
            L("nicol", "Gue yang ke polres. Bikin SKCK.", "normal", "idle", "berat, pendek"),
            L("suzuki", "Bâ'na mukanya kayak yang mau ditangkep, Cong, bukan yang mau bikin surat!", "happy", "point_r", "polos ngakak", **J),
            IN("nicol", "Sabar. Calon driver harus sabar. Bintang lima, Nicol. Bintang lima.", "angry", **J),
        ], card="DI JALAN DEPAN KOMPLEK..."),
        SIL("jalan_angkot", ["bayu", "nicol", "iqbal"], [
            dict(do="board", who="nicol", to="pintu_geser", dur=2.0),
            dict(do="board", who="iqbal", to="pintu_geser", dur=2.0),
            dict(do="board", who="bayu", to="pintu_geser", dur=2.0),
        ], card="SEMUA NAIK... UDIN SUDAH DULUAN DI POJOK"),
        S("angkot_dalam", ["suzuki", "bayu", "iqbal"], [
            L("suzuki", "Hari ini lagu baru, Cong! Funkot Kentongan, seratus tujuh puluh delapan BPM!", "happy", "fist_up", "heboh",
              before=[fx("angkot_ride", 100.0, wait=False)],
              after=[music("dj_funkot_kentongan", "FUNKOT KENTONGAN RONDA (Full Bass Mentok)", 1.15)], **J),
            L("iqbal", "MAS! INI LAGUNYA BARU? AKU SUKA YANG BARU!", "happy", "both_out", SHOUT, **J),
            L("suzuki", "HAH? BÂ'NA MAU TURUN?", "shock", "scratch_r", SHOUT, **J),
            L("iqbal", "BUKAN TURUN! BARU! B, A, R, U!", "angry", "fist_up", SHOUT, **J),
            L("suzuki", "OH, BAYAR DULU? DUA PULUH RIBU, CONG!", "happy", "akimbo", SHOUT, **J),
            L("bayu", "MAS! KECILIN DIKIT VOLUMENYA!", "worried", "both_out", SHOUT),
            L("suzuki", "SIAP, CONG! ENGKOK GEDEIN!", "happy", "fist_up", SHOUT, after=[fx("shake", 1.0, sfx="thump")], **J),
            L("bayu", "KECILIN, MAS! BUKAN GEDEIN!", "angry", "facepalm_r", SHOUT, **J),
            IN("iqbal", "Kalau telingaku rusak, statistik pendengaranku turun empat puluh persen.", "worried", **J),
            L("iqbal", "Tapi lagunya enak. Aku rekam, ah.", "happy", "phone_r", "berbisik ke HP, girang", **J),
        ], sit=["bayu", "iqbal"], drive=["suzuki"], pos={"bayu": 380, "iqbal": 960, "suzuki": 1600}, music="",
            card="DI DALAM ANGKOT GOYANG..."),
        S("angkot_dalam", ["suzuki", "nicol", "udin"], [
            L("nicol", "MAS! POLRES DI DEPAN! KIRI!", "angry", "point_l", SHOUT,
              before=[fx("angkot_ride", 100.0, wait=False), music("dj_funkot_kentongan", "FUNKOT KENTONGAN RONDA (Full Bass Mentok)", 1.15)]),
            L("suzuki", "HAH? KIRI-KIRI-KIRI? LAGU APA ITU, CONG?", "happy", "scratch_r", SHOUT, **J),
            L("nicol", "KIRI! BERHENTI! STOP!", "angry", "both_out", SHOUT),
            L("udin", "BANG NICOL, UDIN BISA TIDUR DI SINI. ENAK, GOYANG-GOYANG.", "happy", "clasp", SHOUT,
              after=[ZZZ("udin")], **J),
            IN("nicol", "Anak ini bisa tidur di tengah konser. Gue iri.", "normal", **J),
            L("suzuki", "OH, KIRI! BILANG DARI TADI, CONG!", "shock", "shock", SHOUT,
              after=[fx("shake", 1.4, sfx="brake"), music(None, gain=0.0)], **J),
        ], sit=["nicol", "udin"], drive=["suzuki"], pos={"nicol": 380, "udin": 960, "suzuki": 1600}, music=""),
        S("polres_skck", ["nicol", "bayu", "iqbal"], [
            L("nicol", "Makasih. Kuping gue masih dangdutan.", "normal", "scratch_r", "berat, pusing", **J),
            L("bayu", "Semangat, Bang! Kalau SKCK-nya jadi, kabarin kami!", "happy", "fist_up", "tulus", **J),
            L("iqbal", "Bang, nomorku sudah aku kasih. Butuh edit pas foto latar merah, aku bisa!", "happy", "phone_r", "ramah, cepat", **J),
            L("nicol", "Kalian... hati-hati di rumah sakit. Jangan aneh-aneh.", "worried", "point_r", "berat, serius, khawatir"),
            IN("nicol", "Kenapa gue jadi khawatir sama bocah-bocah ini?", "worried"),
        ], card="DEPAN POLRES KOTA..."),
        SIL("jalan", [], [
            cap("ANGKOT GOYANG SEMPAT NYASAR TIGA KALI...", sfx="whoosh"),
            fx("angkot_pass", 2.6, x0=-800, x1=2800, y=1040, sfx="horn"),
            cap("...SAMPAI MALAM TIBA", sfx="crickets"),
        ], time="night", card="PERJALANAN KE RUMAH SAKIT..."),
        S("rumah_sakit", ["bayu", "iqbal", "udin"], [
            L("udin", "Bang... lampunya tinggal satu. Rumah sakitnya juga ngantuk.", "worried", "scratch_r", "pelan, takut", **J),
            L("bayu", "Guys, kita live. Rumah Sakit Harapan Kota. Gedung lamanya sudah lima tahun ditutup.", "worried", "phone_r",
              "berbisik tegang", before=[HUD(5, 21, 6.0)]),
            L("iqbal", "Kak, Mas Suzuki mana?", "shock", "shock", "panik",
              before=[fx("angkot_pass", 2.0, x0=1000, x1=-900, y=1040, sfx="horn")]),
            L("udin", "Mas Suzuki kabur, Bang. Katanya ada setoran.", "worried", "point_l", "polos, takut"),
            L("iqbal", "Peluang kita pulang tanpa angkot... nol persen.", "scared", "clasp", "suara bergetar"),
            L("bayu", "Tenang. Masuk lobi, live sepuluh menit, terus pulang.", "worried", "explain", "sok tenang, suara goyah"),
        ], time="night", mood="spooky", card="MALAMNYA..."),
        SIL("rs_lobi", ["bayu", "iqbal", "udin"], [
            HOROR(),
            FLICK(),
            shadow("suster_ngesot", 1750, 300, 4.2, sfx="creak"),
            react("iqbal", "scared", 1.4, gesture="clasp", sfx="heartbeat"),
            cap("SRET... SRET...", 2.4, sfx="creak"),
            react("udin", "scared", 1.4, gesture="shock", sfx="gulp"),
        ], time="night", mood="spooky", card="LOBI GEDUNG LAMA...", pos={"bayu": 600, "iqbal": 960, "udin": 1320}),
    ])

# ======================================================================= EP 19
EP19 = dict(
    title="SUARA SERETAN DI LORONG",
    yt_title="Ada Suara Seretan di Lorong Rumah Sakit Lama...",
    thumb_text="SRET... SRET... SIAPA ITU??",
    description=("Live dari gedung lama Rumah Sakit Harapan Kota. Aplikasi baru Iqbal bunyi makin cepat, lantai lorong penuh bekas seretan, "
                 "dan Udin malah pamit ke toilet. Lalu ada yang memanggil dari ujung lorong..."),
    tags=TAGS + ["lorong rumah sakit", "horor komedi"],
    end_question="KAMU BERANI LEWAT LORONG RUMAH SAKIT MALAM-MALAM?",
    recap="MASUK GEDUNG LAMA RUMAH SAKIT",
    summary=("Di lobi, aplikasi pendeteksi baru Iqbal berbunyi makin cepat. Di lorong lantai dua ada bekas seretan merah; Udin pamit ke toilet, "
             "lalu suster ngesot muncul dan mengejar Bayu dan Iqbal sampai ke bangsal. Udin datang dengan polos, lalu tertidur di ranjang pasien, "
             "dan terdengar ketukan visite tengah malam."),
    cliffhanger="Bayangan berjas putih berjalan masuk bangsal: visite tengah malam.",
    facts=["Suster ngesot menghuni lorong lantai dua RS Harapan Kota dan menyeret badan sangat cepat.",
           "Iqbal punya aplikasi pendeteksi hantu baru.", "Udin tertidur di ranjang pasien bangsal."],
    memory=[dict(who="iqbal", remembers="Dikejar suster ngesot; aplikasinya bunyi makin cepat."),
            dict(who="udin", remembers="Ke toilet, lalu ketiduran di ranjang bangsal."),
            dict(who="bayu", remembers="Pura-pura berani demi penonton, lalu kabur paling depan.")],
    relations=[dict(a="bayu", b="suster_ngesot", note="Dikejar suster ngesot di lorong lantai dua.")],
    events=["Suster ngesot muncul dan mengejar Bayu dan Iqbal.", "Udin tertidur di ranjang pasien."],
    short=dict(scene=6, from_line=0, to_line=6, hook="TIDUR DI TEMPAT PALING SALAH!"),
    subs_after=24, live_viewers=[7, 11],
    scenes=[
        S("rs_lobi", ["bayu", "iqbal", "udin"], [
            L("bayu", "Psst... guys, aku bisik-bisik ya. Barusan ada bayangan lewat... sambil duduk.", "scared", "phone_r", WH,
              before=[HOROR(), HUD(7, 22, 5.0)]),
            L("iqbal", "Duduk tapi lewat? Itu nggak masuk akal. Kecuali... dia ngesot.", "scared", "explain", "berbisik cepat"),
            L("udin", "Bang, Udin mau pipis. Tapi toiletnya di lorong.", "scared", "clasp", "lambat, menahan"),
            L("iqbal", "Tunggu! Aku baru download aplikasi pendeteksi hantu. Bintang lima!", "worried", "phone_r",
              "berbisik antusias, suka hal baru", sfx="token_beep"),
            L("bayu", "Bal... bunyinya kenapa makin cepat?", "scared", "shock", WH, sfx="heartbeat"),
            L("iqbal", "Artinya dia makin dekat. Atau... baterai HP-ku mau habis.", "scared", "shrug", "bingung, takut", **J),
        ], time="night", mood="spooky", card="LANJUTAN LIVE..."),
        SIL("rs_lorong", ["bayu", "iqbal", "udin"], [
            FLICK(1.2),
            react("bayu", "worried", 1.4, gesture="clasp", sfx="creak"),
            react("udin", "scared", 1.2, gesture="clasp", sfx="gulp"),
        ], time="night", mood="spooky", card="LORONG LANTAI DUA...", pos={"udin": 260, "iqbal": 520, "bayu": 780}),
        S("rs_lorong", ["bayu", "iqbal", "udin"], [
            L("iqbal", "Kak, lihat lantainya. Bekas seretan. Panjang banget.", "scared", "point_r", WH),
            L("bayu", "Paling bekas pel. Petugas kebersihan yang... malas angkat pel.", "worried", "shrug", "sok logis, suara goyah", **J),
            L("udin", "Bang, kalau bekas pel, kenapa warnanya merah?", "scared", "point_l", "polos, pelan"),
            IN("bayu", "Jangan panik, Bayu. Penonton lagi naik. Kalau kabur sekarang, citra pemberani hancur.", "scared"),
            L("udin", "Udin pipis dulu ya, Bang. Sebentar.", "worried", "clasp", "lambat, menahan", exit=True),
            L("bayu", "Din! Jangan pisah! Itu aturan nomor satu film horor!", "scared", "both_out", "berbisik keras"),
        ], time="night", mood="spooky"),
        S("rs_lorong", ["suster_ngesot", "bayu", "iqbal"], [
            L("suster_ngesot", "Pasien... baru...?", "normal", "idle", "serak, pelan, menggema dari jauh", enter=True, sfx="ghost_reveal"),
            L("iqbal", "Kak... itu suster. Tapi kenapa... ngesot?!", "scared", "shock", WH),
            L("suster_ngesot", "Kaki suster... sakit. Kaki kalian... sehat...?", "angry", "point_l", "serak, menyeret tiap kata, makin dekat",
              after=[walk("suster_ngesot", "center", 2.4, sfx="creak")]),
            L("bayu", "Sehat, Sus! Sehat semua! Kami pamit!", "scared", "both_out", "panik, napas tersengal"),
            L("suster_ngesot", "Sini... suster... PERIKSA!", "angry", "both_out", "berbisik serak lalu membentak tiba-tiba", sfx="scream_f"),
            L("iqbal", "LARIII!", "scared", "shock", "berteriak ketakutan",
              after=[CHASE(), run("iqbal", "left", 1100, 1.6, ["bayu", "suster_ngesot"])]),
        ], time="night", mood="spooky", pos={"iqbal": 420, "bayu": 760}),
        SIL("rs_lobi", ["bayu", "iqbal", "suster_ngesot"], [
            run("bayu", "left", 1150, 1.5, ["iqbal", "suster_ngesot"]),
            react("iqbal", "scared", 1.0, gesture="shock", sfx="scream_f"),
        ], time="night", mood="spooky", run_continuation=True, card="KABUR LEWAT LOBI...",
            pos={"bayu": 1350, "iqbal": 1650, "suster_ngesot": 2050}),
        SIL("rs_bangsal", ["bayu", "iqbal"], [
            run("bayu", "left", 1000, 1.4, ["iqbal"]),
            cap("NGUMPET DI BALIK TIRAI...", 2.0, sfx="heartbeat"),
            shadow("suster_ngesot", 2000, 300, 4.0, sfx="creak"),
            react("iqbal", "scared", 1.6, gesture="clasp", sfx="gulp"),
            react("bayu", "worried", 1.2, gesture="clasp"),
        ], time="night", mood="spooky", run_continuation=True, card="BANGSAL...",
            pos={"bayu": 1500, "iqbal": 1800}),
        S("rs_bangsal", ["udin", "bayu", "iqbal"], [
            L("udin", "Bang? Kok ngumpet? Main petak umpet, ya?", "normal", "scratch_r", "polos, keras, tidak sadar bahaya",
              enter=True, **J),
            L("bayu", "Din! Jangan keras-keras! Ada suster... ngesot!", "scared", "both_out", "berbisik keras, panik"),
            L("udin", "Suster? Udin mau minta obat ngantuk.", "normal", "explain", "polos", **J),
            L("iqbal", "Kamu sudah ngantuk terus, Din! Jangan ditambah!", "worried", "facepalm_r", "berbisik kesal", **J),
            L("udin", "Udin capek, Bang. Rebahan sebentar, ya.", "normal", "idle", "lambat, menguap", after=[ZZZ("udin", 2.6)], **J),
            L("iqbal", "Dia tidur. Di rumah sakit angker. Di ranjang pasien.", "shock", "shock", "berbisik tidak percaya", **J),
        ], time="night", mood="spooky"),
        SIL("rs_bangsal", ["bayu", "iqbal", "udin"], [
            shadow("hantu_dokter", 1800, 700, 4.4),
            cap("TOK... TOK... VISITE TENGAH MALAM...", 2.6, sfx="thump"),
            react("bayu", "scared", 1.4, gesture="shock", sfx="heartbeat"),
            react("iqbal", "scared", 1.4, gesture="clasp", sfx="gulp"),
            ZZZ("udin", 2.0),
        ], time="night", mood="spooky"),
    ])

# ======================================================================= EP 20
EP20 = dict(
    title="VISITE TENGAH MALAM",
    yt_title="Jam Besuk Sudah Habis... Tiga Puluh Tahun yang Lalu",
    thumb_text="DOKTER JAGA SIAPA INI??",
    description=("Udin ngorok di ranjang pasien tepat saat jam visite. Dokter jaga yang tidak pernah pulang datang memeriksa, "
                 "di lorong ada yang menyeret badan, dan satu-satunya pintu terbuka bertuliskan KAMAR MAYAT. Udin menelepon seseorang..."),
    tags=TAGS + ["kamar mayat", "horor komedi"],
    end_question="KALAU TERJEBAK DI KAMAR MAYAT, KAMU TELEPON SIAPA?",
    recap="UDIN TIDUR DI RANJANG PASIEN",
    summary=("Hantu dokter jaga yang sudah tiga puluh tahun tidak pulang memergoki Udin ngorok saat visite dan mau 'mengoperasi' semua orang. "
             "Mereka kabur, terjepit antara suster ngesot dan hantu dokter di lorong, lalu sembunyi di kamar mayat. Udin menelepon Bang Nicol, "
             "yang baru selesai SKCK dan baru pegang kunci mobil."),
    cliffhanger="Pintu kamar mayat terbuka sendiri: tidak ada pasien yang pulang sebelum sembuh.",
    facts=["Hantu dokter jaga RS Harapan Kota: jas putih, masker berdarah, tiga puluh tahun tidak pulang; benci pasien berisik.",
           "Nicol sudah selesai SKCK dan pegang kunci MPV putih dari Om Dedi.", "Udin menelepon Nicol dari kamar mayat."],
    memory=[dict(who="nicol", remembers="Hari pertama pegang kunci mobil langsung ditelepon Udin dari kamar mayat."),
            dict(who="iqbal", remembers="Terjepit dua hantu di lorong: 'level boss dobel'."),
            dict(who="udin", remembers="Bangun di sebelah hantu dokter.")],
    relations=[dict(a="udin", b="nicol", note="Udin minta tolong Nicol; Nicol langsung berangkat menjemput."),
               dict(a="bayu", b="hantu_dokter", note="Dikejar hantu dokter jaga.")],
    events=["Hantu dokter muncul saat visite tengah malam.", "Tim bersembunyi di kamar mayat.", "Udin menelepon Nicol."],
    short=dict(scene=7, from_line=0, to_line=3, hook="TELEPON DARI KAMAR MAYAT??"),
    subs_after=26, live_viewers=[9, 13],
    scenes=[
        S("rs_bangsal", ["bayu", "iqbal", "udin"], [
            L("bayu", "Kalian pernah ngumpet di balik tirai sambil nahan napas? Aku lagi... sekarang.", "scared", "phone_r", WH,
              before=[HOROR(), ZZZ("udin", 1.6), shadow("hantu_dokter", 1850, 900, 3.6)]),
            L("iqbal", "Kak, Udin ngorok. Ngoroknya kayak sirene ambulans.", "scared", "point_l", WH, before=[ZZZ("udin", 1.8)], **J),
            L("bayu", "Tutup mulutnya! Pakai apa saja!", "scared", "both_out", "berbisik keras"),
            L("iqbal", "Aku cuma punya keripik. Keripik pedas level lima.", "worried", "shrug", "berbisik bingung", **J),
        ], time="night", mood="spooky", card="BANGSAL, TENGAH MALAM..."),
        S("rs_bangsal", ["hantu_dokter", "bayu", "iqbal"], [
            L("hantu_dokter", "Pasien ranjang tiga... kenapa... berisik... saat... visite?", "angry", "point_r",
              "berat, dingin, pelan, menggema", enter=True, sfx="ghost_reveal"),
            L("iqbal", "Dokter... yang maskernya... berdarah.", "scared", "clasp", WH),
            L("hantu_dokter", "Saya dokter jaga. Tiga puluh tahun. Tidak pernah... pulang.", "angry", "explain", "dingin, datar, menyeramkan"),
            L("bayu", "Dok, kami cuma pengunjung! Jam besuk!", "scared", "both_out", "panik, cepat"),
            L("hantu_dokter", "Jam besuk... sudah habis. Tiga puluh tahun... yang lalu.", "angry", "point_r", "pelan, menekan"),
            L("hantu_dokter", "Semua yang di sini... pasien. Semua... perlu... OPERASI!", "angry", "both_out",
              "pelan lalu membentak menggema", sfx="sting", after=[walk("hantu_dokter", "center", 1.8)]),
            L("iqbal", "Peluang selamat kalau dioperasi hantu... nol koma nol satu persen!", "scared", "shock", "panik cepat"),
            L("bayu", "UDIN, BANGUN! LARIII!", "scared", "shock", "berteriak ketakutan",
              after=[CHASE(), run("bayu", "left", 1100, 1.5, ["iqbal"])]),
        ], time="night", mood="spooky", pos={"hantu_dokter": 1700, "iqbal": 900, "bayu": 600}),
        SIL("rs_bangsal", ["udin", "hantu_dokter"], [
            react("udin", "shock", 1.2, gesture="shock", sfx="boing"),
            cap("UDIN BANGUN... DI SEBELAH PAK DOKTER", 2.2, sfx="sting"),
            react("hantu_dokter", "angry", 1.2, gesture="point_r"),
            run("udin", "left", 1200, 1.6, ["hantu_dokter"]),
        ], time="night", mood="spooky", pos={"udin": 1300, "hantu_dokter": 1700}),
        SIL("rs_lorong", ["bayu", "iqbal", "udin"], [
            run("bayu", "left", 1100, 1.5, ["iqbal", "udin"]),
            react("udin", "strain", 1.0, gesture="shock", sfx="gulp"),
        ], time="night", mood="spooky", run_continuation=True, card="LORONG LANTAI DUA LAGI...",
            pos={"bayu": 1400, "iqbal": 1700, "udin": 2000}),
        S("rs_lorong", ["suster_ngesot", "bayu", "iqbal"], [
            L("suster_ngesot", "Mau... ke mana...? Kakinya... belum... diperiksa...", "angry", "point_r", "serak, menyeret kata",
              sfx="creak"),
            L("iqbal", "Depan suster, belakang dokter! Ini level boss dobel!", "scared", "both_out", "panik, napas tersengal"),
            L("bayu", "Pintu itu! Tulisannya... kamar mayat!", "scared", "point_r", "panik"),
            L("iqbal", "Kabur dari hantu ke kamar mayat? Itu strategi paling buruk sedunia!", "scared", "facepalm_r", "panik, cepat"),
            L("bayu", "Ada strategi lain?!", "scared", "shock", "berteriak",
              after=[run("bayu", "right", 1100, 1.5, ["iqbal"])]),
        ], time="night", mood="spooky", pos={"suster_ngesot": 260, "iqbal": 820, "bayu": 1100}),
        SIL("rs_kamar_mayat", ["bayu", "iqbal", "udin"], [
            run("bayu", "right", 1000, 1.4, ["iqbal", "udin"]),
            dict(do="fx", kind="shake", dur=0.8, sfx="thump"),
            FLICK(1.4),
            react("iqbal", "scared", 1.2, gesture="clasp", sfx="creak"),
        ], time="night", mood="spooky", run_continuation=True, card="KAMAR MAYAT...", pos={"bayu": 400, "iqbal": 160, "udin": -100}),
        S("rs_kamar_mayat", ["bayu", "iqbal", "udin"], [
            L("udin", "Bang, di sini dingin. Udin suka dingin. Tapi Udin nggak suka... yang tidur di laci.", "scared", "clasp",
              "pelan, gemetar"),
            L("iqbal", "Kak, live-nya! Penonton tiga belas!", "shock", "phone_r", "berbisik kaget", before=[HUD(13, 24, 5.0)]),
            L("bayu", "Tiga belas?! Rekor... ah, bukan waktunya!", "worried", "phone_r", "berbisik, bingung antara senang dan takut", **J),
            L("udin", "Udin punya nomor Bang Nicol. Udin telepon, ya.", "worried", "phone_r", "pelan, polos"),
            L("udin", "Halo, Bang Nicol? Udin di kamar mayat.", "scared", "phone_r", "polos, pelan, datar", sfx="phone_on"),
        ], time="night", mood="spooky"),
        S("mobil_depan", ["nicol"], [
            L("nicol", "KAMAR MAYAT?! Din, lo... udah meninggal?!", "shock", "phone_r", "kaget, suara naik", **J),
            IN("nicol", "Hari pertama pegang kunci mobil, langsung ditelepon dari kamar mayat.", "scared", **J),
            L("nicol", "Tunggu di situ! Eh, jangan di situ! Pokoknya gue jemput!", "angry", "fist_up", "panik tapi tegas"),
            L("nicol", "Ini bukan order. Ini darurat.", "worried", "idle", "berat, serius"),
        ], time="night", drive=["nicol"], card="DI MOBIL PUTIH BANG NICOL..."),
        S("rs_kamar_mayat", ["bayu", "iqbal", "udin"], [
            L("iqbal", "Kak... pintunya... kebuka sendiri.", "scared", "point_r", WH,
              before=[FLICK(2.0), fx("shake", 0.6, sfx="creak")]),
            L("bayu", "Bang Nicol... cepetan... please.", "scared", "clasp", "berbisik putus asa",
              after=[shadow("hantu_dokter", 1850, 1100, 3.0, sfx="thump"), react("udin", "scared", 1.2, gesture="shock", sfx="heartbeat"),
                     cap("TIDAK ADA PASIEN YANG PULANG... SEBELUM SEMBUH", 2.8, sfx="sting")]),
        ], time="night", mood="spooky", card="SEMENTARA ITU, DI KAMAR MAYAT..."),
    ])

# ======================================================================= EP 21
EP21 = dict(
    title="JEMPUTAN BUKAN ORDER",
    yt_title="Telepon Tengah Malam: Bang, Jemput di Kamar Mayat",
    thumb_text="SALAH TITIK JEMPUT LAGI!",
    description=("Terjebak di kamar mayat, Iqbal punya rencana gila: lagu funkot Mas Suzuki full volume. Mereka kabur ke parkiran, "
                 "tapi mobil Bang Nicol tidak ada... karena Udin kasih titik jemput yang salah. TAMAT arc Rumah Sakit Harapan Kota."),
    tags=TAGS + ["nicol", "gojek mobil", "tamat"],
    end_question="KAMU PERNAH SALAH KASIH TITIK JEMPUT?",
    recap="TERJEBAK DI KAMAR MAYAT",
    summary=("Iqbal memutar rekaman funkot Mas Suzuki full volume; hantu dokter dan suster ngesot yang benci berisik menutup telinga. "
             "Mereka kabur sampai parkiran belakang, padahal Nicol menunggu di depan IGD; Nicol datang, ikut kabur, dan mengantar mereka "
             "gratis, bukan order, sementara Udin tidur di jok belakang. Paginya di Warkop Mbak Tari subscriber Bayu naik jadi 29, "
             "Udin minta jadi penumpang order pertama Nicol, dan Tari bercerita ada pelanggan subuh yang duduk di lantai. TAMAT."),
    cliffhanger="",
    facts=["Hantu RS Harapan Kota benci suara berisik; funkot Suzuki membuat mereka menutup telinga.",
           "Nicol menjemput gratis, 'bukan order'; order pertamanya nanti siang adalah Udin.",
           "Subscriber Bayu Vlog naik jadi 29.", "Iqbal resmi anggota tetap tim uji nyali Bayu."],
    memory=[dict(who="nicol", remembers="Menyelamatkan Bayu, Udin dan Iqbal dari RS Harapan Kota; salah titik jemput di depan IGD."),
            dict(who="iqbal", remembers="Rencana funkot berhasil mengusir hantu; anggota tetap tim Bayu."),
            dict(who="tari", remembers="Subuh ada dua pelanggan aneh: berjas putih dan yang duduk di lantai."),
            dict(who="udin", remembers="Tidur di jok belakang mobil Bang Nicol; mau jadi penumpang order pertamanya.")],
    relations=[dict(a="bayu", b="nicol", note="Bayu berutang nyawa; Nicol tetap menolak jadi tamu tetap Bayu Vlog."),
               dict(a="iqbal", b="bayu", note="Partner tetap; Iqbal ahli statistik dan strategi."),
               dict(a="udin", b="nicol", note="Udin akan jadi penumpang order pertama Nicol (nyambung Komplek Diamond Ep3).")],
    events=["Funkot Suzuki mengusir hantu rumah sakit.", "Nicol menjemput tim di parkiran rumah sakit.",
            "Subscriber Bayu naik jadi 29."],
    short=dict(scene=7, from_line=0, to_line=5, hook="ADA YANG NEMPEL DI KACA BELAKANG??"),
    subs_after=29, live_viewers=[15, 27],
    scenes=[
        S("rs_kamar_mayat", ["bayu", "iqbal", "udin"], [
            L("bayu", "Ini bukan konten lagi. Ini... beneran minta tolong.", "scared", "clasp", "berbisik serius, gemetar",
              before=[HOROR(), HUD(15, 26, 5.0)]),
            L("iqbal", "Tunggu. Aku punya ide. Tadi di angkot aku rekam lagu Mas Suzuki.", "worried", "phone_r", "berbisik, berpikir cepat"),
            L("iqbal", "Ini rumah sakit. Harus tenang. Hantunya pasti benci suara berisik!", "worried", "explain", "berbisik yakin"),
            L("udin", "Kayak Hantu Gedung Tua, Bang. Dia juga nggak suka berisik.", "worried", "point_l", "polos, pelan"),
            L("bayu", "Bal, kamu jenius. Volume full!", "scared", "fist_up", "berbisik keras, nekat"),
        ], time="night", mood="spooky", card="KAMAR MAYAT..."),
        S("rs_kamar_mayat", ["hantu_dokter", "suster_ngesot", "iqbal"], [
            L("hantu_dokter", "Pasien... kembali... ke ranjang...", "angry", "point_r", "berat, dingin, menggema", enter=True),
            L("suster_ngesot", "Kakinya... dulu...", "angry", "both_out", "serak, menyeret", enter=True, sfx="creak"),
            L("iqbal", "Maaf, Dok! Maaf, Sus! Ini resep dari Mas Suzuki!", "scared", "phone_r", "berteriak panik",
              after=[music("dj_funkot_sirene", "DJ SIRENE NGEBUT (Funkot Mabok Remix)", 1.15)]),
            L("hantu_dokter", "INI... RUMAH SAKIT! HARAP... TENANG!", "angry", "facepalm_r", "marah kesakitan mendengar musik, menggema",
              sfx="record_scratch", **J),
            L("suster_ngesot", "Telinga suster... BERDENGUNG!", "angry", "clasp", "serak, kesakitan", **J),
            L("iqbal", "Sekarang! LARIII!", "scared", "shock", "berteriak",
              after=[run("iqbal", "right", 1200, 1.5), music(None, gain=0.0)]),
        ], time="night", mood="spooky", pos={"hantu_dokter": 820, "suster_ngesot": 380, "iqbal": 1450}),
        SIL("rs_lorong", ["bayu", "iqbal", "udin"], [
            CHASE(),
            run("bayu", "right", 1150, 1.5, ["iqbal", "udin"]),
            react("udin", "strain", 1.0, gesture="shock", sfx="gulp"),
        ], time="night", mood="spooky", run_continuation=True, card="KABUR LEWAT LORONG...", pos={"bayu": 500, "iqbal": 200, "udin": -100}),
        SIL("rs_lobi", ["bayu", "iqbal", "udin"], [
            run("bayu", "right", 1150, 1.5, ["iqbal", "udin"]),
            react("iqbal", "strain", 1.0, gesture="shock", sfx="run_steps"),
        ], time="night", mood="spooky", run_continuation=True, card="LEWAT LOBI... KE PARKIRAN", pos={"bayu": 500, "iqbal": 200, "udin": -100}),
        S("rs_parkir", ["bayu", "iqbal", "udin"], [
            L("iqbal", "Parkiran! Tapi kosong! Mobil Bang Nicol mana?", "strain", "both_out", "ngos-ngosan, panik"),
            L("udin", "Bang Nicol bilang... dia nunggu di depan IGD.", "worried", "phone_r", "ngos-ngosan, polos"),
            L("bayu", "INI PARKIRAN BELAKANG, DIN! SALAH TITIK JEMPUT!", "angry", "facepalm_r", "berteriak frustrasi", **J),
            L("iqbal", "Kak... dengar. Suara seretan... dan langkah sepatu.", "scared", "point_l", WH,
              after=[shadow("suster_ngesot", 150, 800, 3.2, sfx="creak")]),
        ], time="night", mood="spooky", card="PARKIRAN BELAKANG..."),
        S("rs_parkir", ["nicol", "bayu", "iqbal"], [
            L("nicol", "MASUK! Mobil gue di sini! Ini bukan order, gratis!", "angry", "both_out", "keras, berwibawa, panik ditahan",
              enter=True, sfx="horn"),
            L("bayu", "Bang Nicol! Kami kira Abang di IGD!", "scared", "shock", "lega tapi masih panik"),
            L("nicol", "Gue muter dua kali. Kayak bakal order pertama gue nanti.", "worried", "scratch_r", "kering, ngos-ngosan", **J),
            L("iqbal", "Bang... di belakang Abang...", "scared", "point_r", WH, sfx="ghost_reveal"),
            IN("nicol", "Jangan nengok. Mantan preman nggak nengok. Mantan preman... LARI.", "scared", **J),
            L("nicol", "MASUK MOBIL! SEKARANG!", "scared", "shock", "berteriak",
              after=[run("nicol", "left", 1200, 1.5, ["bayu", "iqbal"])]),
        ], time="night", mood="spooky"),
        SIL("rs_parkir", ["hantu_dokter"], [
            react("hantu_dokter", "angry", 1.2, gesture="point_r"),
            cap("BRRRMMM...!", 1.6, sfx="engine"),
            shadow("suster_ngesot", 300, 1500, 3.0, sfx="creak"),
            cap("PASIEN KABUR...", 2.0, sfx="sting"),
        ], time="night", mood="spooky", card="DI BELAKANG MEREKA...", pos={"hantu_dokter": 1300}),
        S("jalan", ["nicol", "bayu", "iqbal"], [
            L("nicol", "Pegangan! Gue bukan sopir ugal-ugalan, tapi malam ini pengecualian!", "strain", "fist_up", "tegas, napas berat"),
            L("iqbal", "Bang, ada... suster nempel di kaca belakang!", "scared", "shock", "panik melengking", sfx="heartbeat"),
            L("bayu", "Gas, Bang! GAS!", "scared", "both_out", "berteriak"),
            L("iqbal", "...Eh, bukan. Itu kantong plastik.", "worried", "scratch_r", "malu, pelan", **J),
            L("bayu", "BAL!", "angry", "facepalm_r", "kesal campur lega", **J),
            L("nicol", "Udin mana?", "worried", "idle", "berat, khawatir"),
            L("iqbal", "Rebahan di jok paling belakang, Bang. Tidur. Dari tadi.", "shock", "point_l", "tidak percaya", **J),
            IN("nicol", "Persis kayak dulu di terminal. Anak ini bisa tidur di mana aja.", "happy", **J),
        ], time="night", ride=dict(vehicle="mpv_putih", riders={"driver": "nicol", "front": "iqbal", "rear": "bayu"}),
            card="MOBIL PUTIH BANG NICOL..."),
        S("warung_kopi", ["tari", "bayu", "iqbal"], [
            L("tari", "Mas Bayu, videonya rame lho. Kucing saya sampai ikut nonton.", "happy", "explain", "ramah, medok", **J),
            L("bayu", "Mbak Tari, dua puluh sembilan subscriber! Naik sepuluh!", "happy", "phone_r", "girang sekali",
              before=[HUD(27, 29, 5.0)], **J),
            L("iqbal", "Itu naik lima puluh dua persen, Kak. Statistiknya bagus. Mentalku yang jelek.", "happy", "explain", "ceria, capek", **J),
            L("tari", "Kopinya gratis buat yang selamat. Termasuk Mas Nicol.", "happy", "explain", "manis, medok", **J),
        ], card="BESOK PAGINYA..."),
        S("warung_kopi", ["nicol", "udin", "bayu"], [
            L("nicol", "Gue mampir. SKCK jadi, mobil jadi. Order pertama... nanti siang.", "happy", "fist_up", "bangga, kering",
              enter=True, **J),
            L("udin", "Bang Nicol, Udin mau jadi penumpang order pertama!", "happy", "both_out", "girang", **J),
            L("nicol", "Boleh. Asal titik jemputnya benar.", "smug", "point_r", "datar, menyindir", **J),
            L("bayu", "Bang, mau jadi bintang tamu tetap Bayu Vlog?", "happy", "explain", "merayu", **J),
            L("nicol", "Jangan. Muka gue masih gugup.", "normal", "cross", "datar", **J),
        ]),
        S("warung_kopi", ["tari", "iqbal", "udin"], [
            L("tari", "Oh iya. Tadi subuh ada yang pesan kopi. Dua orang.", "normal", "think_r", "santai, medok"),
            L("tari", "Yang satu pakai jas putih. Yang satu... duduknya di lantai.", "worried", "explain", "pelan, bingung"),
            L("iqbal", "Mbak... terus perginya... sambil ngesot?", "scared", "shock", "berbisik ngeri", sfx="sting"),
            L("tari", "Lho, Mas Iqbal kok tahu?", "normal", "scratch_r", "polos"),
            L("udin", "Udin... pingsan dulu, ya.", "scared", "clasp", "pelan, lemas",
              after=[ZZZ("udin", 2.0), cap("TAMAT", 2.4, sfx="ding")], **J),
        ]),
    ])

EPISODES = [EP17, EP18, EP19, EP20, EP21]


def build():
    """Return the finished episode dicts (ids, arc block, face inference, Suzuki trait, Madura rhythm)."""
    import drama_satpam as SP
    import drama_expr as EX
    import drama_suzuki as SZ
    out = []
    for i, ep in enumerate(EPISODES):
        num = FIRST + i
        ep = json.loads(json.dumps(ep))
        ep.update(id=f"ep{num:02d}", status="script", final=(i == len(EPISODES) - 1),
                  arc=dict(id=ARC["id"], title=ARC["title"], index=i + 1, total=ARC["eps"]), written_wita="2026-12-09 21:00",
                  author="owner arc (t859u)", cold_open=True)
        if not ep.get("cliffhanger"):
            ep.pop("cliffhanger", None)
        SP.fix_expressions(ep)
        EX.infer_episode(ep)
        SZ.apply(ep)
        k_ = 0
        for sc_ in ep["scenes"]:
            for l_ in sc_.get("lines") or []:
                if l_["who"] == "suzuki" and "memanjang" not in l_.get("dir", ""):
                    l_["dir"] = (l_.get("dir", "") + ", " + MADURA[k_ % len(MADURA)]).strip(", ")[:160]
                    k_ += 1
        out.append(ep)
    return out


def main(force=False, out_dir=None):
    EPS = A / "episodes"
    eps = build()
    for ep in eps:
        path = EPS / f"{ep['id']}.json"
        if path.exists() and not force:
            st = json.loads(path.read_text(encoding="utf-8")).get("status")
            if st not in (None, "script"):
                print(f"skip {path.name} (status {st})")
                continue
        txt = json.dumps(ep, indent=2, ensure_ascii=False) + "\n"
        path.write_text(txt, encoding="utf-8")
        if out_dir:
            Path(out_dir, path.name).write_text(txt, encoding="utf-8")
        print("wrote", path.name, len(ep["scenes"]), "scenes", sum(len(s["lines"]) for s in ep["scenes"]), "lines")
    ap = A / "world" / "arcs.json"
    st = json.loads(ap.read_text(encoding="utf-8"))
    cur = st.get("current")
    if cur and cur.get("id") != ARC["id"]:
        if str(cur.get("id", "")).startswith("loki") and not cur.get("eps_done"):
            # an unstarted auto-planned arc goes back to stock (it will run after this arc)
            stock = {k: v for k, v in cur.items() if k not in ("eps_done", "start_ep")}
            gen = st.setdefault("generated", [])
            if cur["id"] not in {g.get("id") for g in gen}:
                gen.append(stock)
            st["used_bank"] = [u for u in st.get("used_bank", []) if u != cur["id"]]
        else:
            st["completed"].append(dict(id=cur["id"], title=cur["title"], eps=cur.get("eps_done", []),
                                        summary=cur.get("logline", "")[:200]))
    st["current"] = dict(ARC, eps_done=[e["id"] for e in eps], start_ep=FIRST)
    if ARC["id"] not in st.setdefault("used_bank", []):
        st["used_bank"].append(ARC["id"])
    ap.write_text(json.dumps(st, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("arcs.json: current =", ARC["id"])




# ======================================================================= roster / bible / config patches
IQBAL_VOICE = "Achird"          # chosen by the producer-judge voice test (see --voice-test); shared only with never-aired 'joko'
ROSTER_PATCH = {
    "iqbal": dict(id="iqbal", name="Iqbal", tier="main", age=18,
                  role="Gamer 18 tahun, anak keluarga Blok C Komplek Diamond; anggota tim uji nyali Bayu Vlog",
                  bio=("Anak keluarga di Komplek Diamond, gamer (rank Mythic, mental Warrior). Rambut hitam jabrik ala Goku, kacamata "
                       "keren berbingkai tebal, kaos gamer 'GG', sneakers putih-merah. Ceria, ramah ke semua orang, pintar (hafal "
                       "syarat-syarat, suka menghitung peluang dan persen), suka mencoba semua hal baru (aplikasi baru, menu baru, lagu "
                       "baru). Tapi PENAKUT parah: teriak duluan, jalan paling tengah, sembunyi di belakang orang."),
                  catchphrases=["Peluangnya ... persen!", "Semua yang baru, pasti aku coba!", "Ini namanya dilema gamer.",
                                "Aku jalan paling tengah."],
                  voice=IQBAL_VOICE,
                  voice_style=("Kamu cowok Indonesia delapan belas tahun, anak gamer kompleks perumahan yang ceria, ramah dan pintar; "
                               "suara remaja cowok yang ringan dan jernih, tempo cepat dan bersemangat seperti sedang main game, "
                               "gampang kaget dan suara melonjak tinggi kalau takut, logat Jakarta santai. Bicara natural seperti "
                               "orang Indonesia asli, hidup, tidak datar, tidak seperti robot."),
                  props=[], look_override=True),
    "suster_ngesot": dict(id="suster_ngesot", name="Suster Ngesot", tier="backup", age=0,
                          role="Hantu suster penunggu lorong lantai dua gedung lama RS Harapan Kota",
                          bio=("Hantu suster berseragam putih bernoda darah, topi perawat, rambut panjang kusut menutupi wajah, kulit "
                               "pucat kehijauan. Kakinya tidak bisa berdiri: menyeret badan di lantai (ngesot) tapi SANGAT cepat. "
                               "Selalu ingin 'memeriksa kaki' orang yang sehat. Benci suara berisik. SEREM, bukan lucu."),
                          catchphrases=["Pasien... baru...?", "Kakinya... belum... diperiksa...", "Sini... suster... periksa..."],
                          voice="Gacrux",
                          voice_style=("Kamu hantu suster perempuan yang menyeramkan; suara serak, dingin dan berbisik menyeret tiap "
                                       "kata dengan jeda panjang, kadang tiba-tiba membentak keras. Pelan, menggema, membuat merinding. "
                                       "Bukan lucu, bukan ramah."),
                          props=[], ghost=True),
    "hantu_dokter": dict(id="hantu_dokter", name="Hantu Dokter Jaga", tier="backup", age=0,
                         role="Hantu dokter jaga RS Harapan Kota yang tiga puluh tahun tidak pernah pulang",
                         bio=("Hantu dokter tinggi kurus: jas putih panjang bernoda darah, stetoskop, masker bedah berdarah, rambut "
                              "abu-abu, kulit kelabu, mata cekung. Jalan kaku dan pelan. Menganggap semua orang di rumah sakit adalah "
                              "pasien yang 'perlu operasi'. Benci pasien berisik ('Ini rumah sakit! Harap tenang!'). SEREM."),
                         catchphrases=["Jam besuk... sudah habis.", "Semua... perlu... operasi.", "Harap... tenang."],
                         voice="Charon",
                         voice_style=("Kamu hantu dokter laki-laki tua yang menyeramkan; suara berat, dalam, dingin dan datar seperti "
                                      "dokter yang lelah, bicara sangat pelan dengan jeda panjang, lalu membentak menggema di kata "
                                      "terakhir. Membuat merinding, tidak lucu."),
                         props=[], ghost=True),
}
ROSTER_EDIT = {   # field updates on existing characters
    "tari": dict(role="Pemilik tetap Warkop Mbak Tari (warung_kopi); gadis Klaten 19 tahun",
                 bio=("Gadis 19 tahun dari Klaten, pemilik TETAP Warkop Mbak Tari (set warung_kopi) sejak Eps.15. Ramah banget, "
                      "sopan, logat Jawa medok, suka kucing (kucing jahe kesayangannya bernama Jahe). Polos tapi pintar dagang: "
                      "kopi gratis asal warkopnya disebut tiga kali."),
                 catchphrases=["Nggih, Mas...", "Kopinya saya bikin pakai hati.", "Jahe itu nama kucing saya."]),
    "udin": dict(bio_append=" PENAKUT: takut gelap, hantu dan rumah sakit; gemetar dan pengin pulang, tapi tetap ikut (dan tetap ketiduran)."),
    "suzuki": dict(fixed_traits_append=["SETIAP menyetir penumpang memutar LAGU ACAK (DJ/funkot asli, bebas hak cipta) dengan "
                                        "VOLUME FULL: penumpang harus berteriak dan saling salah dengar; subtitle membawa dialog.",
                                        "Gaspol sampai kelewatan penumpang yang melambai, lalu mundur lagi lebih cepat dari majunya."]),
}
BIBLE_PLACES = [
    dict(id="warung_kopi", name="Warkop Mbak Tari",
         desc="warung kopi di pinggir jalan dekat Komplek Diamond; pemilik TETAP: Tari (19, Klaten) dengan kucing jahe bernama Jahe; papan menu, kopi jahe kucing; tempat nongkrong siang Bayu, Udin, Iqbal."),
    dict(id="pos_perbatasan", name="Pos Satpam Depan Komplek Diamond",
         desc="pos Pak Burhan di gerbang Komplek Diamond; tempat ngopi, nunggu angkot, dan 'ADU NASIB' Bayu vs Nicol."),
    dict(id="rs_lobi", name="Lobi Gedung Lama RS Harapan Kota", desc="kursi tunggu berdebu, loket kosong, lampu TL berkedip; ditutup lima tahun."),
    dict(id="rs_lorong", name="Lorong Lantai Dua RS Harapan Kota", desc="lorong panjang, pintu bangsal, bekas seretan merah di lantai; wilayah suster ngesot."),
    dict(id="rs_bangsal", name="Bangsal Lama RS Harapan Kota", desc="ranjang-ranjang besi bertirai; tempat visite tengah malam hantu dokter jaga."),
    dict(id="rs_kamar_mayat", name="Kamar Mayat RS Harapan Kota", desc="laci-laci jenazah, brankar bertutup kain, dingin; pintu terbuka sendiri."),
    dict(id="polres_skck", name="Polres Kota - Loket SKCK", desc="tempat Nicol bikin SKCK untuk daftar Gojek mobil (Komplek Diamond Ep2)."),
    dict(id="mobil_depan", name="Dalam MPV Putih Nicol", desc="kabin MPV putih Nicol (sewa-beli dari Om Dedi), Nicol menyetir."),
    dict(id="rs_parkir", name="Parkiran Belakang RS Harapan Kota", desc="parkiran belakang gelap (BUKAN depan IGD!), lampu jalan redup, ambulans tua."),
]
BIBLE_CHARS = {
    "iqbal": dict(memory=[], wants="mencoba semua hal baru dan naik rank", fears="hantu, gelap, rumah sakit malam",
                  personality=("18 tahun, gamer anak Blok C Komplek Diamond; rambut Goku, kacamata keren, sneakers; ceria, ramah, pintar "
                               "(statistik & peluang dalam persen), suka hal baru, PENAKUT."),
                  home="komplek_diamond"),
    "tari": dict(memory=[], wants="warkopnya rame dan kucing-kucing kenyang", fears="orang kota yang galak",
                 personality="ramah banget, medok Klaten, suka kucing; PEMILIK TETAP Warkop Mbak Tari (warung_kopi)", owns="warung_kopi"),
    "suster_ngesot": dict(memory=[], wants="memeriksa kaki orang yang sehat", fears="suara berisik",
                          personality="hantu suster ngesot RS Harapan Kota; serem, serak, cepat walau menyeret badan", ghost=True),
    "hantu_dokter": dict(memory=[], wants="semua pasien dioperasi dan diam", fears="suara berisik",
                         personality="hantu dokter jaga 30 tahun tidak pulang; jas putih & masker berdarah; dingin dan serem", ghost=True),
}
BIBLE_RELATIONS = {
    "bayu|iqbal": "Iqbal anggota tetap tim uji nyali Bayu; ahli statistik dan strategi, penakut.",
    "iqbal|udin": "Sama-sama penakut; Iqbal suka menghitung, Udin suka tidur.",
    "bayu|nicol": "Kenal di pos depan Komplek Diamond; Nicol menolong mereka dari RS Harapan Kota (bukan order) tapi menolak jadi bintang tamu.",
    "iqbal|nicol": "Iqbal hafal syarat SKCK dan memberi nomornya; Nicol diam-diam khawatir pada bocah-bocah itu.",
    "bayu|tari": "Bayu menyebut Warkop Mbak Tari tiga kali demi kopi gratis.",
    "nicol|udin": "Abang-adik dari terminal; Udin akan jadi penumpang order pertama Nicol (Komplek Diamond Ep3).",
}
BIBLE_GAGS = [
    "Mas Suzuki SELALU memutar lagu acak volume full di angkot; penumpang teriak dan salah dengar (KECILIN, MAS! BUKAN GEDEIN!)",
    "Angkot Suzuki kelewatan penumpang karena gaspol, lalu mundur lebih cepat dari majunya",
    "Iqbal menghitung peluang dalam persen di saat paling tidak tepat",
    "Udin salah kasih titik jemput",
    "Nicol: 'Jangan direkam. Muka gue lagi gugup.'",
]
NEW_SETS = ["warung_kopi", "pos_perbatasan", "polres_skck", "rs_lobi", "rs_lorong", "rs_bangsal", "rs_kamar_mayat", "rs_parkir",
            "mobil_depan", "mobil_belakang"]
WRITER_NOTE = (" ARC RS (Eps.15-19): IQBAL (18, gamer Blok C Komplek Diamond, rambut Goku, kacamata keren, ceria-ramah-pintar, suka "
               "hal baru, PENAKUT) jadi anggota tetap tim Bayu & Udin. Warung kopi = WARKOP MBAK TARI, pemiliknya SELALU Tari. "
               "Mas Suzuki SELALU memutar lagu acak full volume saat menyetir. Nicol sudah kenal Bayu & Iqbal; order pertamanya Udin.")


def patch_world(out_dir=None):
    """Apply (idempotently) the roster / bible / config patches; also dump them as JSON next to the scripts."""
    rp = A / "roster.json"
    ros = json.loads(rp.read_text(encoding="utf-8"))
    by = {c["id"]: c for c in ros["cast"]}
    for cid, d in ROSTER_PATCH.items():
        if cid in by:
            by[cid].clear()
            by[cid].update(d)
        else:
            ros["cast"].append(dict(d))
    for cid, d in ROSTER_EDIT.items():
        c = by[cid]
        for k, v in d.items():
            if k == "bio_append":
                if v.strip() not in c.get("bio", ""):
                    c["bio"] = c.get("bio", "") + v
            elif k == "fixed_traits_append":
                ft = c.setdefault("fixed_traits", [])
                ft += [x for x in v if x not in ft]
            else:
                c[k] = v
    rp.write_text(json.dumps(ros, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    bp = A / "world" / "bible.json"
    bib = json.loads(bp.read_text(encoding="utf-8"))
    have = {p["id"]: p for p in bib["places"]}
    for p in BIBLE_PLACES:
        if p["id"] in have:
            have[p["id"]].update(p)
        else:
            bib["places"].append(dict(p))
    for cid, d in BIBLE_CHARS.items():
        cur = bib["characters"].setdefault(cid, {})
        mem = cur.get("memory") or []
        cur.update(d)
        cur["memory"] = mem
    u = bib["characters"].setdefault("udin", {})
    if "rumah sakit" not in u.get("fears", ""):
        u["fears"] = (u.get("fears", "") + ", rumah sakit malam").strip(", ")
    if "PENAKUT" not in u.get("personality", ""):
        u["personality"] = u.get("personality", "") + "; PENAKUT"
    s = bib["characters"].setdefault("suzuki", {})
    ft = s.setdefault("fixed_traits", [])
    ft += [x for x in ROSTER_EDIT["suzuki"]["fixed_traits_append"] if x not in ft]
    bib["relations"].update(BIBLE_RELATIONS)
    bib["running_gags"] += [g for g in BIBLE_GAGS if g not in bib["running_gags"]]
    bib["warkop_owner"] = dict(set="warung_kopi", owner="tari", name="Warkop Mbak Tari", since="ep17 (Eps.15)",
                               rule="Pemilik warung_kopi SELALU Tari; dia selalu ada di cast adegan warung_kopi.")
    bp.write_text(json.dumps(bib, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    cp = A / "config.json"
    cfg = json.loads(cp.read_text(encoding="utf-8"))
    cfg["sets_enabled"] += [x for x in NEW_SETS if x not in cfg["sets_enabled"]]
    if "iqbal" not in cfg["main_cast"]:
        cfg["main_cast"].append("iqbal")
    be = cfg.setdefault("backup_cast_enabled", [])
    be += [x for x in ("suster_ngesot", "hantu_dokter", "tari", "burhan") if x not in be]
    if "ARC RS" not in cfg.get("notes_for_writer", ""):
        cfg["notes_for_writer"] = cfg.get("notes_for_writer", "") + WRITER_NOTE
    cp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if out_dir:
        Path(out_dir, "roster_patch.json").write_text(json.dumps(dict(replace_or_add=ROSTER_PATCH, edit=ROSTER_EDIT), indent=2,
                                                                 ensure_ascii=False) + "\n", encoding="utf-8")
        Path(out_dir, "bible_patch.json").write_text(json.dumps(dict(places=BIBLE_PLACES, characters=BIBLE_CHARS,
                                                                     relations=BIBLE_RELATIONS, running_gags=BIBLE_GAGS,
                                                                     warkop_owner=bib["warkop_owner"]), indent=2,
                                                                ensure_ascii=False) + "\n", encoding="utf-8")
        Path(out_dir, "config_patch.json").write_text(json.dumps(dict(sets_enabled_add=NEW_SETS, main_cast_add=["iqbal"], backup_cast_enabled_add=["suster_ngesot", "hantu_dokter"],
                                                                      notes_for_writer_append=WRITER_NOTE), indent=2,
                                                                 ensure_ascii=False) + "\n", encoding="utf-8")
    print("roster/bible/config patched")


if __name__ == "__main__":
    od = None
    for a in sys.argv[1:]:
        if a.startswith("--out="):
            od = a.split("=", 1)[1]
    patch_world(od)
    main("--force" in sys.argv, od)
