# Face Recognition

Layanan pengenalan wajah berbasis FastAPI dan InsightFace (`buffalo_l`, ONNX Runtime). Setiap foto melewati quality gate, pemeriksaan liveness, lalu embedding dan pencocokan. Frame yang buruk berhenti di tahap paling awal, jadi komputasi mahal hanya berjalan untuk frame yang layak.

```
gambar -> deteksi + quality gate -> liveness -> embedding -> cosine similarity -> keputusan
              |                        |             |              |
          NO_FACE / LOW_QUALITY   SPOOF / INCONCLUSIVE        MATCH / NO_MATCH / AMBIGUOUS
```

Skor liveness dan skor similarity wajah adalah dua nilai terpisah di setiap hasil, sehingga threshold masing-masing bisa dicatat, di-debug, dan dikalibrasi sendiri-sendiri.

## Isi

- [Persyaratan](#persyaratan)
- [Instalasi](#instalasi)
- [Menjalankan API](#menjalankan-api)
- [Halaman uji di browser](#halaman-uji-di-browser)
- [CLI: gambar, folder, webcam](#cli-gambar-folder-webcam)
- [Hasil dan outcome](#hasil-dan-outcome)
- [Konfigurasi dan kalibrasi](#konfigurasi-dan-kalibrasi)
- [Liveness: cakupan dan batasan](#liveness-cakupan-dan-batasan)
- [Mengganti komponen](#mengganti-komponen)
- [Pengujian](#pengujian)
- [Struktur proyek](#struktur-proyek)
- [Produksi](#produksi)
- [Batasan yang diketahui](#batasan-yang-diketahui)

## Persyaratan

- Python 3.13 atau lebih baru. Python 3.15 masih beta dan belum punya wheel untuk `onnxruntime` dan `insightface`, jadi `requires-python` diset `>=3.13`. Naikkan setelah wheelnya rilis.
- [uv](https://docs.astral.sh/uv/)
- Akses internet pada langkah pertama untuk mengunduh bobot model (sekitar 280 MB `buffalo_l` dan 1,4 MB model liveness). Bobot tidak ikut di repositori.

## Instalasi

```bash
uv sync                                          # dependensi dan paket proyek
cp .env.example .env                             # lalu isi FACE_API_KEY (16+ karakter)
uv run python scripts/face_cli.py download-models
```

`download-models` mengunduh `buffalo_l` ke `~/.insightface/models/` dan model liveness ke `~/.insightface/addons/`. Unduhan liveness diverifikasi dengan SHA-256. Untuk lingkungan tanpa internet, salin kedua folder itu dari mesin lain dan arahkan `FACE_MODEL_ROOT` ke sana.

Uji bahwa semuanya terpasang:

```bash
uv run pytest -q                        # semua tes, termasuk 5 tes dengan model asli
uv run pytest -q -m "not integration"   # tanpa model, tanpa jaringan
```

### GPU

```bash
uv pip uninstall onnxruntime
uv pip install onnxruntime-gpu
# .env: FACE_DEVICE=cuda
```

Jika `FACE_DEVICE=cuda` tetapi CUDA tidak tersedia, aplikasi berhenti saat start dengan pesan jelas. Tidak ada fallback diam-diam ke CPU.

## Menjalankan API

```bash
uv run fastapi dev        # hot reload, http://127.0.0.1:8000/docs
uv run fastapi run        # tanpa reload
```

Semua route di bawah `/v1` memerlukan header `X-API-Key`. `/healthz` (liveness) dan `/readyz` (model dan penyimpanan siap) bersifat publik.

| Method | Path | Fungsi |
|---|---|---|
| `POST` | `/v1/identities` | Enroll satu atau beberapa foto (multi-shot). Form: `identityId`, `files` (berulang) |
| `GET` | `/v1/identities` | Daftar ID semua identitas terdaftar, terurut (`data.identityIds`). Embedding tidak pernah dikembalikan |
| `GET` | `/v1/identities/{id}` | Metadata identitas (jumlah shot) |
| `DELETE` | `/v1/identities/{id}` | Hapus identitas |
| `POST` | `/v1/identities/{id}/verify` | Verifikasi 1:1. Form: `file` |
| `POST` | `/v1/identify` | Identifikasi 1:N. Form: `file` |
| `POST` | `/v1/documents/read` | Baca foto KTP atau SIM (OCR) menjadi field. Form: `file`. Lihat [Baca KTP dan SIM](#baca-ktp-dan-sim) |
| `POST` | `/v1/documents/business-card` | Baca foto kartu nama berformat bebas. Form: `file`. Lihat [Baca kartu nama](#baca-kartu-nama) |
| `POST` | `/v1/documents/cv` | Ekstrak CV (PDF atau foto) menjadi data terstruktur lewat LLM. Form: `file`. Lihat [Ekstrak CV](#ekstrak-cv) |

```bash
K="X-API-Key: <FACE_API_KEY>"
curl -H "$K" -F identityId=alice -F files=@a1.jpg -F files=@a2.jpg -F files=@a3.jpg localhost:8000/v1/identities
curl -H "$K" -F file=@probe.jpg localhost:8000/v1/identities/alice/verify
curl -H "$K" -F file=@probe.jpg localhost:8000/v1/identify
```

Contoh respons `verify`:

```json
{
  "data": {
    "outcome": "MATCH",
    "accepted": true,
    "similarity": 0.62,
    "candidateId": "alice",
    "faceCount": 1,
    "quality": { "passed": true, "reasons": [], "faceSizePx": 212.4, "blurScore": 410.2,
                 "pose": { "pitch": -5.1, "yaw": 0.7, "roll": 3.5 } },
    "liveness": { "status": "REAL", "score": 0.89, "reason": null },
    "timingsMs": { "detection_quality": 157.3, "liveness": 5.5, "embedding": 142.9, "search": 0.1 }
  },
  "meta": { "requestId": "req_<uuidv7>", "timestamp": "2026-12-14T08:10:15Z" }
}
```

Aturan kontrak yang perlu diketahui klien:

- Hasil probe apa pun (termasuk `NO_FACE`, `LOW_QUALITY`, `SPOOF`) dikembalikan dengan status `200` dan field `data.outcome`. Status error HTTP dipakai untuk kegagalan permintaan: `401` tanpa API key, `404` identitas tidak ada, `409` identitas sudah ada, `413` unggahan terlalu besar, `422` input tidak valid.
- Klien bercabang pada `error.type` atau `error.code`, bukan pada teks `message`. Teks tersedia dalam bahasa Indonesia dan Inggris menurut header `Accept-Language`.
- `candidateId` hanya terisi saat `outcome` adalah `MATCH`. Identitas terdekat dari probe yang ditolak tidak diungkapkan ke pemanggil.
- Setiap respons, termasuk error, membawa `meta.requestId` (UUIDv7, sama dengan header `X-Request-Id` dan field `request_id` di log), `X-Robots-Tag: noindex, nofollow`, dan `Cache-Control: no-store`.
- Spesifikasi lengkap ada di [`openapi/internal.json`](openapi/internal.json). Perbarui dengan `uv run python -m app.delivery.http.openapi_export`. Tes gagal bila berkas itu tidak sinkron dengan kode.

## Halaman uji di browser

Buka `http://localhost:8000/demo` setelah API jalan. Halaman ini untuk mencoba tanpa menulis klien:

- Tidak perlu API key. Halaman memanggil `/demo/api/...`, yaitu router yang sama dengan `/v1` tanpa pemeriksaan key, jadi tidak ada rahasia di browser. Rute ini hanya ada saat `FACE_ENVIRONMENT` bukan `production`, tidak masuk `openapi/internal.json`, dan `/v1` tetap wajib memakai `X-API-Key`.
- Selama dev server bisa dijangkau dari jaringan, siapa pun di jaringan itu bisa mendaftar, mencari, dan menghapus identitas lewat `/demo/api`. Jangan buka dev server ke jaringan umum.
- Pilih tujuan: `Daftarkan wajah` (simpan wajah baru dengan ID), `Cari wajah` (cocokkan ke semua identitas), atau `Cocokkan wajah` (cocokkan ke satu ID).
- Ambil foto dari kamera (`Buka kamera`, ada oval panduan posisi wajah) atau `Pilih dari file` (JPEG, PNG, WebP).
- Mode cari dan cocokkan langsung memeriksa begitu foto diambil atau dipilih. Mode daftar mengumpulkan beberapa foto, lalu dikirim dengan `Daftarkan wajah`.
- Untuk cari dan cocokkan, `Kirim otomatis tiap 2 detik` mengirim frame kamera berulang.
- Kesalahan input (mis. ID tidak valid) muncul di bawah kolomnya. Hasil menampilkan keputusan, hal yang perlu diperbaiki bila kualitas kurang, kemiripan, dan keaslian. Waktu per tahap dan JSON mentah ada di `Detail teknis`.
- Tombol lanjutan muncul di hasil: `Daftarkan wajah ini` bila belum ada identitas dan `Coba cari wajah ini` setelah mendaftar.
- Panel `Identitas terdaftar` (di bawah form foto) menampilkan semua ID tersimpan. Setiap baris punya `Hapus` dengan konfirmasi. Daftar dimuat otomatis saat halaman dibuka, dan diperbarui setelah mendaftar atau menghapus.

Batasan:

- Kamera hanya bisa dibuka lewat `http://localhost` atau HTTPS. Di alamat lain, pakai `Pilih dari file`.
- API tidak mengembalikan bounding box, jadi pratinjau kamera tidak menggambar kotak di wajah.
- Halaman tidak dipasang saat `FACE_ENVIRONMENT=production`, dan tidak masuk `openapi/internal.json`.
- Halaman memakai CSP dengan nonce per permintaan. Semua koneksi hanya ke origin yang sama.

### Halaman uji ekstrak CV

Buka `http://localhost:8000/demo/cv`, pilih PDF atau foto CV. Tanpa API key (memanggil `POST /demo/api/documents/cv`), tetapi `FACE_LLM_API_KEY` di server harus terisi. Lihat [Ekstrak CV](#ekstrak-cv).

### Halaman uji baca KTP dan SIM

Buka `http://localhost:8000/demo/ocr`. **Tanpa API key**: halaman memanggil `POST /demo/api/documents/read` (aturan dan peringatan jaringan sama dengan halaman uji wajah di atas).

- `Pilih dari file` atau `Buka kamera` (kamera belakang bila ada). Hasil muncul otomatis setelah foto dipilih.
- Foto diperkecil di browser (sisi terpanjang 1600 px, JPEG) sebelum dikirim, jadi foto ponsel penuh tidak kena batas 2 MB. Orientasi EXIF diikuti.
- Hasil menampilkan jenis kartu, golongan SIM, dan semua field yang terbaca. `warnings` tampil sebagai kotak kuning berbahasa Indonesia. Gambar bukan KTP/SIM menampilkan pesan error dan saran foto ulang. JSON mentah ada di `Data mentah`.
- Foto tidak disimpan di server.

## CLI: gambar, folder, webcam

Semua mode memakai pipeline, konfigurasi, dan database yang sama dengan API.

```bash
# daftarkan identitas dari satu atau beberapa foto atau folder
uv run python scripts/face_cli.py enroll alice photos/alice/

# satu gambar: identifikasi 1:N, atau verifikasi 1:1 dengan --verify
uv run python scripts/face_cli.py image probe.jpg
uv run python scripts/face_cli.py image probe.jpg --verify alice

# folder: satu baris JSON per gambar, lalu ringkasan waktu per tahap (mean, p50, p95)
uv run python scripts/face_cli.py batch photos/probes/ --recursive --out results.jsonl

# webcam (indeks) atau berkas video
uv run python scripts/face_cli.py video 0 --display
uv run python scripts/face_cli.py video clip.mp4 --output annotated.mp4
```

Mode `video` menjaga kecepatan dengan tiga cara:

1. **Frame skipping.** Detektor hanya berjalan pada setiap frame ke-`FACE_RT_PROCESS_EVERY_N` (default 3). Di antaranya kotak terakhir dipakai ulang.
2. **Tracking ringan.** Wajah dianggap orang yang sama selama IoU kotaknya dengan kotak sebelumnya di atas `FACE_RT_TRACK_IOU`. Jika wajah hilang atau berpindah jauh, hasil lama dibuang.
3. **Sampling frame terbaik.** Dari `FACE_RT_BEST_OF` frame yang lolos quality gate (default 5), hanya yang terbaik (tajam, besar, frontal) diteruskan ke liveness, embedding, dan pencarian. Hasilnya ditahan selama `FACE_RT_HOLD_FRAMES` frame yang diproses, lalu diverifikasi ulang.

`--display` memerlukan OpenCV dengan GUI. Proyek memakai `opencv-python-headless`; untuk jendela, ganti dengan `uv pip uninstall opencv-python-headless && uv pip install opencv-python`. Tanpa GUI, pakai `--output`.

### Profiling

Setiap hasil membawa `timingsMs` dengan empat tahap: `detection_quality`, `liveness`, `embedding`, `search`. Log JSON `recognition` mencatat nilai yang sama. Contoh yang diukur di mesin pengembangan (CPU, gambar 512x512, `det_size=640`): deteksi dan kualitas 120 sampai 270 ms, liveness 5 sampai 12 ms, embedding 110 sampai 140 ms, pencarian kurang dari 1 ms. Angka ini berbeda per perangkat keras; ukur di mesin target dengan perintah `batch`.

## Hasil dan outcome

| Outcome | Arti | Tahap yang berhenti |
|---|---|---|
| `NO_FACE` | Detektor tidak menemukan wajah | deteksi |
| `LOW_QUALITY` | Wajah ditolak quality gate. Alasan ada di `quality.reasons` | quality gate |
| `SPOOF` | Liveness menilai bukan wajah asli | liveness |
| `LIVENESS_INCONCLUSIVE` | Skor liveness di zona abu-abu | liveness |
| `MATCH` | Similarity di atas threshold dan zona abu-abu | pencarian |
| `NO_MATCH` | Similarity di bawah threshold dan zona abu-abu | pencarian |
| `AMBIGUOUS` | Skor di zona abu-abu sekitar threshold, atau dua kandidat identify terlalu dekat | pencarian |

Alasan `quality.reasons`: `LOW_DETECTION_SCORE`, `FACE_TOO_SMALL`, `TOO_BLURRY`, `POSE_TOO_EXTREME`. Pemeriksaan murah (skor, ukuran, pose) berjalan lebih dulu. Estimasi blur (variansi Laplacian pada crop 112x112) hanya dihitung bila ketiganya lolos, dan `blurScore` bernilai `null` bila tahap itu dilewati. Pose memakai landmark 3D `buffalo_l`. Bila model tidak memberi pose, pemeriksaan pose dilewati.

Liveness tidak pernah diam-diam dianggap lolos: bila dimatikan (`FACE_LIVENESS_ENABLED=false`), statusnya `SKIPPED` dan tercatat begitu di hasil.

## Konfigurasi dan kalibrasi

Semua nilai ada di [`.env.example`](.env.example) dengan penjelasan. Default adalah titik awal, bukan nilai yang sudah dikalibrasi untuk kamera dan populasi Anda.

**Threshold similarity (`FACE_MATCH_THRESHOLD`, default 0.40).** Untuk embedding ArcFace, rentang yang lazim dipakai adalah 0,3 sampai 0,5. Kalibrasi dengan data sendiri:

1. Kumpulkan foto beberapa orang, minimal beberapa foto per orang, dari kamera yang akan dipakai.
2. Enroll satu foto per orang, lalu jalankan `batch --verify <id>` dengan foto orang yang sama (pasangan genuine) dan foto orang lain (pasangan impostor).
3. Bandingkan sebaran `similarity` kedua kelompok dari `--out results.jsonl`. Pilih threshold yang memberi tingkat false accept yang bisa Anda terima, lalu atur `FACE_UNCERTAIN_BAND` selebar daerah tumpang tindih yang ingin Anda tandai `AMBIGUOUS`.

**Threshold liveness.** `FACE_LIVENESS_REAL_THRESHOLD` (default 0,8) dan `FACE_LIVENESS_SPOOF_THRESHOLD` (default 0,5). Skor di antara keduanya menghasilkan `LIVENESS_INCONCLUSIVE`. Kalibrasi dengan foto asli dan foto serangan dari kamera Anda:

```bash
uv run python scripts/face_cli.py calibrate-liveness --real data/real/ --spoof data/spoof/
```

Perintah ini mencetak median skor, tabel tingkat penerimaan per threshold, dan saran nilai (threshold terendah yang meloloskan paling banyak 1% spoof, dan threshold tertinggi yang menolak paling banyak 1% wajah asli). Foto tanpa wajah atau yang gagal quality gate dilewati dan dihitung di `skipped`.

**Quality gate.** `FACE_MIN_FACE_PX`, `FACE_MIN_BLUR`, `FACE_MAX_YAW/PITCH/ROLL`. Nilai `blurScore` dari hasil `image` atau `batch` pada foto yang Anda anggap tajam dan buram membantu menentukan `FACE_MIN_BLUR`.

## Liveness: cakupan dan batasan

Implementasi bawaan memakai model liveness resmi InsightFace (`liveness.onnx`): klasifikasi pasif satu frame pada crop wajah 80x80 yang disejajarkan. Ini membantu terhadap serangan sederhana seperti foto cetak atau layar. Ini bukan jaminan:

- Satu frame pasif tidak menahan serangan canggih (topeng 3D, deepfake yang diinjeksi langsung ke aliran kamera).
- Akurasi bergantung pada kamera dan pencahayaan. Kalibrasi dengan data sendiri sebelum dipakai untuk keputusan yang berisiko, dan pertimbangkan liveness aktif (tantangan berkedip atau menoleh) bila risikonya tinggi.
- Saya tidak mengukur akurasi model terhadap dataset serangan. Satu-satunya uji dengan model asli di repositori ini adalah foto wajah asli yang diterima sebagai `REAL`.

## Mengganti komponen

Semua batas ada di [`src/app/application/ports.py`](src/app/application/ports.py) sebagai `typing.Protocol`.

- **Liveness:** implementasikan `LivenessChecker.check(image, face) -> LivenessResult` dan berikan ke `FacePipeline` di [`src/app/wiring.py`](src/app/wiring.py). Logika pencocokan tidak berubah.
- **Penyimpanan:** implementasikan `EmbeddingRepository` (`get`, `add`, `delete`, `snapshot`). Untuk PostgreSQL dengan `pgvector`, `add` menjadi `INSERT` dengan unique constraint pada id (petakan `23505` ke `IdentityAlreadyExists`), dan `identify` sebaiknya memakai operator jarak `pgvector` (`<=>`) dengan indeks HNSW alih-alih `snapshot()`. Tambahkan method pencarian ke port saat adapter itu dibuat.
- **Detektor atau embedder:** `FaceDetector` dan `FaceEmbedder`. Adapter InsightFace ada di [`insightface_engine.py`](src/app/infrastructure/insightface_engine.py).

Embedding disimpan sebagai satu vektor float32 ter-normalisasi L2 per identitas: rata-rata dari embedding tiap shot yang sudah dinormalisasi, dinormalisasi ulang. Cosine similarity adalah dot product dari dua vektor ternormalisasi.

## Pengujian

```bash
uv run pytest -q                       # semua tes
uv run pytest -q -m "not integration"  # tanpa model asli
uv run ruff check . && uv run ruff format --check .
uv run mypy                            # strict
uv run lint-imports                    # kontrak lapisan arsitektur
uv run pip-audit
```

Tes mencakup normalisasi vektor, rata-rata multi-shot, cosine similarity, threshold dan zona abu-abu, quality gate (kecil, buram, pose, skor deteksi), pipeline dengan fake port (tahap berhenti lebih awal, waktu per tahap), enroll/verify/identify, sesi real-time (skip frame, frame terbaik, tracking), repositori SQLite, validasi unggahan (SVG, format palsu, batas ukuran), serta kontrak HTTP (envelope, header, auth, 401/404/409/413/422/500, spesifikasi OpenAPI). Lima tes `integration` menjalankan model asli pada foto contoh dari `scikit-image`.

## Struktur proyek

```
src/app/
  domain/          entitas, error, matematika embedding, keputusan match (tanpa framework)
  application/     port (Protocol), quality gate, pipeline, use case, sesi real-time
  infrastructure/  settings, adapter InsightFace, repositori SQLite, decode gambar, logging
  delivery/http/   router, envelope, error handler, middleware ASGI, auth
  wiring.py        perakitan adapter konkret (dipakai API dan CLI)
  main.py          create_app() dan lifespan
scripts/face_cli.py  CLI: enroll, image, batch, video, calibrate-liveness, download-models
tests/             mencerminkan src/app
openapi/           spesifikasi yang di-commit
standards/         panduan teknik proyek
```

Aturan ketergantungan dijaga `import-linter`: `domain` dan `application` tidak mengimpor `fastapi`, `pydantic`, dan sejenisnya.

## Produksi

- **Docker:** `docker build --target server -t face-recognition .` lalu jalankan dengan `-e FACE_API_KEY=...` dan volume untuk `/models` dan `/data`. Dev: `docker compose up --build`. Berkas Docker belum saya build di lingkungan ini (Docker tidak terpasang), jadi uji `docker compose up` sebelum dipakai.
- Set `FACE_ENVIRONMENT=production` untuk mematikan `/docs` dan `/openapi.json`, dan isi `FACE_ALLOWED_HOSTS` dengan hostname sebenarnya.
- **Auth** saat ini satu API key statis (`X-API-Key`, dibandingkan dengan `secrets.compare_digest`). Untuk banyak klien atau tenant, ganti dengan token per klien.
- **Rate limiting** belum ada di aplikasi. Pasang di reverse proxy, atau tambahkan `slowapi` dengan backend Redis bila ada lebih dari satu replika.
- **Data biometrik** bersifat sensitif. Embedding disimpan tanpa enkripsi di SQLite. Enkripsi disk atau kolom, batasi akses ke berkas database, dan periksa kewajiban hukum yang berlaku (misalnya UU PDP) sebelum menyimpan data wajah.
- Inferensi berjalan di thread pool dengan batas `FACE_MAX_CONCURRENT_INFERENCE` agar event loop tetap bebas. Satu proses per container, skala dengan replika. Setiap replika memuat model sendiri, jadi ukur memori di mesin target.
- SQLite cocok untuk satu replika dan galeri sampai puluhan ribu identitas. Lebih dari itu, pindah ke adapter `pgvector`.

## Baca KTP dan SIM

`POST /v1/documents/read` membaca foto KTP atau SIM (golongan apa pun, mis. A dan C) dan mengembalikan field terstruktur: `kind` (`KTP`/`SIM`), `licenseClass`, `nik`, `name`, `placeOfBirth`, `birthDate`, `sex`, `bloodType`, `address`, `rtRw`, `village`, `district`, `religion`, `maritalStatus`, `occupation`, `nationality`, `issuer`, `validUntil`, `lifetime`, dan `warnings`.

```bash
curl -H "$K" -F file=@ktp.jpeg localhost:8000/v1/documents/read
```

**Tidak ada training.** Teks dibaca model OCR pretrained (PP-OCR lewat RapidOCR, ONNX, ikut terpasang di wheel; tidak ada unduhan saat runtime). Yang kami tulis hanya parser per jenis kartu: label dicocokkan longgar, nilai KTP diambil dari baris yang sama, nilai SIM dari kolom di bawah labelnya. Tiga foto di `data/` (satu KTP, satu SIM A, satu SIM C, orang yang sama) terlalu sedikit untuk melatih model. Foto itu dipakai sebagai tes integrasi (`tests/integration/test_real_ocr.py`, dilewati bila `data/` tidak ada). Tes unit memakai kartu sintetis.

Pemeriksaan silang: NIK divalidasi struktur (kode provinsi, tanggal lahir, +40 hari untuk perempuan, salah baca OCR seperti `O`→`0` diperbaiki) lalu dibandingkan dengan tanggal lahir dan jenis kelamin yang tercetak. Ketidakcocokan muncul di `warnings` (`nik_birth_date_mismatch`, `nik_sex_mismatch`, `nik_not_found`, `name_not_found`), bukan ditebak diam-diam. Gambar yang bukan KTP/SIM dijawab `422 UNRECOGNIZED_DOCUMENT`.

Batasan:

- Spasi antar kata di KTP sering hilang oleh OCR (`M.FADILMARTIAS`, `TANGKERANGTENGAH`). Agama, status perkawinan, kewarganegaraan, dan beberapa pekerjaan umum dipulihkan dari daftar tertutup; nama dan alamat tidak.
- Akurasi pada kartu lain belum terukur. Uji baru mencakup tiga foto itu. Untuk angka akurasi, kumpulkan foto berlabel dari banyak orang.
- Foto penuh dari ponsel biasanya di atas batas bawaan 2 MB. Naikkan `FACE_MAX_IMAGE_BYTES` (dan `FACE_MAX_IMAGE_PIXELS` bila perlu).
- Kartu yang sangat miring, silau, atau terpotong tidak diluruskan. Parser menganggap kartu kira-kira tegak.
- Hasil OCR berisi data pribadi: jangan dicatat di log atau disimpan tanpa dasar hukum yang jelas (UU PDP).

## Ekstrak CV

`POST /v1/documents/cv` menerima CV berupa PDF (harus punya lapisan teks) atau satu foto (JPEG, PNG, WebP; dibaca dengan OCR dulu). Teksnya dikirim ke LLM lewat API OpenAI-compatible, lalu hasilnya divalidasi ke bentuk tetap. Batas ukuran `FACE_MAX_CV_BYTES` (5 MiB).

```bash
curl -H "$K" -F file=@cv.pdf localhost:8000/v1/documents/cv
```

`data`: `fullName`, `title`, `email`, `phone` (angka dengan kode negara, tanpa `+`: `628123456789`), `location`, `summary`, `socialMedia` (objek `{"github": "lala"}`; kunci hanya `github`, `instagram`, `facebook`, `x`, `tiktok`, `linkedin`), `websites`, `skills` (`hardSkills`, `softSkills`), `experience[]` (`company`, `title`, `startDate`, `endDate`, `currentlyWorking`, `description`), `education[]` (`institution`, `major`, `degree`, `gpa`, `gpaScale`, `honor`, `startDate`, `endDate`), `languages`, `certifications`. Tanggal `YYYY-MM` (atau `YYYY`); `endDate` kosong saat masih bekerja.

- Aktif bila `FACE_LLM_API_KEY` diisi. Tanpa itu endpoint menjawab 503 `NOT_READY`. Atur endpoint dan model dengan `FACE_LLM_BASE_URL` dan `FACE_LLM_MODEL`.
- **Teks CV (data pribadi) dikirim ke layanan LLM tersebut.** Pastikan penyedianya boleh menerima data itu (UU PDP). Teks CV tidak dicatat di log.
- Hasil LLM itu best effort: field yang tidak ada di CV `null`, `""` atau `[]`. Nomor telepon dan username sosmed dirapikan oleh kode, bukan LLM.
- PDF hasil scan (tanpa lapisan teks) ditolak 422; kirim sebagai foto.
- Kegagalan layanan LLM atau jawaban yang bukan JSON sesuai bentuk menjadi 502 `EXTRACTION_FAILED`.

## Baca kartu nama

`POST /v1/documents/business-card` membaca kartu nama dengan susunan apa pun. Hasil: `name`, `title`, `company`, `brand`, `phones` (dinormalkan ke `+62...`), `emails`, `websites`, `address`, `other`, `warnings`.

```bash
curl -H "$K" -F file=@kartu-nama.jpeg localhost:8000/v1/documents/business-card
```

Tidak ada template tetap, jadi ini heuristik di atas teks OCR yang sama:

- **Pasti (pola):** email, telepon, dan situs dicari dengan pola. Spasi di sekitar `@` yang salah baca diperbaiki. Nomor yang diawali `Fax`/`F:` tidak dihitung telepon. Nomor tanpa kode negara dianggap Indonesia (`08...` menjadi `+628...`).
- **Alamat:** blok baris yang memuat kata kunci alamat (Jl., No., RT, Kec., Kab., Ruko, Street, Floor, dan sejenisnya), ditambah baris sesudahnya bila memuat kode pos.
- **Perusahaan:** baris berawalan `PT`/`CV`/`UD`/`PD` atau berakhiran `Tbk`/`Inc`/`Ltd` dan sejenisnya.
- **Jabatan:** baris yang memuat kata jabatan umum (CEO, Manager, Director, Direktur, Sales, dan sejenisnya).
- **Nama:** baris 2 sampai 4 kata alfabet dengan huruf terbesar. Bila ukurannya imbang, baris yang kata-katanya cocok dengan bagian depan email menang.
- **Merek:** teks yang tidak diklaim siapa pun dan berada di atas nama, biasanya tulisan di logo. Logo berupa gambar tidak terbaca OCR. Di kartu contoh, logo `dji` hilang dan hanya `AGRICULTURE` yang terbaca.
- **Sisanya** dikembalikan apa adanya di `other`, tidak dibuang dan tidak ditebak.

Endpoint ini selalu `200`. Data dasar yang tidak ditemukan muncul di `warnings` (`name_not_found`, `phone_not_found`, `email_not_found`). Batasan:

- Perusahaan tanpa awalan atau akhiran badan usaha, atau jabatan yang tidak ada di daftar kata, jatuh ke `other`.
- Kartu dua bahasa atau dua sisi, dan nama satu kata, belum ditangani. Satu foto dianggap satu sisi.
- Akurasi pada kartu lain belum terukur: uji baru satu kartu asli plus kartu sintetis. Bila layout kartumu sering gagal, kirim contohnya supaya aturannya disesuaikan. Untuk layout yang sangat beragam, ekstraksi dengan LLM lebih tahan banting, tetapi mengirim data kontak ke layanan luar dan perlu dipertimbangkan terpisah.

Halaman `/demo/ocr` punya pilihan `Kartu nama`.

## Batasan yang diketahui

- Enroll tidak memeriksa apakah wajah yang sama sudah terdaftar di bawah id lain.
- Identitas global (satu tenant). Tidak ada pemisahan data per pemilik.
- Tidak ada antrean (Taskiq) atau metrik Prometheus. Waktu per tahap ada di respons dan log.
- Hasil liveness dan threshold default belum divalidasi terhadap dataset serangan. Lihat [Liveness](#liveness-cakupan-dan-batasan).
