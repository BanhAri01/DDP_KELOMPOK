"""Uji bagian database. Memakai database terpisah: kaskelas_test."""
import os

os.environ["DB_NAME"] = "kaskelas_test"  # harus sebelum import config

import mysql.connector

from kaskelas import db


def harus_gagal(jenis, fungsi, *args):
    try:
        fungsi(*args)
    except jenis:
        return
    raise AssertionError(f"{fungsi.__name__} seharusnya gagal")


db.init_db()
db.init_db()
with db.get_cursor() as cur:  # kosongkan data uji
    cur.execute("DELETE FROM transaksi_kas")
    cur.execute("DELETE FROM anggota")

siswa = db.tambah_anggota("001", "Ma'ruf")
assert db.cari_anggota("001")["nama"] == "Ma'ruf"
assert db.cari_anggota("SISWA-001")["id"] == siswa
assert db.saran_kode_qr() == "SISWA-002"
harus_gagal(mysql.connector.IntegrityError, db.tambah_anggota, "001", "Kembar")

masuk = db.tambah_pemasukan(siswa, 10000, "2026-12-11", "Minggu ke-1")
db.tambah_pengeluaran(3000, None, "ATK", "beli 'spidol'")
assert db.get_ringkasan_saldo()["saldo"] == 7000
assert len(db.riwayat_anggota(siswa)) == 1
assert len(db.list_transaksi(10)) == 2
assert db.list_periode() == ["Minggu ke-1"]

db.koreksi_transaksi(masuk, 15000, "Minggu ke-1", "salah nominal")
assert db.get_ringkasan_saldo()["saldo"] == 12000
assert len(db.get_rekap_periode("Minggu ke-1")["sudah_bayar"]) == 1


def hapus_anggota():
    with db.get_cursor() as cur:
        cur.execute("DELETE FROM anggota WHERE id = %s", (siswa,))


harus_gagal(mysql.connector.IntegrityError, hapus_anggota)

db.batalkan_transaksi(masuk, "uji batal")
assert db.get_ringkasan_saldo()["saldo"] == -3000
assert len(db.get_rekap_periode("Minggu ke-1")["belum_bayar"]) == 1
assert db.cari_transaksi(masuk)["status"] == "dibatalkan"
harus_gagal(ValueError, db.batalkan_transaksi, masuk, "lagi")
harus_gagal(ValueError, db.koreksi_transaksi, masuk, 1, "x", "y")
harus_gagal(ValueError, db.tambah_pengeluaran, 0, None, "ATK")

# ---- Tarif iuran dan kurang bayar ----
with db.get_cursor() as cur:
    cur.execute("DELETE FROM pengaturan_kas")
assert db.get_tarif_iuran() is None
harus_gagal(ValueError, db.set_tarif_iuran, 0)
db.set_tarif_iuran(10000)
db.set_tarif_iuran(10000)  # upsert, tidak error
assert db.get_tarif_iuran() == 10000

siswa2 = db.tambah_anggota("002", "Dewi")
siswa3 = db.tambah_anggota("003", "Eka")
db.tambah_pemasukan(siswa2, 4000, "2026-12-11", "Minggu ke-2")
db.tambah_pemasukan(siswa3, 10000, "2026-12-11", "Minggu ke-2")
rekap = db.get_rekap_periode("Minggu ke-2")
assert [s["nama"] for s in rekap["kurang_bayar"]] == ["Dewi"]
assert rekap["kurang_bayar"][0]["kekurangan"] == 6000
assert [s["nama"] for s in rekap["sudah_bayar"]] == ["Eka"]
assert [s["nama"] for s in rekap["belum_bayar"]] == ["Ma'ruf"]
db.tambah_pemasukan(siswa2, 6000, "2026-12-12", "Minggu ke-2")  # dicicil lunas
assert not db.get_rekap_periode("Minggu ke-2")["kurang_bayar"]

with db.get_cursor() as cur:
    cur.execute("DELETE FROM pengaturan_kas")
assert db.get_rekap_periode("Minggu ke-2")["kurang_bayar"] == []

print("SEMUA UJI LOLOS")
