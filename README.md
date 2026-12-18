# KasKelas TUI

Aplikasi manajemen kas kelas berbasis terminal (Text-based User Interface)
menggunakan Python dan MySQL.

## 1. Prasyarat

- Python 3.10 atau lebih baru
- MySQL atau MariaDB (contoh: XAMPP)
- Git
- Webcam (opsional, untuk scan QR)

## 2. Setup

1. Ambil proyek:
   ```
   git clone https://github.com/BanhAri01/DDP_KELOMPOK.git
   cd DDP_KELOMPOK
   ```
2. Buat dan aktifkan virtual environment (Windows PowerShell):
   ```
   python -m venv venv
   venv\Scripts\activate
   ```
   Jika muncul error "running scripts is disabled", jalankan:
   ```
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```
3. Pasang library:
   ```
   pip install -r requirements.txt
   ```

## 3. Konfigurasi `.env`

Salin file contoh, lalu isi sesuai MySQL di komputer Anda:

```
copy .env.example .env
```

Isi `.env`:

```
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=kaskelas
```

Pada XAMPP bawaan, user adalah `root` dan password dikosongkan.
File `.env` berisi kredensial, jangan di-commit ke Git.

## 4. Inisialisasi Database

1. Nyalakan MySQL (di XAMPP Control Panel, klik **Start** pada MySQL).
2. Buat database dan tabel dari `sql/schema.sql`:
   ```
   python -c "from kaskelas import db; db.init_db(); print('Database siap')"
   ```
   Perintah ini aman dijalankan berulang kali (data tidak dihapus).

## 5. Menjalankan Aplikasi

Pastikan MySQL menyala dan virtual environment aktif, lalu:

```
python main.py
```

Menu Audit Transaksi juga dapat dijalankan sendiri:

```
python -m kaskelas.audit_menu
```

Hasil ekspor laporan dan QR tersimpan di folder `output/`
(`output/laporan/`, `output/qr_siswa/`, `output/qr_transaksi/`).