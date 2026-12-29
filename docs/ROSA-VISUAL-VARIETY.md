# Rosa — variasi latar video pendek

Audit 29 Desember 2026: sejumlah video lama memakai 12–15 potongan gambar dari
enam sampai delapan ID Pixabay, lalu berulang dari awal. Contoh: `rosa-scale`
15 potongan tetapi enam sumber unik dalam riwayat. Kode lama berputar melalui
modulo jumlah sumber dan selalu memilih offset 20% yang sama.

Perbaikan:
- Tampung maksimum 16 sumber yang relevan untuk satu Short; hanya unduh jumlah
  yang dibutuhkan durasi dan shot VO, termasuk varian sosial dan YouTube.
  Untuk video panjang jumlah sumber maksimum menjadi 30, dipilih bergantian
  dari berbagai topik fakta. Jika durasi program 14 menit lebih panjang
  daripada seluruh materi sumber, pengulangan diperbolehkan hanya setelah
  semua rentang segar habis, dimulai dari offset berbeda. Short tetap tidak
  boleh mengulang rentang yang sama.
- Jadikan hasil pencarian beragam, pilih satu sumber baru sebelum mengulangi,
  dan gunakan rentang waktu berbeda tanpa overlap jika perlu. Bila footage
  kurang, tahan render; jangan pakai footage loop atau topik asal.
- Riwayat mencatat gabungan ID yang sungguh dipakai pada kedua varian sekali
  saja, sehingga episode mendatang dapat menghindarinya.
- Media sumber diproses dengan pemetaan video saja (`-map 0:v:0 -an`).
  Narator maupun musik latar Rosa yang sudah disetujui tidak diubah.

## Delapan tambahan bank latar

Semua halaman sumber ditinjau 29 Desember 2026 dan menyatakan Pixabay
Content License, yang memperbolehkan penggunaan komersial sebagai bagian
dari karya baru. Lihat [ringkasan lisensi](https://pixabay.com/service/license-summary/)
dan [ketentuan lengkap](https://pixabay.com/service/terms/). Ini bukan
klaim bahwa media tersebut tanpa copyright. Perhatikan hak pihak ketiga,
jangan redistribusi file stok mentah, jangan pakai audio sumber,
dan jangan mengisyaratkan dukungan merek. Sumber berikut bukan iklan,
logo, atau bintang yang sengaja ditampilkan. Adegan animasi ilmiah
hanya untuk ilustrasi, bukan bukti eksperimen nyata.

- [86259](https://pixabay.com/videos/laboratory-microscope-science-86259/) — lumosajans — laboratory, microscope, microscopy
- [55990](https://pixabay.com/videos/earth-moon-space-galaxy-planet-55990/) — Sachingh — earth moon, solar system, moon orbit, planet earth
- [110877](https://pixabay.com/videos/jellyfish-underwater-ocean-water-110877/) — ChristianBodhi — jellyfish, medusa
- [290688](https://pixabay.com/videos/wave-ocean-sea-beach-shoreline-290688/) — TonyDias7 — ocean waves, sea waves, ocean wave, surf, tide, shoreline
- [85837](https://pixabay.com/videos/trees-woods-forest-sunlight-85837/) — JoshuaWoroniecki — forest, woodland, sunlight trees
- [55718](https://pixabay.com/videos/pyramid-giza-egypt-desert-sand-55718/) — tommyvideo — pyramid, pyramids, giza
- [94746](https://pixabay.com/videos/heart-human-heart-anatomy-organ-94746/) — NickiAnimations — human heart, heart anatomy, heartbeat, heart beating
- [237755](https://pixabay.com/videos/river-flowing-water-forest-tree-237755/) — Engin_Akyurt — river, freshwater, water flow

Sumber dipanggil melalui ID pada API resmi Pixabay yang sudah menjadi
bagian dari pipeline Rosa; tidak ada media stok mentah dalam repo publik.
Prioritas bank hanya ketika kata kunci inti fakta cocok, ID belum dipakai,
dan metadata API lulus pemeriksaan relevansi/durasi. Jika semua
pencarian faktanya tidak cukup, jangan ganti secara diam-diam ke fakta lain
atau stok latar generik yang tidak relevan. Bila ID ditarik,
API menolak atau pembatasan akses muncul, pencarian normal tetap berjalan.
Tidak mengubah jadwal, ledger historis, atau video yang telah tayang.

Tes offline meliputi kurasi, cache API, fallback, duplikasi ID, 15 shot
dengan pool baru, offset kedua yang bukan salinan pertama, durasi tepat,
penolakan footage kurang, dan pemetaan video tanpa audio. Unduhan aktual
menunggu runner yang sudah memiliki akses API; halaman publik menolak
permintaan otomatis dari komputer ini. Tidak ada unduhan sumber musik.
