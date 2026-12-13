# Cadangan render Rosa

Repo aktif saat ini: `kikiehhh/fb-auto-poster`, branch `main`. Jangan menyalakan publisher kedua untuk kanal yang sama. `post.yml` (Short) dan `yt_long.yml` (video panjang) memiliki jadwal terpisah untuk mengisi stok dan untuk menerbitkan. Jadwal isi stok menjalankan `--fill-queue`, merender paling banyak satu video per proses, dan **tidak** mengunggah ke YouTube atau platform lain. Masing-masing jenis berhenti mengisi pada 10 video siap. Lima per jenis bisa dipakai sebagai batas stok sehat.

- Lihat **Cadangan Rosa … siap dan belum tayang** di Job Summary. Jumlah itu dihitung saat proses mulai dan tidak menghitung media yang sedang dirender atau belum berhasil disimpan sebagai artefak.
- Cadangan dihitung satu kali per topik. Artefak kadaluarsa, kosong, dari proses yang tidak cocok, atau sudah tercatat di riwayat publikasi tidak dihitung.
- File cadangan adalah artefak Actions terenkripsi dengan retensi 30 hari. Jangan mengganti rahasia enkripsi saat masih ada cadangan yang perlu digunakan tanpa rencana migrasi.
- Pada slot publikasi normal, gerbang jadwal dan catatan publikasi yang ada tetap berlaku. Jika rilis pagi terlewat, cek dulu riwayat dan tindakan yang masih berjalan. Jangan pakai mode backfill untuk mencoba mengatasi masalah stok.
- Tes tanpa API atau unggahan: `python -m unittest discover -s tests -p 'test_rosa_queue.py' -v`.
