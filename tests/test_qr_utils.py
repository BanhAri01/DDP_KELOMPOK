from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kaskelas.qr_utils import (
    QRScannerError,
    decode_qr_image,
    generate_qr_massal,
    generate_qr_siswa,
    generate_qr_transaksi,
    render_qr_ascii,
    scan_qr_webcam,
)


class TestQRUtils(unittest.TestCase):
    def test_generate_dan_decode_qr_siswa(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            path = generate_qr_siswa("SISWA-001", "Ma'ruf Amin", "2026001", output_dir=out_dir)
            self.assertTrue(path.exists())
            self.assertEqual(path.name, "SISWA-001.png")
            self.assertEqual(decode_qr_image(path), "SISWA-001")

    def test_generate_qr_massal(self) -> None:
        daftar = [
            {"kode_qr": "SISWA-001", "nama": "Ari", "nis": "0100"},
            {"kode_qr": "SISWA-002", "nama": "Satria", "nis": "0101"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            paths = generate_qr_massal(daftar, output_dir=Path(tmp))
            self.assertEqual(len(paths), 2)
            self.assertEqual(decode_qr_image(paths[0]), "SISWA-001")
            self.assertEqual(decode_qr_image(paths[1]), "SISWA-002")

    def test_generate_dan_decode_qr_transaksi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = generate_qr_transaksi(
                "TRX-20261211-0001",
                10000,
                "2026-12-11",
                "Minggu ke-1",
                output_dir=Path(tmp),
            )
            self.assertTrue(path.exists())
            self.assertEqual(decode_qr_image(path), "TRX-20261211-0001")

    def test_render_qr_ascii_valid(self) -> None:
        art = render_qr_ascii("SISWA-001", border=2)
        lines = art.splitlines()
        self.assertGreater(len(lines), 10)
        self.assertTrue(any(ch in art for ch in ("█", "▀", "▄")))

    def test_validasi_input_kosong(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                generate_qr_siswa("   ", "Ari", "0100", output_dir=Path(tmp))
            with self.assertRaises(ValueError):
                generate_qr_transaksi("", 10000, "2026-12-11", "Minggu ke-1", output_dir=Path(tmp))
            with self.assertRaises(ValueError):
                render_qr_ascii("   ")

    def test_sanitasi_nama_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = generate_qr_siswa("SISWA/009", "Budi", "0109", output_dir=Path(tmp))
            self.assertEqual(path.name, "SISWA_009.png")
            self.assertEqual(decode_qr_image(path), "SISWA/009")

    def test_kamera_tidak_tersedia_raise_error(self) -> None:
        with self.assertRaises(QRScannerError):
            scan_qr_webcam(camera_index=99)


if __name__ == "__main__":
    unittest.main()
