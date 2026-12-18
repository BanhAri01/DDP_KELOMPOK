from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import qrcode
from PIL import Image, ImageDraw, ImageFont

try:
    import config as app_config
except ImportError:
    app_config = None

_BASE_DIR = Path(__file__).resolve().parent.parent

# Kompatibel dengan config.py Anggota 1 (DIR_QR_*) maupun QR_*_DIR,
# serta tetap berjalan mandiri bila config.py belum di-merge.
_QR_SISWA_DIR: Path = Path(
    getattr(
        app_config,
        "DIR_QR_SISWA",
        getattr(app_config, "QR_SISWA_DIR", _BASE_DIR / "output" / "qr_siswa"),
    )
)
_QR_TRANSAKSI_DIR: Path = Path(
    getattr(
        app_config,
        "DIR_QR_TRANSAKSI",
        getattr(app_config, "QR_TRANSAKSI_DIR", _BASE_DIR / "output" / "qr_transaksi"),
    )
)


class QRScannerError(Exception):
    """Kesalahan saat mengakses kamera atau memindai QR Code."""


def _ensure_dir(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)


def _sanitize_filename(value: str) -> str:
    clean = value.strip()
    if not clean:
        raise ValueError("Kode QR / kode transaksi tidak boleh kosong.")
    return "".join("_" if ch in '/\\:*?"<>|' else ch for ch in clean)


def _render_labeled_qr(payload: str, title: str, subtitle: str, target_path: Path) -> Path:
    """Buat gambar QR Code PNG dengan label teks sederhana di bawahnya."""
    clean_payload = payload.strip()
    if not clean_payload:
        raise ValueError("Isi payload QR tidak boleh kosong.")

    _ensure_dir(target_path.parent)
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(clean_payload)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")

    width, height = qr_img.size
    footer_height = 68
    canvas = Image.new("RGB", (width, height + footer_height), "white")
    canvas.paste(qr_img, (0, 0))

    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    # Garis pemisah tipis dengan jarak aman dari quiet zone QR
    draw.line([(16, height + 6), (width - 16, height + 6)], fill=(220, 220, 220), width=1)

    draw.text((16, height + 16), title[:42], fill=(20, 20, 20), font=font)
    draw.text((16, height + 40), subtitle[:46], fill=(90, 90, 90), font=font)

    canvas.save(target_path, format="PNG")
    return target_path


def render_qr_ascii(payload: str, border: int = 2) -> str:
    """Render QR Code sebagai string Unicode half-block (proporsional 1:1 di terminal)."""
    clean_payload = payload.strip()
    if not clean_payload:
        raise ValueError("Isi payload QR tidak boleh kosong.")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=1,
        border=border,
    )
    qr.add_data(clean_payload)
    qr.make(fit=True)
    matrix = qr.get_matrix()

    lines: List[str] = []
    for y in range(0, len(matrix), 2):
        top_row = matrix[y]
        bottom_row = matrix[y + 1] if y + 1 < len(matrix) else [False] * len(top_row)
        chars: List[str] = []
        for top, bottom in zip(top_row, bottom_row):
            if top and bottom:
                chars.append("█")
            elif top and not bottom:
                chars.append("▀")
            elif not top and bottom:
                chars.append("▄")
            else:
                chars.append(" ")
        lines.append("".join(chars))
    return "\n".join(lines)


def generate_qr_siswa(
    kode_qr: str,
    nama: str,
    nis: str,
    output_dir: Optional[Path] = None,
) -> Path:
    """Generate file PNG QR ID siswa di folder output/qr_siswa."""
    safe_name = _sanitize_filename(kode_qr)
    folder = Path(output_dir) if output_dir else _QR_SISWA_DIR
    target_path = folder / f"{safe_name}.png"
    return _render_labeled_qr(
        payload=kode_qr.strip(),
        title=f"{kode_qr.strip()} | {nama.strip()}",
        subtitle=f"NIS: {nis.strip()} - KasKelas",
        target_path=target_path,
    )


def generate_qr_massal(
    daftar_anggota: Iterable[Dict[str, Any]],
    output_dir: Optional[Path] = None,
) -> List[Path]:
    """Generate file PNG QR ID untuk banyak siswa sekaligus."""
    hasil: List[Path] = []
    for siswa in daftar_anggota:
        path = generate_qr_siswa(
            kode_qr=str(siswa["kode_qr"]),
            nama=str(siswa["nama"]),
            nis=str(siswa["nis"]),
            output_dir=output_dir,
        )
        hasil.append(path)
    return hasil


def generate_qr_transaksi(
    kode_trx: str,
    nominal: Any,
    tanggal: Any,
    keterangan: str,
    output_dir: Optional[Path] = None,
) -> Path:
    """Generate file PNG QR bukti transaksi di folder output/qr_transaksi."""
    safe_name = _sanitize_filename(kode_trx)
    folder = Path(output_dir) if output_dir else _QR_TRANSAKSI_DIR
    target_path = folder / f"{safe_name}.png"
    try:
        nominal_fmt = f"Rp{int(float(nominal)):,}".replace(",", ".")
    except (TypeError, ValueError):
        nominal_fmt = str(nominal)
    return _render_labeled_qr(
        payload=kode_trx.strip(),
        title=f"{kode_trx.strip()} ({nominal_fmt})",
        subtitle=f"{tanggal} | {keterangan}",
        target_path=target_path,
    )


def decode_qr_image(image_path: Path) -> Optional[str]:
    """Baca dan decode QR Code dari file gambar (.png/.jpg) menggunakan OpenCV."""
    try:
        import cv2
    except ImportError as exc:
        raise QRScannerError("Library opencv-python belum terpasang.") from exc

    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"File gambar QR tidak ditemukan: {path}")

    img = cv2.imread(str(path))
    if img is None:
        raise QRScannerError(f"File gambar tidak dapat dibaca: {path}")

    detector = cv2.QRCodeDetector()
    data, _, _ = detector.detectAndDecode(img)
    if data and data.strip():
        return data.strip()

    # Fallback: bila gambar memiliki label footer (persegi panjang), deteksi area QR persegi di atas
    height, width = img.shape[:2]
    if height > width:
        square_crop = img[:width, :width]
        data, _, _ = detector.detectAndDecode(square_crop)
        if data and data.strip():
            return data.strip()

    return None


def scan_qr_webcam(
    window_title: str = "KasKelas QR Scanner (Tekan Q / ESC untuk batal)",
    camera_index: int = 0,
    flip_horizontal: bool = True,
) -> Optional[str]:
    """Buka webcam menggunakan OpenCV untuk memindai QR Code.

    Mengembalikan teks isi QR saat terdeteksi, atau None jika pengguna membatalkan.
    Tombol keyboard saat kamera aktif:
      - M       : balik orientasi kamera (horizontal)
      - Q / ESC : batal dan tutup jendela kamera
    """
    try:
        import cv2
    except ImportError as exc:
        raise QRScannerError(
            "Library opencv-python belum terpasang. Gunakan input manual atau pasang opencv-python."
        ) from exc

    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        cap.release()
        raise QRScannerError(
            "Kamera/webcam tidak dapat dibuka. Pastikan izin kamera aktif atau gunakan input manual."
        )

    detector = cv2.QRCodeDetector()
    detected_value: Optional[str] = None
    cv2.namedWindow(window_title, cv2.WINDOW_NORMAL)

    try:
        while True:
            ok, raw_frame = cap.read()
            if not ok:
                raise QRScannerError("Gagal membaca frame dari webcam.")

            display_frame = cv2.flip(raw_frame, 1) if flip_horizontal else raw_frame.copy()
            _, width = display_frame.shape[:2]

            # Deteksi QR pada frame asli terlebih dahulu (orientasi QR standar),
            # lalu fallback ke display_frame jika kamera mengirim feed terbalik.
            data, points, _ = detector.detectAndDecode(raw_frame)
            detected_on_raw = True
            if not (data and data.strip()):
                data, points, _ = detector.detectAndDecode(display_frame)
                detected_on_raw = False

            if points is not None:
                pts = points.astype(int).reshape(-1, 2)
                if detected_on_raw and flip_horizontal:
                    pts[:, 0] = width - pts[:, 0]
                for idx in range(len(pts)):
                    pt1 = tuple(pts[idx])
                    pt2 = tuple(pts[(idx + 1) % len(pts)])
                    cv2.line(display_frame, pt1, pt2, (0, 220, 0), 3)

            cv2.putText(
                display_frame,
                "Arahkan QR | M: Balik | Q / ESC / X: Batal",
                (16, 32),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )

            cv2.imshow(window_title, display_frame)

            if data and data.strip():
                detected_value = data.strip()
                break

            key = cv2.waitKey(15) & 0xFF
            if key in (ord("m"), ord("M")):
                flip_horizontal = not flip_horizontal
            elif key in (ord("q"), ord("Q"), 27):  # q atau ESC
                break

            # Cek apakah pengguna menutup jendela lewat tombol silang (X)
            if cv2.getWindowProperty(window_title, cv2.WND_PROP_VISIBLE) < 1:
                break
    except KeyboardInterrupt:
        # Ctrl+C di Terminal diperlakukan sebagai batal scan yang bersih
        detected_value = None
    finally:
        cap.release()
        cv2.destroyAllWindows()
        # Pompa event loop agar jendela GUI benar-benar tertutup di macOS
        for _ in range(8):
            cv2.waitKey(1)

    return detected_value


def _print_qr_terminal(payload: str, label: str = "") -> None:
    """Cetak QR Unicode dengan kontras hitam di atas putih (ANSI) di terminal."""
    art = render_qr_ascii(payload, border=2)
    print()
    for line in art.splitlines():
        print(f"\033[30;47m{line}\033[0m")
    if label:
        print(label)
    print()


def _run_demo_interaktif() -> None:
    """Menu demo interaktif mandiri agar anggota tim bisa langsung mencoba modul QR."""
    while True:
        print("==============================================")
        print("  Demo Interaktif Modul QR KasKelas (Ari/QR)  ")
        print("==============================================")
        print("  1. Generate QR ID Siswa (.png + Terminal)")
        print("  2. Generate QR Bukti Transaksi (.png + Terminal)")
        print("  3. Scan QR Code via Webcam (OpenCV)")
        print("  4. Decode / Verifikasi File Gambar QR (.png)")
        print("  5. Tampilkan QR di Terminal Saja")
        print("  0. Keluar")
        print("----------------------------------------------")

        try:
            pilihan = input("Pilih menu [0-5]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nKeluar dari demo QR.")
            break

        if pilihan == "0":
            print("Selesai. Terima kasih!")
            break

        try:
            if pilihan == "1":
                kode = input("Kode QR Siswa (default SISWA-001): ").strip() or "SISWA-001"
                nama = input("Nama Siswa (default Ari): ").strip() or "Ari"
                nis = input("NIS Siswa (default 0100): ").strip() or "0100"
                path = generate_qr_siswa(kode, nama, nis)
                _print_qr_terminal(kode, f"{kode} | {nama} (NIS: {nis})")
                print(f"[OK] File PNG disimpan di: {path}\n")

            elif pilihan == "2":
                kode_trx = input("Kode Transaksi (default TRX-20261211-0001): ").strip() or "TRX-20261211-0001"
                nominal = input("Nominal Rp (default 10000): ").strip() or "10000"
                tanggal = input("Tanggal YYYY-MM-DD (default 2026-12-11): ").strip() or "2026-12-11"
                ket = input("Keterangan / Periode (default Minggu ke-1): ").strip() or "Minggu ke-1"
                path = generate_qr_transaksi(kode_trx, nominal, tanggal, ket)
                _print_qr_terminal(kode_trx, f"{kode_trx} | Rp{nominal} | {ket}")
                print(f"[OK] File PNG disimpan di: {path}\n")

            elif pilihan == "3":
                print("Membuka webcam... Arahkan QR ke kamera (M: Balik, Q/ESC: Batal).")
                hasil = scan_qr_webcam()
                if hasil:
                    print(f"\n[OK] QR berhasil dipindai: {hasil}\n")
                else:
                    print("\n[INFO] Scan QR dibatalkan.\n")

            elif pilihan == "4":
                file_path = input("Masukkan path file gambar QR (.png): ").strip()
                if not file_path:
                    print("[INFO] Path kosong, dibatalkan.\n")
                    continue
                hasil = decode_qr_image(Path(file_path))
                if hasil:
                    print(f"\n[OK] Isi QR dari gambar: {hasil}\n")
                else:
                    print("\n[INFO] Tidak ada QR Code yang terbaca pada gambar tersebut.\n")

            elif pilihan == "5":
                teks = input("Masukkan teks/kode QR (default SISWA-001): ").strip() or "SISWA-001"
                _print_qr_terminal(teks, f"Payload: {teks}")

            else:
                print("[INFO] Pilihan tidak dikenal. Masukkan angka 0 sampai 5.\n")

        except (ValueError, FileNotFoundError, QRScannerError) as exc:
            print(f"\n[ERROR] {exc}\n")


if __name__ == "__main__":
    _run_demo_interaktif()
