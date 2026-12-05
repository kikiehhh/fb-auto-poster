# Produksi Home Eps. 2

Workflow Home berjalan di cabang default pada 05.27, 16.27, 19.27, dan 22.27 WITA. Jadwal berikutnya memakai ulang WAV yang tersedia ketika dialog belum lengkap. Master diperiksa dengan pemeriksaan geometri renderer dan disimpan di Drive.

## Pengaturan repo

- Simpan manifest antrean produksi di Drive. Isi variabel `HOME_MANIFEST_FILE_ID` dengan ID file JSON. Opsional, isi `HOME_VOICE_FILE_ID` dengan ID ZIP rekaman dari bank suara yang memakai jalur sesuai manifest.
- Isi `HOME_STATE_FOLDER_ID` dengan ID folder cache Drive privat, dengan akses terbatas ke akun yang ditunjuk. Cache ini menyimpan WAV dan master untuk dilanjutkan oleh jadwal berikutnya.
- Gunakan secret Gemini yang sudah ada dengan nama `GEMINI_API_KEY`, `GEMINI_API_KEY_2`, atau `GEMINI_API_KEY_3`.
- Gunakan OAuth Drive milik riple45 yang sudah berizin menulis ke folder review Home. Secret yang dibaca adalah `LOKI_GDRIVE_CLIENT_ID`, `LOKI_GDRIVE_CLIENT_SECRET`, dan `LOKI_GDRIVE_REFRESH_TOKEN`.
- Gunakan OAuth YouTube yang terhubung ke `@homestorye`. Workflow membaca `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, dan `HOME_YT_REFRESH_TOKEN` atau token Home lama yang masih valid. Pemeriksaan ID kanal mengunci publikasi ke Home.
- Periksa master Eps. 2, lalu isi variabel repository `HOME_APPROVED_SHA256` dengan checksum master dari log arsip. Jadwal berikutnya memublikasikan secara otomatis setelah video dan rincian yang cocok berada di Drive selama minimal dua jam. Draf yang masih diproses dilanjutkan pada jadwal berikutnya.

Staging awal memakai pos ronda dan rental PS bawaan. Periksa kesesuaian lokasi Diamond, serah terima kunci, dan suara petugas sebelum menyetujui master. Retensi tujuh hari di Drive belum diaktifkan.
