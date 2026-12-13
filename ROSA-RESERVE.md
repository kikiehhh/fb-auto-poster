# Alur render Rosa

Repo aktif: `kikiehhh/fb-auto-poster`, branch `main`. Jangan menyalakan publisher kedua untuk kanal yang sama.

Rosa merender langsung untuk slot normal melalui `post.yml` (Short) dan
`yt_long.yml` (video panjang). Jadwal produksi dan percobaan susulan
tetap sama. Estafet di luar jendela tayang tidak menjalankan renderer;
di dalam jendela, gerbang publikasi dan catatan yang ada tetap berlaku.
Push kode ke main tidak menjalankan kedua publisher ini.

Stok video cadangan Rosa dinonaktifkan sesuai arahan terbaru: kedua
workflow memberi `ROSA_RESERVE_ENABLED=0`, tidak punya cron isi stok, dan
tidak mengambil cadangan lama saat slot normal. Artefak lama tidak
dihapus dan tetap kedaluwarsa sesuai retensi awalnya. Mode cadangan
dapat dikembalikan dengan me-revert perubahan ini setelah disetujui.

Tes lokal tanpa API, unggahan, atau GitHub Actions:
`python -m unittest discover -s tests -p 'test_rosa_workflow_modes.py' -v`.
Instal PyYAML agar tes routing workflow juga berjalan.
