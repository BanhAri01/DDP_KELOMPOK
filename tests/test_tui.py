"""Uji unit untuk helper validasi & alur utama TUI (Teman 3).

Berjalan tanpa koneksi MySQL maupun kamera webcam fisik menggunakan mock.
"""
from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from kaskelas import qr_utils, tui


class TestTUIHelpers(unittest.TestCase):
    def test_format_rupiah(self) -> None:
        self.assertEqual(tui.format_rupiah(0), "Rp0")
        self.assertEqual(tui.format_rupiah(10000), "Rp10.000")
        self.assertEqual(tui.format_rupiah(Decimal("1500000.00")), "Rp1.500.000")
        self.assertEqual(tui.format_rupiah(Decimal("-3000")), "-Rp3.000")
        self.assertEqual(tui.format_rupiah(Decimal("10500.50")), "Rp10.500,50")

    def test_parse_nominal_valid(self) -> None:
        self.assertEqual(tui.parse_nominal("10000"), Decimal("10000.00"))
        self.assertEqual(tui.parse_nominal("10.000"), Decimal("10000.00"))
        self.assertEqual(tui.parse_nominal("Rp 1.250.000"), Decimal("1250000.00"))
        self.assertEqual(tui.parse_nominal("10000,50"), Decimal("10000.50"))
        self.assertEqual(tui.parse_nominal("10.000,50"), Decimal("10000.50"))
        self.assertEqual(tui.parse_nominal("10000.50"), Decimal("10000.50"))

    def test_parse_nominal_invalid(self) -> None:
        for invalid in ("", "0", "-5000", "abc", "NaN", "Infinity", "0.001", "99999999999"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    tui.parse_nominal(invalid)

    def test_parse_tanggal_valid(self) -> None:
        self.assertEqual(tui.parse_tanggal("2026-12-19"), date(2026, 12, 19))
        self.assertEqual(tui.parse_tanggal("", default_today=True), date.today())

    def test_parse_tanggal_invalid(self) -> None:
        for invalid in ("19-12-2026", "2026/12/19", "20261219", "2026-02-30", "bukan-tgl"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    tui.parse_tanggal(invalid)
        with self.assertRaises(ValueError):
            tui.parse_tanggal("", default_today=False)

    def test_identifikasi_siswa_fallback_saat_kamera_error(self) -> None:
        siswa = {"id": 1, "kode_qr": "SISWA-001", "nis": "001", "nama": "Ma'ruf", "aktif": 1}
        with (
            patch.object(tui, "_tanya", side_effect=["1", "SISWA-001"]),
            patch.object(tui.qr_utils, "scan_qr_webcam", side_effect=qr_utils.QRScannerError("Kamera tidak ada")),
            patch.object(tui.db, "cari_anggota", return_value=siswa) as mock_cari,
        ):
            hasil = tui._identifikasi_siswa_scan_atau_manual()
        self.assertEqual(hasil, siswa)
        mock_cari.assert_called_once_with("SISWA-001")

    def test_dashboard_tampil_dengan_karakter_khusus(self) -> None:
        with (
            patch.object(tui.db, "get_ringkasan_saldo", return_value={
                "pemasukan": Decimal("25000"),
                "pengeluaran": Decimal("5000"),
                "saldo": Decimal("20000"),
            }),
            patch.object(tui.db, "list_anggota", return_value=[
                {"id": 1, "kode_qr": "SISWA-001", "nis": "001", "nama": "Ma'ruf", "aktif": 1},
            ]),
            patch.object(tui.db, "list_periode", return_value=["Minggu ke-1"]),
            patch.object(tui.db, "get_tarif_iuran", return_value=Decimal("10000")),
            patch.object(tui.db, "get_rekap_periode", return_value={
                "tarif": Decimal("10000"),
                "sudah_bayar": [{"id": 1, "nis": "001", "nama": "Ma'ruf", "total": Decimal("10000")}],
                "kurang_bayar": [],
                "belum_bayar": [],
            }),
            patch.object(tui.db, "list_transaksi", return_value=[
                {
                    "kode_trx": "TRX-20261219-AB12",
                    "tanggal": date(2026, 12, 19),
                    "tipe": "pengeluaran",
                    "nama": None,
                    "keterangan": "[ATK] beli 'spidol'",
                    "nominal": Decimal("5000"),
                    "status": "valid",
                }
            ]),
            patch.object(tui, "console", MagicMock()) as mock_console,
        ):
            tui._tampilkan_dashboard()
        self.assertTrue(mock_console.print.called)


if __name__ == "__main__":
    unittest.main()
