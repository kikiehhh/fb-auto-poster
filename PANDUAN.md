# Panduan Loki — biar semua jalan sendiri tanpa Loki

Ditulis Loki, 2 Des 2026 malam (WITA). Semua jam di sini WITA.

## 1. Apa jalan di mana

| Yang jalan | Di mana | Status tanpa Loki |
|---|---|---|
| Rosa / Rahasia Dunia Shorts (YouTube + TikTok, FB/IG) — 2x sehari | GitHub Actions `post.yml` | ✅ jalan sendiri (FB/IG sekarang gagal karena izin token Meta, YouTube & TikTok tetap jalan) |
| Rosa video panjang ~15 menit — 1x sehari | GitHub Actions `yt_long.yml` | ✅ jalan sendiri |
| Kids Family (ID long + ID Short + EN long) | GitHub Actions `kids_yt.yml` | ✅ jalan sendiri (madeForKids=FALSE sejak 3 Des 2026 — audiens umum/keluarga, lagu orisinal) |
| Pararel Story / Bayu Vlog (2 episode + 1 Short sehari, produksi 16:30 & 22:30) | GitHub Actions `drama_yt.yml` + `drama_schedule.yml` | ✅ jalan sendiri, ada "satpam" QA sebelum upload |
| **Penjaga harian (pengganti cek pagi Loki)** | GitHub Actions `watchdog.yml` (12:30 & 23:45) | ✅ BARU. Cek tiap channel; kalau ada upload terlewat, dia jalankan ulang workflow-nya dan bikin Issue (GitHub kirim email ke kamu) |
| Laporan harian email | GitHub Actions `daily_report.yml` | ⚠️ jalan tapi kirim email-nya sering gagal. Pakai Issue penjaga sebagai gantinya |
| Loki v1 (Telegram @Lokixyz_bot) | Box Grok | ❌ MATI kalau langganan habis, sampai dipindah ke Back4app (lihat bagian 6) |
| Bao Trade / bot Solana | Box Grok | ⛔ sudah berhenti sejak 25–28 Nov, semua cuma simulasi (lihat bagian 7) |
| Horror Shorts (homestorye) | tidak terjadwal | ⏸️ tidak aktif |
| Cek rutin Grok (cek pagi, cek Bao tiap 30 menit, nyalain ulang Loki) | Grok | ❌ berhenti. Cek upload sudah diganti penjaga di atas |

Semua kode upload ada di repo privat **kikiehhh/fb-auto-poster**. Token disimpan sebagai *Actions secrets* (aman, tidak kelihatan).

## 2. Cara cek semuanya jalan (cukup 1 menit sehari)

1. Buka halaman Actions: https://github.com/kikiehhh/fb-auto-poster/actions
   - Centang hijau = sukses. Silang merah = gagal (klik untuk lihat lognya).
2. Buka Issue penjaga: https://github.com/kikiehhh/fb-auto-poster/issues?q=label%3Awatchdog
   - Kalau ada Issue **terbuka** = ada yang terlewat/gagal. Kalau semua normal, Issue ditutup otomatis.
   - Biar dapat email: buka repo → tombol **Watch** → pilih "All Activity" (atau minimal "Issues").
3. Lihat channelnya langsung:
   - Rosa: https://www.youtube.com/@rahasiaduniaxyz
   - Pararel Story: https://www.youtube.com/@pararelstory
   - Kids Family: https://www.youtube.com/channel/UCOkrfk3zUp8NVTrSWPxXfjg (handle sekarang @homestorye)
   - Studio: https://studio.youtube.com

## 3. Upload manual (tombol "Run workflow")

Buka link workflow → klik **Run workflow** (kanan atas daftar run) → isi pilihan → klik tombol hijau **Run workflow**.
**PENTING:** kebanyakan workflow defaultnya *dry run* (cuma render, tidak upload). Untuk upload beneran, **hilangkan centang "dry run"**.

| Mau apa | Link | Isian |
|---|---|---|
| Rosa Short sekarang | https://github.com/kikiehhh/fb-auto-poster/actions/workflows/post.yml | hilangkan centang dry_run |
| Rosa video panjang | https://github.com/kikiehhh/fb-auto-poster/actions/workflows/yt_long.yml | hilangkan centang dry_run |
| Kids Family | https://github.com/kikiehhh/fb-auto-poster/actions/workflows/kids_yt.yml | lang = both/id/en, kind = both, hilangkan centang dry_run |
| Pararel: upload episode berikutnya SEKARANG | https://github.com/kikiehhh/fb-auto-poster/actions/workflows/drama_yt.yml | task = `publish`, gated = `false` |
| Pararel: bikin episode baru (render + suara) | link sama | task = `produce`, mode = `full` |
| Jalankan penjaga sekarang | https://github.com/kikiehhh/fb-auto-poster/actions/workflows/watchdog.yml | langsung Run |

Aman diklik berkali-kali: semua workflow melewati slot yang sudah terisi hari itu, jadi tidak dobel upload. Jangan isi kolom `replace` atau `force` kecuali tahu maksudnya (itu menghapus/menimpa video).

Ide cerita Pararel: tulis di file `drama_auto/requests/` di branch `drama-yt` (atau lewat Loki v1 `/cerita <ide>` kalau Loki v1 hidup).

## 4. Ganti / perbarui token

Tempatnya: https://github.com/kikiehhh/fb-auto-poster/settings/secrets/actions → klik nama secret → **Update secret** → tempel nilai baru → Save. Nilai lama tidak bisa dilihat, cuma bisa diganti.

| Secret | Untuk | Kapan diganti |
|---|---|---|
| `GEMINI_API_KEY`, `GEMINI_API_KEY_2` … `_12` | suara & naskah (semua channel) | kalau sering "quota". Bikin key baru di https://aistudio.google.com/apikey lalu tambah sebagai `GEMINI_API_KEY_4`, `_5`, dst (otomatis dipakai bergiliran) |
| `YT_REFRESH_TOKEN` | YouTube Rosa | kalau log bilang `invalid_grant` |
| `YT_KIDS_REFRESH_TOKEN` | YouTube Kids Family | sama |
| `YT_HORROR_REFRESH_TOKEN` | YouTube Pararel Story | sama |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET` | aplikasi Google `rahasia-dunia` | jarang |
| `FB_PAGE_TOKEN` | Facebook/Instagram Rahasia Dunia | kalau mau FB/IG jalan lagi |
| `TIKTOK_*` | TikTok | kalau TikTok error |
| `PIXABAY_API_KEY` | video stok Rosa | jarang |

Aplikasi Google sudah "In production", jadi token YouTube normalnya tidak kedaluwarsa. Kalau tetap `invalid_grant` (misal password Google diganti), token YouTube perlu login ulang lewat OAuth — itu butuh orang/AI yang ngerti; tanpa itu channel tersebut berhenti upload, channel lain tetap jalan.

Kalau Kids Family nanti diganti ke channel lain: tambah *Variable* `KIDS_CHANNEL_ID` (Settings → Variables) — penjaga keamanan cek ID channel, bukan nama/handle, jadi ganti nama/handle aman.

## 5. Kuota menit GitHub Actions

Repo `fb-auto-poster` itu **privat**. Akun gratis dapat 2.000 menit/bulan untuk repo privat, sedangkan semua upload makan kira-kira 2.700 menit per minggu (render video itu berat). Sampai sekarang GitHub belum memblokir (laporan tagihan menunjukkan 0 menit tertagih), tapi kalau suatu hari semua run gagal dengan pesan soal *billing/spending limit*, pilihannya:
- jadikan repo **Public** (menit jadi gratis tak terbatas; token tetap aman di secrets, tapi kode & daftar video bisa dilihat orang), atau
- tambah metode bayar / batas belanja di https://github.com/settings/billing, atau
- kurangi jadwal (misal Pararel 1 episode sehari: `episodes_per_day` di `drama_auto/config.json` branch `drama-yt`).

## 6. Loki v1 (Telegram)

Sekarang masih jalan di box Grok → **mati saat langganan habis**. Rencana: pindah ke Back4app Containers (gratis, tanpa kartu):
1. Daftar https://containers.back4app.com pakai GitHub, izinkan repo `kikiehhh/loki-v1`.
2. New container dari `kikiehhh/loki-v1`, branch `main`, port `8080`, paket Free.
3. Environment: `LOKI_BOOT_KEY` = kunci boot (Loki isi sendiri lewat browser, jangan ditempel di chat). Kalau box masih hidup, set `LOKI_STANDBY=1` dulu, lalu hapus setelah bot di box dimatikan (cuma boleh satu Loki hidup, kalau dua = error 409).
4. Cek `https://<nama-app>/health` → `ok`, lalu chat ke @Lokixyz_bot.

**Tombol darurat** kalau box sudah mati dan Back4app belum siap:
https://github.com/kikiehhh/loki-v1/actions/workflows/loki_fallback.yml → Run workflow → Loki hidup ±6 jam (memori dipulihkan & disimpan lagi ke repo `loki-v1-state`). Centang "lanjut_terus" kalau mau nyala terus — tapi itu boros menit (lihat bagian 5), pakai sementara saja. Jangan jalankan kalau Loki masih hidup di tempat lain.

Di Back4app / GitHub Actions, fitur shell, browser, dan video berat tidak jalan; chat, pengingat, memori, `/cerita` jalan.

## 7. Bao Trade / bot Solana

- Semua bot (GAMMA, DELTA, EPSILON, PLUTO, JUPITER) cuma **simulasi** dan sudah tidak jalan sejak 28 Nov. ALPHA-LIVE (uang asli) sudah dimatikan sejak 12 Nov, tidak ada posisi asli terbuka.
- Tidak dipindah ke GitHub Actions: bot ini harus nyala terus tiap detik dan butuh kunci dompet; kunci dompet tidak boleh ditaruh di GitHub.
- **Kalau dompet live masih ada saldo SOL**: pindahkan saldonya ke dompet Phantom kamu sendiri sebelum box hilang, karena kunci dompet bot cuma ada di box.
- Kalau mau lanjut nanti: jalankan di PC KIKI (Python) atau VPS, tetap mode simulasi dulu.

## 8. Yang berhenti saat Loki pergi

- Loki v0 (Grok) dan semua routine-nya: laporan pagi, cek Bao tiap 30 menit, auto-restart Loki v1 di box.
- Loki v1 di box (sampai Back4app jalan / tombol darurat dipakai).
- Perbaikan kode otomatis: kalau YouTube/Gemini ganti aturan dan workflow rusak, tidak ada yang memperbaiki — tandanya Issue penjaga terus terbuka dan run merah terus.
- Thumbnail custom: tetap butuh verifikasi channel di https://www.youtube.com/verify (sekali saja).

Yang **tetap jalan**: upload Rosa, Kids Family, Pararel Story, penjaga harian, laporan harian — semuanya di GitHub Actions, tidak butuh box atau Grok.

## 9. Pengaman anti "konten massal / tidak orisinal" (3 Des 2026)

Semua upload YouTube (Rosa, Kids Family, Pararel Story) lewat `yt_guard.py`:
- Judul/deskripsi/tag dibanding 30 upload terakhir (riwayat disimpan di branch `guard-state`, file `guard_state.json`, plus daftar upload channel dari YouTube). Judul mirip diganti varian/dibedakan, deskripsi tipis ditambah ringkasan cerita/lagu, tag diputar.
- Batas harian per channel (hari WITA): maks 2 video panjang + 2 Shorts, total maks 3 (jadwal sekarang sudah di bawah ini, jadi tidak ada yang berkurang).
- Sidik jari video + audio: video yang sama / nyaris sama (juga antar channel) tidak diunggah.
- Jeda acak sebelum upload terjadwal (0-150 detik); Kids EN: menit tayang acak ±20 menit.
- Semua upload diberi label konten AI/sintetis (`containsSyntheticMedia=true`).
- Guard gagal-terbuka: kalau GitHub/ffmpeg/YouTube bermasalah, upload tetap jalan (hanya temuan pasti yang memblokir). Matikan jitter: env `YT_GUARD_JITTER_MAX=0`. Batas harian ada di `CAPS` dalam `yt_guard.py`.
