"""Eskpor laporan KasKelas ke CSV dan TXT (Denis 4)."""
import csv 
import re
from datetime import datetime
from decimal import Decimal

from config import DIR_LAPORAN
from kaskelas import db

# Excel versi Indonesia memakai titik koma (;) sebagai pemisah kolom.
# Google Sheets membaca keduanya otomatis. Kalau Excel-mu menampilkan
# semua data dalam satu kolom, ganti menjadi ","
PEMISAH = ";"

def _path(awalan, ekstensi, periode=None):
    """Nama file unik: awalan_periode_tanggaljam.ekstensi di output/laporan."""
    waktu = datetime.now().strftime("%Y%m%d_%H%M%S")
    bagian = [awalan]
    if periode:
        bagian.append(re.sub(r"[^\w-]+", "_", periode).strip("_"))
    bagian.append(waktu)
    return DIR_LAPORAN / ("_".join(bagian) + "." + ekstensi)


def _angka(nilai):
    """Nominal bulat tampil tanpa desimal (10000), supaya rapi di Excel."""
    nilai = Decimal(str(nilai))
    return int(nilai) if nilai == nilai.to_integral_value() else str(nilai)


def _rupiah(nilai):
    return "Rp" + f"{Decimal(str(nilai)):,.0f}".replace(",", ".")


def _tulis_csv(path, header, baris):
    # utf-8-sig menambah tanda BOM agar Excel membaca huruf dengan benar
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        penulis = csv.writer(f, delimiter=PEMISAH)
        penulis.writerow(header)
        penulis.writerows(baris)
    return path


def _cek_periode(periode):
    periode = (periode or "").strip()
    if not periode:
        raise ValueError("Periode wajib dipilih")
    return periode


def ekspor_rekap_csv(periode):
    """Rekap satu periode: siswa aktif, Sudah Bayar dan Belum Bayar."""
    periode = _cek_periode(periode)
    rekap = db.get_rekap_periode(periode)
    baris = []
    for s in rekap["sudah_bayar"]:
        baris.append([periode, "Sudah Bayar", s["nis"], s["nama"], _angka(s["total"])])
    for s in rekap["belum_bayar"]:
        baris.append([periode, "Belum Bayar", s["nis"], s["nama"], 0])
    return _tulis_csv(_path("rekap", "csv", periode),
                      ["Periode", "Status", "NIS", "Nama", "Total Bayar"], baris)


def ekspor_riwayat_csv():
    """Seluruh transaksi, termasuk yang dibatalkan (untuk bukti audit)."""
    baris = []
    for t in db.list_transaksi():
        baris.append([t["kode_trx"], t["tanggal"], t["tipe"],
                      t["nis"] or "", t["nama"] or "", t["keterangan"],
                      _angka(t["nominal"]), t["status"], t["catatan_audit"] or ""])
    return _tulis_csv(_path("riwayat_transaksi", "csv"),
                      ["Kode TRX", "Tanggal", "Tipe", "NIS", "Nama Siswa",
                       "Keterangan", "Nominal", "Status", "Catatan Audit"], baris)


def _daftar_txt(daftar, dengan_total):
    if not daftar:
        return ["  (tidak ada)"]
    baris = []
    for no, s in enumerate(daftar, start=1):
        teks = f"  {no:>2}. {s['nis']:<12} {s['nama']:<25}"
        if dengan_total:
            teks += " " + _rupiah(s["total"])
        baris.append(teks)
    return baris


def ekspor_ringkasan_txt(periode):
    """Ringkasan saldo + daftar Sudah Bayar dan Belum Bayar dalam satu TXT."""
    periode = _cek_periode(periode)
    saldo = db.get_ringkasan_saldo()
    rekap = db.get_rekap_periode(periode)
    terkumpul = sum((s["total"] for s in rekap["sudah_bayar"]), Decimal("0"))
    garis = "=" * 46

    baris = [
        garis, "RINGKASAN KAS KELAS", garis,
        f"Dicetak : {datetime.now():%Y-%m-%d %H:%M}", "",
        "SALDO (hanya transaksi valid)",
        f"  Total Pemasukan   : {_rupiah(saldo['pemasukan'])}",
        f"  Total Pengeluaran : {_rupiah(saldo['pengeluaran'])}",
        f"  Saldo Kas         : {_rupiah(saldo['saldo'])}", "",
        f"REKAP PERIODE: {periode}",
        f"  Sudah bayar : {len(rekap['sudah_bayar'])} siswa",
        f"  Belum bayar : {len(rekap['belum_bayar'])} siswa",
        f"  Terkumpul   : {_rupiah(terkumpul)}", "",
        "SUDAH BAYAR",
        *_daftar_txt(rekap["sudah_bayar"], True), "",
        "BELUM BAYAR",
        *_daftar_txt(rekap["belum_bayar"], False), "",
    ]
    path = _path("ringkasan_kas", "txt", periode)
    path.write_text("\n".join(baris), encoding="utf-8")
    return path