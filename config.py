import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DB_CONFIG = {
    # 127.0.0.1 (bukan "localhost") agar di macOS koneksi memakai TCP,
    # bukan unix socket, sehingga tidak kena error 1698.
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "kaskelas"),
    # Agar cocok untuk MySQL maupun MariaDB (XAMPP)
    "charset": "utf8mb4",
    "collation": "utf8mb4_general_ci",
}

SCHEMA_FILE = BASE_DIR / "sql" / "schema.sql"
DIR_QR_SISWA = BASE_DIR / "output" / "qr_siswa"
DIR_QR_TRANSAKSI = BASE_DIR / "output" / "qr_transaksi"
DIR_LAPORAN = BASE_DIR / "output" / "laporan"

for folder in (DIR_QR_SISWA, DIR_QR_TRANSAKSI, DIR_LAPORAN):
    folder.mkdir(parents=True, exist_ok=True)