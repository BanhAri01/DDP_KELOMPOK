# KasKelas TUI

KasKelas TUI adalah aplikasi pencatatan kas kelas berbasis terminal
(Text-based User Interface) yang dibuat dengan **Python**, **MySQL**, dan
**QR Code**. Bendahara dapat mencatat iuran dan pengeluaran, memindai QR siswa
atau QR bukti transaksi dengan webcam, mengaudit transaksi, dan mengekspor
laporan ke CSV dan TXT.

## Fitur Utama

Setelah aplikasi dijalankan, layar utama (**Dashboard**) menampilkan saldo kas
real-time, jumlah siswa, tarif iuran, dan 10 transaksi terbaru. Dari sana
tersedia 6 menu:

| Menu | Nama | Fungsi |
| --- | --- | --- |
| 1 | Manajemen Anggota | Lihat, tambah, ubah, aktif/nonaktifkan siswa; buat QR ID siswa (satuan dan massal) |
| 2 | Catat Pemasukan | Identifikasi siswa lewat scan QR atau input manual (NIS / kode QR), lalu buat QR bukti transaksi |
| 3 | Catat Pengeluaran | Catat pengeluaran kas beserta kategori dan catatan |
| 4 | Audit Transaksi | Cari transaksi (scan QR / kode TRX), lihat detail, batalkan, atau koreksi dengan catatan audit; cetak QR bukti. Data tidak pernah dihapus |
| 5 | Rekap Periode & Ekspor | Rekap per periode (Sudah Bayar, Kurang Bayar, Belum Bayar) dan ekspor ke CSV/TXT |
| 6 | Pengaturan Tarif Iuran | Atur tarif iuran per periode sebagai acuan status pembayaran |

Jika webcam tidak tersedia, semua fitur scan otomatis beralih ke input manual.

## Kebutuhan Sistem

- Python 3.9 atau lebih baru
- MySQL atau MariaDB (contoh: XAMPP)
- Git
- Webcam (opsional, tersedia input manual sebagai cadangan)

## Struktur Folder

```
DDP_KELOMPOK/
├── main.py             # Titik masuk aplikasi (python main.py, --init-db)
├── config.py           # Konfigurasi database dari .env dan folder output
├── requirements.txt    # Daftar library Python
├── .env.example        # Contoh file konfigurasi
├── sql/
│   └── schema.sql      # Skema tabel database
├── kaskelas/
│   ├── db.py           # Akses data MySQL (anggota, transaksi, saldo, rekap, tarif)
│   ├── qr_utils.py     # Pembuatan QR dan scan QR via webcam
│   ├── tui.py          # Tampilan terminal (Dashboard dan menu utama)
│   ├── audit_menu.py   # Menu Audit Transaksi (cari, detail, batal, koreksi)
│   └── exporter.py     # Ekspor laporan ke CSV dan TXT
├── tests/              # Pengujian otomatis
└── output/             # Dibuat otomatis: qr_siswa/, qr_transaksi/, laporan/
```

## Cara Install dan Menjalankan

1. Ambil proyek:
   ```
   git clone https://github.com/BanhAri01/DDP_KELOMPOK.git
   cd DDP_KELOMPOK
   ```
2. Buat dan aktifkan virtual environment, lalu pasang library.

   Windows (PowerShell):
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
   Jika muncul error "running scripts is disabled", jalankan sekali:
   ```
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```
   macOS / Linux:
   ```
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. Salin `.env.example` menjadi `.env`, lalu isi dengan kredensial MySQL Anda.

   Windows: `copy .env.example .env`
   macOS / Linux: `cp .env.example .env`

   Contoh isi `.env`:
   ```
   DB_HOST=127.0.0.1
   DB_PORT=3306
   DB_USER=root
   DB_PASSWORD=
   DB_NAME=kaskelas
   ```
   Catatan:
   - Pada XAMPP bawaan, user `root` dengan password kosong.
   - Di macOS, gunakan `DB_HOST=127.0.0.1` (bukan `localhost`) jika muncul
     error Access Denied.
   - File `.env` berisi kredensial, jangan di-commit ke Git.
4. Nyalakan MySQL (di XAMPP Control Panel, klik **Start** pada MySQL), lalu
   inisialisasi database dan tabel:
   ```
   python main.py --init-db
   ```
   Perintah ini aman dijalankan berulang kali, data tidak dihapus.
5. Jalankan aplikasi:
   ```
   python main.py
   ```

## Cara Menjalankan Pengujian

Jalankan dari folder utama proyek, dengan virtual environment aktif:

```
python -m tests.test_db
python -m unittest tests.test_qr_utils tests.test_tui -v
```

- `tests.test_db` membutuhkan MySQL yang menyala. Pengujian memakai database
  terpisah bernama `kaskelas_test`, sehingga data asli tidak tersentuh.
- `tests.test_qr_utils` dan `tests.test_tui` tidak membutuhkan MySQL maupun
  webcam.

## Anggota Kelompok dan Pembagian Tugas

| Anggota | Peran | Modul |
| --- | --- | --- |
| Satria (I Made Satria Wintara) | Teman 1 - Database | `kaskelas/db.py`, `sql/schema.sql`, `config.py`, `tests/test_db.py` |
| Ari (I Dewa Made Ari Santika) | Teman 2 - QR Code | `kaskelas/qr_utils.py`, `tests/test_qr_utils.py` |
| Kevin (I Putu Kevin Rudiantara) | Teman 3 - Tampilan TUI | `kaskelas/tui.py`, `main.py`, `tests/test_tui.py` |
| Denis (I Kadek Denis Dwi Andika) | Teman 4 - Audit, Rekap, Ekspor, QA | `kaskelas/audit_menu.py`, `kaskelas/exporter.py`, pengujian end-to-end, `README.md` |