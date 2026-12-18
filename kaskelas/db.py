"""Akses data KasKelas. Semua nilai dikirim lewat parameter %s."""
import re
import secrets
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import mysql.connector

from config import DB_CONFIG, SCHEMA_FILE


def init_db():
    nama = DB_CONFIG["database"]
    # Nama database tidak bisa memakai %s, jadi divalidasi dulu
    if not re.fullmatch(r"\w+", nama):
        raise ValueError("DB_NAME hanya boleh huruf, angka, dan _")
    server = {k: v for k, v in DB_CONFIG.items() if k != "database"}
    conn = mysql.connector.connect(**server)
    try:
        cur = conn.cursor()
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{nama}` CHARACTER SET utf8mb4")
        cur.execute(f"USE `{nama}`")
        for sql in SCHEMA_FILE.read_text(encoding="utf-8").split(";"):
            if sql.strip():
                cur.execute(sql)
        conn.commit()
    finally:
        conn.close()


@contextmanager
def get_cursor():
    """Commit bila sukses, rollback bila gagal."""
    conn = mysql.connector.connect(**DB_CONFIG)
    try:
        cur = conn.cursor(dictionary=True)
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------- Validasi ----------
def _teks(nilai, label, maks):
    nilai = (nilai or "").strip()
    if not nilai:
        raise ValueError(f"{label} wajib diisi")
    if len(nilai) > maks:
        raise ValueError(f"{label} maksimal {maks} karakter")
    return nilai


def _nominal(nilai):
    try:
        angka = Decimal(str(nilai)).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError("Nominal harus berupa angka") from None
    if not angka.is_finite() or not 0 < angka <= Decimal("9999999999.99"):
        raise ValueError("Nominal harus lebih dari 0 dan tidak terlalu besar")
    return angka


def _tanggal(nilai):
    if not nilai:
        return date.today()
    if isinstance(nilai, date):
        return nilai
    return date.fromisoformat(nilai)  # ValueError bila bukan YYYY-MM-DD


# ---------- Anggota ----------
def saran_kode_qr():
    with get_cursor() as cur:
        cur.execute("SELECT kode_qr FROM anggota WHERE kode_qr LIKE %s", ("SISWA-%",))
        nomor = [int(r["kode_qr"][6:]) for r in cur.fetchall()
                 if r["kode_qr"][6:].isdigit()]
    return f"SISWA-{max(nomor, default=0) + 1:03d}"


def tambah_anggota(nis, nama, kode_qr=None):
    data = (_teks(kode_qr or saran_kode_qr(), "Kode QR", 32),
            _teks(nis, "NIS", 32), _teks(nama, "Nama", 120))
    with get_cursor() as cur:
        cur.execute("INSERT INTO anggota (kode_qr, nis, nama) VALUES (%s, %s, %s)", data)
        return cur.lastrowid


def _pastikan_anggota(cur, anggota_id):
    cur.execute("SELECT * FROM anggota WHERE id = %s", (anggota_id,))
    anggota = cur.fetchone()
    if not anggota:
        raise ValueError("Anggota tidak ditemukan")
    return anggota


def update_anggota(anggota_id, nis, nama):
    nis, nama = _teks(nis, "NIS", 32), _teks(nama, "Nama", 120)
    with get_cursor() as cur:
        _pastikan_anggota(cur, anggota_id)
        cur.execute("UPDATE anggota SET nis = %s, nama = %s WHERE id = %s",
                    (nis, nama, anggota_id))


def set_status_anggota(anggota_id, aktif):
    with get_cursor() as cur:
        _pastikan_anggota(cur, anggota_id)
        cur.execute("UPDATE anggota SET aktif = %s WHERE id = %s",
                    (int(bool(aktif)), anggota_id))


def list_anggota(hanya_aktif=False):
    with get_cursor() as cur:
        cur.execute("SELECT * FROM anggota WHERE aktif >= %s ORDER BY nama",
                    (1 if hanya_aktif else 0,))
        return cur.fetchall()


def cari_anggota(nis_atau_kode):
    kunci = nis_atau_kode.strip()
    with get_cursor() as cur:
        # Kode QR diprioritaskan bila kebetulan sama dengan NIS siswa lain
        cur.execute("SELECT * FROM anggota WHERE kode_qr = %s OR nis = %s "
                    "ORDER BY (kode_qr = %s) DESC LIMIT 1", (kunci, kunci, kunci))
        return cur.fetchone()


def riwayat_anggota(anggota_id, limit=5):
    with get_cursor() as cur:
        cur.execute("SELECT * FROM transaksi_kas WHERE anggota_id = %s "
                    "ORDER BY tanggal DESC, id DESC LIMIT %s", (anggota_id, limit))
        return cur.fetchall()


# ---------- Transaksi ----------
def _simpan(anggota_id, tipe, nominal, tanggal, keterangan):
    for _ in range(5):
        kode = f"TRX-{tanggal:%Y%m%d}-{secrets.token_hex(2).upper()}"
        try:
            with get_cursor() as cur:
                cur.execute(
                    "INSERT INTO transaksi_kas "
                    "(kode_trx, anggota_id, tipe, nominal, tanggal, keterangan) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (kode, anggota_id, tipe, nominal, tanggal, keterangan))
            return kode
        except mysql.connector.IntegrityError as e:
            if e.errno != 1062:  # 1062 = kode kembar, coba lagi
                raise
    raise RuntimeError("Gagal membuat kode transaksi unik")


def tambah_pemasukan(anggota_id, nominal, tanggal=None, periode=""):
    with get_cursor() as cur:
        if not _pastikan_anggota(cur, anggota_id)["aktif"]:
            raise ValueError("Siswa nonaktif tidak bisa membayar")
    return _simpan(anggota_id, "pemasukan", _nominal(nominal), _tanggal(tanggal),
                   _teks(periode, "Periode", 255))


def tambah_pengeluaran(nominal, tanggal=None, kategori="", catatan=""):
    kategori = _teks(kategori, "Kategori", 50)
    keterangan = _teks(f"[{kategori}] {(catatan or '').strip()}", "Keterangan", 255)
    return _simpan(None, "pengeluaran", _nominal(nominal), _tanggal(tanggal), keterangan)


SQL_TRANSAKSI = ("SELECT t.*, a.nama, a.nis FROM transaksi_kas t "
                 "LEFT JOIN anggota a ON a.id = t.anggota_id ")


def list_transaksi(limit=None):
    sql, param = SQL_TRANSAKSI + "ORDER BY t.tanggal DESC, t.id DESC", ()
    if limit is not None:
        sql, param = sql + " LIMIT %s", (int(limit),)
    with get_cursor() as cur:
        cur.execute(sql, param)
        return cur.fetchall()


def cari_transaksi(kode_trx):
    with get_cursor() as cur:
        cur.execute(SQL_TRANSAKSI + "WHERE t.kode_trx = %s", (kode_trx.strip(),))
        return cur.fetchone()


def _kunci_transaksi_valid(cur, kode_trx):
    cur.execute("SELECT * FROM transaksi_kas WHERE kode_trx = %s FOR UPDATE",
                (kode_trx,))
    trx = cur.fetchone()
    if not trx:
        raise ValueError("Transaksi tidak ditemukan")
    if trx["status"] != "valid":
        raise ValueError("Transaksi sudah dibatalkan")
    return trx


def _audit(baru, lama):
    gabung = f"[{datetime.now():%Y-%m-%d %H:%M}] {baru}"
    if lama:
        gabung += f" | {lama}"
    return gabung[:255]  # catatan terbaru ada di depan


def batalkan_transaksi(kode_trx, alasan):
    alasan = _teks(alasan, "Alasan", 150)
    with get_cursor() as cur:
        trx = _kunci_transaksi_valid(cur, kode_trx)
        cur.execute("UPDATE transaksi_kas SET status = %s, catatan_audit = %s "
                    "WHERE id = %s",
                    ("dibatalkan", _audit(f"Batal: {alasan}", trx["catatan_audit"]),
                     trx["id"]))


def koreksi_transaksi(kode_trx, nominal, keterangan, alasan):
    nominal = _nominal(nominal)
    keterangan = _teks(keterangan, "Keterangan", 255)
    alasan = _teks(alasan, "Alasan", 150)
    with get_cursor() as cur:
        trx = _kunci_transaksi_valid(cur, kode_trx)
        catatan = (f"Koreksi: {alasan} (lama: {trx['nominal']}, "
                   f"{trx['keterangan']})")
        cur.execute("UPDATE transaksi_kas SET nominal = %s, keterangan = %s, "
                    "catatan_audit = %s WHERE id = %s",
                    (nominal, keterangan, _audit(catatan, trx["catatan_audit"]),
                     trx["id"]))


# ---------- Saldo dan rekap ----------
def get_ringkasan_saldo():
    with get_cursor() as cur:
        cur.execute(
            "SELECT COALESCE(SUM(CASE WHEN tipe = %s THEN nominal END), 0) AS pemasukan, "
            "COALESCE(SUM(CASE WHEN tipe = %s THEN nominal END), 0) AS pengeluaran "
            "FROM transaksi_kas WHERE status = %s",
            ("pemasukan", "pengeluaran", "valid"))
        hasil = cur.fetchone()
    hasil["saldo"] = hasil["pemasukan"] - hasil["pengeluaran"]
    return hasil


def list_periode():
    """Periode terbaru ada di urutan pertama."""
    with get_cursor() as cur:
        cur.execute("SELECT keterangan FROM transaksi_kas "
                    "WHERE tipe = %s AND status = %s GROUP BY keterangan "
                    "ORDER BY MAX(tanggal) DESC, MAX(id) DESC",
                    ("pemasukan", "valid"))
        return [r["keterangan"] for r in cur.fetchall()]


TARIF_IURAN = "tarif_iuran"


def get_tarif_iuran():
    """Tarif iuran per periode (Decimal), atau None bila belum diatur."""
    with get_cursor() as cur:
        cur.execute("SELECT nilai FROM pengaturan_kas WHERE nama = %s",
                    (TARIF_IURAN,))
        baris = cur.fetchone()
    return baris["nilai"] if baris else None


def set_tarif_iuran(nominal):
    nominal = _nominal(nominal)
    with get_cursor() as cur:
        cur.execute("INSERT INTO pengaturan_kas (nama, nilai) VALUES (%s, %s) "
                    "ON DUPLICATE KEY UPDATE nilai = VALUES(nilai)",
                    (TARIF_IURAN, nominal))


def get_rekap_periode(periode):
    """Status tiap siswa aktif pada satu periode.

    Bila tarif iuran belum diatur: sudah bayar = ada pembayaran valid.
    Bila tarif diatur: total >= tarif = sudah bayar, 0 < total < tarif =
    kurang bayar, tanpa pembayaran = belum bayar. Status ini dihitung,
    tidak disimpan di tabel.
    """
    tarif = get_tarif_iuran()
    with get_cursor() as cur:
        cur.execute(
            "SELECT a.id, a.nis, a.nama, SUM(t.nominal) AS total "
            "FROM anggota a LEFT JOIN transaksi_kas t ON t.anggota_id = a.id "
            "AND t.tipe = %s AND t.status = %s AND t.keterangan = %s "
            "WHERE a.aktif = %s GROUP BY a.id, a.nis, a.nama ORDER BY a.nama",
            ("pemasukan", "valid", periode, 1))
        siswa = cur.fetchall()
    sudah, kurang, belum = [], [], []
    for s in siswa:
        if s["total"] is None:
            belum.append(s)
        elif tarif is not None and s["total"] < tarif:
            s["kekurangan"] = tarif - s["total"]
            kurang.append(s)
        else:
            sudah.append(s)
    return {"tarif": tarif, "sudah_bayar": sudah,
            "kurang_bayar": kurang, "belum_bayar": belum}
