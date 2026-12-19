"""Antarmuka TUI KasKelas menggunakan Rich (Teman 3: Dashboard, Anggota, Kas).

Mencakup:
- Dashboard saldo, status periode aktif, dan 10 transaksi terbaru (FR-01)
- Menu Manajemen Anggota & Generate QR ID satuan/massal (FR-02)
- Menu Pencatatan Pemasukan Kas dengan Scan QR / Input Manual (FR-03)
- Menu Pencatatan Pengeluaran Kas dengan peringatan saldo (FR-04)
- Integrasi ke Menu Audit Transaksi (Teman 4: audit_menu.py)
- Integrasi ke Rekap Periode & Ekspor Laporan (Teman 4: exporter.py)
- Pengaturan Tarif Iuran (memanfaatkan db.py Teman 1)
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Optional

import mysql.connector
from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from config import DIR_LAPORAN, DIR_QR_SISWA
from kaskelas import audit_menu, db, exporter, qr_utils

console = Console()

MAX_NOMINAL = Decimal("9999999999.99")
RE_TANGGAL = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_RIBUAN_ID = re.compile(r"^[1-9]\d{0,2}(\.\d{3})+(,\d{1,2})?$")
RE_DESIMAL_ID = re.compile(r"^\d+(,\d{1,2})$")


# ---------- Utilitas Format & Validasi ----------
def format_rupiah(nilai) -> str:
    """Format angka ke Rupiah yang rapi (contoh: Rp10.000, -Rp3.000, Rp10.500,50)."""
    try:
        angka = Decimal(str(nilai))
    except (InvalidOperation, TypeError, ValueError):
        return f"Rp{nilai}"
    tanda = "-" if angka < 0 else ""
    abs_angka = abs(angka)
    if abs_angka == abs_angka.to_integral_value():
        terformat = f"{int(abs_angka):,}".replace(",", ".")
    else:
        bulat, desimal = f"{abs_angka.quantize(Decimal('0.01')):,.2f}".split(".")
        terformat = bulat.replace(",", ".") + "," + desimal
    return f"{tanda}Rp{terformat}"


def parse_nominal(teks: str) -> Decimal:
    """Parse dan validasi nominal Rupiah (> 0 dan <= MAX_NOMINAL)."""
    bersih = (teks or "").strip()
    if bersih.lower().startswith("rp"):
        bersih = bersih[2:].strip()
    bersih = bersih.replace(" ", "")
    if not bersih:
        raise ValueError("Nominal wajib diisi.")

    # Format Indonesia: 10.000 atau 10.000,50 atau 10000,50
    if RE_RIBUAN_ID.match(bersih):
        bersih = bersih.replace(".", "").replace(",", ".")
    elif RE_DESIMAL_ID.match(bersih):
        bersih = bersih.replace(",", ".")

    try:
        angka = Decimal(bersih)
    except InvalidOperation:
        raise ValueError("Nominal harus berupa angka (contoh: 10000).") from None

    if not angka.is_finite():
        raise ValueError("Nominal harus berupa angka yang valid.")
    angka = angka.quantize(Decimal("0.01"))
    if angka <= 0:
        raise ValueError("Nominal harus lebih dari 0.")
    if angka > MAX_NOMINAL:
        raise ValueError("Nominal terlalu besar (maksimal Rp9.999.999.999,99).")
    return angka


def parse_tanggal(teks: str, default_today: bool = True) -> date:
    """Parse dan validasi tanggal ketat dengan format YYYY-MM-DD."""
    bersih = (teks or "").strip()
    if not bersih:
        if default_today:
            return date.today()
        raise ValueError("Tanggal wajib diisi dengan format YYYY-MM-DD.")
    if not RE_TANGGAL.match(bersih):
        raise ValueError("Format tanggal harus YYYY-MM-DD (contoh: 2026-12-19).")
    try:
        return date.fromisoformat(bersih)
    except ValueError:
        raise ValueError(f"Tanggal '{bersih}' tidak valid di kalender.") from None


def format_error_db(exc: Exception) -> str:
    """Terjemahkan error MySQL menjadi pesan yang ramah bagi pengguna."""
    if isinstance(exc, mysql.connector.Error):
        errno = getattr(exc, "errno", None)
        pesan = str(exc).lower()
        if errno == 1062:
            if "kode_qr" in pesan:
                return "Kode QR tersebut sudah digunakan oleh siswa lain."
            if "nis" in pesan:
                return "NIS tersebut sudah terdaftar pada siswa lain."
            if "kode_trx" in pesan:
                return "Kode transaksi bentrok, silakan coba simpan lagi."
            return "Data duplikat: nilai unik sudah ada di database."
        if errno == 1045:
            return "Akses MySQL ditolak. Periksa DB_USER dan DB_PASSWORD di file .env."
        if errno == 1049:
            return "Database belum ditemukan. Jalankan: python main.py --init-db"
        if errno == 1146:
            return "Tabel database belum tersedia. Jalankan: python main.py --init-db"
        if errno in (2002, 2003):
            return "Tidak dapat terhubung ke server MySQL. Pastikan layanan MySQL sedang berjalan."
    return str(exc)


# ---------- Helper Interaksi Terminal ----------
def _clear() -> None:
    console.clear()


def _pause() -> None:
    try:
        input("\nTekan Enter untuk lanjut...")
    except (EOFError, KeyboardInterrupt):
        pass


def _info(pesan: str, style: str = "cyan") -> None:
    console.print(f"[{style}]{escape(pesan)}[/{style}]")


def _tanya(prompt: str) -> str:
    return input(prompt).strip()


def _konfirmasi(prompt: str, default: bool = False) -> bool:
    petunjuk = "(Y/n)" if default else "(y/N)"
    while True:
        jawab = _tanya(f"{prompt} {petunjuk}: ").lower()
        if not jawab:
            return default
        if jawab in ("y", "ya"):
            return True
        if jawab in ("n", "tidak", "no"):
            return False
        _info("Jawab dengan 'y' atau 'n'.", "yellow")


def _input_teks(
    prompt: str,
    label: str,
    maks: int,
    default: Optional[str] = None,
    wajib: bool = True,
) -> str:
    suffix = f" [default: {default}]" if default is not None and default != "" else ""
    while True:
        nilai = _tanya(f"{prompt}{suffix}: ")
        if not nilai and default is not None:
            nilai = default
        if wajib and not nilai:
            _info(f"{label} wajib diisi.", "yellow")
            continue
        if len(nilai) > maks:
            _info(f"{label} maksimal {maks} karakter.", "yellow")
            continue
        return nilai


def _input_nominal(prompt: str, default: Optional[Decimal] = None) -> Decimal:
    suffix = f" [default: {int(default) if default == default.to_integral_value() else default}]" if default is not None else ""
    while True:
        teks = _tanya(f"{prompt}{suffix}: ")
        if not teks and default is not None:
            return default
        try:
            return parse_nominal(teks)
        except ValueError as exc:
            _info(str(exc), "yellow")


def _input_tanggal(prompt: str = "Tanggal (YYYY-MM-DD)", default_today: bool = True) -> date:
    hari_ini = date.today().isoformat()
    suffix = f" [default: {hari_ini}]" if default_today else ""
    while True:
        teks = _tanya(f"{prompt}{suffix}: ")
        try:
            return parse_tanggal(teks, default_today=default_today)
        except ValueError as exc:
            _info(str(exc), "yellow")


def _header(judul: str, subjudul: str = "") -> None:
    isi = f"[bold white]{escape(judul)}[/bold white]"
    if subjudul:
        isi += f"\n[dim]{escape(subjudul)}[/dim]"
    console.print(Panel(isi, box=box.ROUNDED, border_style="cyan", padding=(0, 2)))


# ---------- Komponen Tampilan ----------
def _buat_tabel_transaksi(transaksi: list[dict], judul: str = "10 Transaksi Terbaru") -> Table:
    tabel = Table(title=judul, box=box.ROUNDED, expand=True, show_lines=False)
    tabel.add_column("Kode TRX", style="bold", no_wrap=True)
    tabel.add_column("Tanggal", no_wrap=True)
    tabel.add_column("Tipe", no_wrap=True)
    tabel.add_column("Siswa / Keterangan", overflow="fold")
    tabel.add_column("Nominal", justify="right", no_wrap=True)
    tabel.add_column("Status", justify="center", no_wrap=True)

    if not transaksi:
        tabel.add_row("-", "-", "-", "[dim]Belum ada transaksi tercatat.[/dim]", "-", "-")
        return tabel

    for trx in transaksi:
        is_batal = trx["status"] != "valid"
        tipe_label = (
            "[green]Pemasukan[/green]"
            if trx["tipe"] == "pemasukan"
            else "[yellow]Pengeluaran[/yellow]"
        )
        if trx["tipe"] == "pemasukan" and trx.get("nama"):
            ket = f"{escape(trx['nama'])} · {escape(trx['keterangan'])}"
        else:
            ket = escape(trx["keterangan"])

        nominal_txt = format_rupiah(trx["nominal"])
        if is_batal:
            status_label = "[bold red]dibatalkan[/bold red]"
            nominal_cell = f"[dim strike]{nominal_txt}[/dim strike]"
        else:
            status_label = "[bold green]valid[/bold green]"
            warna_nom = "green" if trx["tipe"] == "pemasukan" else "yellow"
            nominal_cell = f"[{warna_nom}]{nominal_txt}[/{warna_nom}]"

        tabel.add_row(
            escape(trx["kode_trx"]),
            str(trx["tanggal"]),
            tipe_label,
            ket,
            nominal_cell,
            status_label,
        )
    return tabel


def _buat_tabel_anggota(daftar: list[dict], judul: str = "Daftar Anggota") -> Table:
    tabel = Table(title=judul, box=box.ROUNDED, expand=True)
    tabel.add_column("No", justify="right", width=4, no_wrap=True)
    tabel.add_column("Kode QR", style="bold cyan", no_wrap=True)
    tabel.add_column("NIS", no_wrap=True)
    tabel.add_column("Nama Lengkap", overflow="fold")
    tabel.add_column("Status", justify="center", no_wrap=True)

    if not daftar:
        tabel.add_row("-", "-", "-", "[dim]Belum ada data siswa.[/dim]", "-")
        return tabel

    for idx, s in enumerate(daftar, start=1):
        status = "[green]Aktif[/green]" if s["aktif"] else "[red]Nonaktif[/red]"
        tabel.add_row(
            str(idx),
            escape(s["kode_qr"]),
            escape(s["nis"]),
            escape(s["nama"]),
            status,
        )
    return tabel


def _tampilkan_dashboard() -> None:
    saldo = db.get_ringkasan_saldo()
    daftar_aktif = db.list_anggota(hanya_aktif=True)
    daftar_periode = db.list_periode()
    tarif = db.get_tarif_iuran()
    transaksi = db.list_transaksi(limit=10)

    _header(
        "KasKelas TUI — Sistem Manajemen Kas Kelas",
        "Pencatatan kas berbasis MySQL & QR Code",
    )

    # Baris kartu saldo (3 kolom agar tetap rapi di terminal 80 kolom)
    kartu = Table.grid(expand=True, padding=(0, 1))
    kartu.add_column(ratio=1)
    kartu.add_column(ratio=1)
    kartu.add_column(ratio=1)

    warna_saldo = "bold green" if saldo["saldo"] >= 0 else "bold red"
    kartu.add_row(
        Panel(
            f"[bold green]{format_rupiah(saldo['pemasukan'])}[/bold green]",
            title="Total Pemasukan",
            border_style="green",
            box=box.ROUNDED,
        ),
        Panel(
            f"[bold red]{format_rupiah(saldo['pengeluaran'])}[/bold red]",
            title="Total Pengeluaran",
            border_style="red",
            box=box.ROUNDED,
        ),
        Panel(
            f"[{warna_saldo}]{format_rupiah(saldo['saldo'])}[/{warna_saldo}]",
            title="Saldo Kas",
            border_style="cyan",
            box=box.ROUNDED,
        ),
    )
    console.print(kartu)

    # Ringkasan status periode aktif
    tarif_txt = format_rupiah(tarif) if tarif is not None else "Belum diatur"
    if daftar_periode:
        periode_aktif = daftar_periode[0]
        rekap = db.get_rekap_periode(periode_aktif)
        bagian_status = [
            f"[bold]Periode Aktif:[/bold] [cyan]{escape(periode_aktif)}[/cyan]",
            f"[bold]Siswa Aktif:[/bold] {len(daftar_aktif)}",
            f"[green]Sudah Bayar:[/green] {len(rekap['sudah_bayar'])}",
        ]
        if rekap["kurang_bayar"]:
            bagian_status.append(f"[yellow]Kurang Bayar:[/yellow] {len(rekap['kurang_bayar'])}")
        bagian_status.append(f"[red]Belum Bayar:[/red] {len(rekap['belum_bayar'])}")
        bagian_status.append(f"[dim]Tarif: {tarif_txt}[/dim]")
        isi_periode = "   |   ".join(bagian_status)
    else:
        isi_periode = (
            f"[bold]Periode Aktif:[/bold] [dim]Belum ada pemasukan tercatat[/dim]   |   "
            f"[bold]Siswa Aktif:[/bold] {len(daftar_aktif)}   |   "
            f"[dim]Tarif: {tarif_txt}[/dim]"
        )
    console.print(Panel(isi_periode, title="Status Periode Aktif", border_style="blue", box=box.ROUNDED))

    # Tabel transaksi terbaru
    console.print(_buat_tabel_transaksi(transaksi, judul="10 Transaksi Terbaru"))

    # Menu utama
    menu_grid = Table.grid(expand=True, padding=(0, 2))
    menu_grid.add_column(ratio=1)
    menu_grid.add_column(ratio=1)
    menu_grid.add_row(
        "[bold cyan]1.[/bold cyan] Manajemen Anggota & QR ID",
        "[bold cyan]4.[/bold cyan] Audit Transaksi (Cari / Batal / Koreksi)",
    )
    menu_grid.add_row(
        "[bold cyan]2.[/bold cyan] Catat Pemasukan Kas",
        "[bold cyan]5.[/bold cyan] Rekap Periode & Ekspor Laporan",
    )
    menu_grid.add_row(
        "[bold cyan]3.[/bold cyan] Catat Pengeluaran Kas",
        "[bold cyan]6.[/bold cyan] Pengaturan Tarif Iuran",
    )
    menu_grid.add_row(
        "[bold red]0.[/bold red] Keluar",
        "",
    )
    console.print(Panel(menu_grid, title="Menu Utama", border_style="cyan", box=box.ROUNDED))


# ---------- Helper Pencarian Siswa ----------
def _pilih_anggota_manual(prompt: str = "Masukkan NIS atau Kode QR (kosong = batal)") -> Optional[dict]:
    kunci = _tanya(f"{prompt}: ")
    if not kunci:
        return None
    anggota = db.cari_anggota(kunci)
    if not anggota:
        _info(f"Siswa dengan NIS / Kode QR '{kunci}' tidak ditemukan.", "red")
        return None
    return anggota


def _identifikasi_siswa_scan_atau_manual() -> Optional[dict]:
    """Pilih Scan QR webcam atau Input Manual; fallback otomatis bila kamera gagal/batal."""
    console.print("\n[bold]Identifikasi Siswa[/bold]")
    console.print("  [cyan]1.[/cyan] Scan QR ID Siswa (Webcam)")
    console.print("  [cyan]2.[/cyan] Input Manual (NIS / Kode QR)")
    console.print("  [red]0.[/red] Kembali")
    pilihan = _tanya("Pilih metode [0-2]: ")

    kunci: Optional[str] = None
    if pilihan == "1":
        _info("Membuka webcam... Arahkan QR siswa ke kamera (M: Balik, Q/ESC: Batal).", "cyan")
        try:
            hasil = qr_utils.scan_qr_webcam()
        except qr_utils.QRScannerError as exc:
            console.print(f"\n[yellow]Kamera tidak dapat digunakan:[/yellow] {escape(str(exc))}")
            _info("Beralih otomatis ke input manual...", "cyan")
            kunci = _tanya("Masukkan NIS atau Kode QR (kosong = batal): ")
        else:
            if hasil:
                _info(f"QR berhasil dipindai: {hasil}", "green")
                kunci = hasil
            else:
                _info("Scan QR dibatalkan.", "yellow")
                if _konfirmasi("Lanjut menggunakan input manual?", default=True):
                    kunci = _tanya("Masukkan NIS atau Kode QR (kosong = batal): ")
                else:
                    return None
    elif pilihan == "2":
        kunci = _tanya("Masukkan NIS atau Kode QR (kosong = batal): ")
    elif pilihan == "0":
        return None
    else:
        _info("Pilihan tidak dikenal.", "yellow")
        return None

    if not kunci:
        return None
    anggota = db.cari_anggota(kunci)
    if not anggota:
        _info(f"Siswa dengan NIS / Kode QR '{kunci}' tidak ditemukan.", "red")
        return None
    return anggota


def _tampilkan_profil_dan_riwayat(anggota: dict) -> None:
    """Tampilkan profil siswa dan 5 riwayat pembayaran terakhir."""
    status_txt = "[green]Aktif[/green]" if anggota["aktif"] else "[red]Nonaktif[/red]"
    profil = Table(show_header=False, box=None, padding=(0, 2))
    profil.add_column(style="bold cyan")
    profil.add_column()
    profil.add_row("Nama", escape(anggota["nama"]))
    profil.add_row("NIS", escape(anggota["nis"]))
    profil.add_row("Kode QR", escape(anggota["kode_qr"]))
    profil.add_row("Status", status_txt)
    console.print(Panel(profil, title="Profil Siswa", border_style="cyan", box=box.ROUNDED))

    riwayat = db.riwayat_anggota(anggota["id"], limit=5)
    tabel = Table(title="5 Riwayat Pembayaran Terakhir", box=box.SIMPLE_HEAD, expand=True)
    tabel.add_column("Tanggal", no_wrap=True)
    tabel.add_column("Kode TRX", no_wrap=True)
    tabel.add_column("Periode / Keterangan", overflow="fold")
    tabel.add_column("Nominal", justify="right", no_wrap=True)
    tabel.add_column("Status", justify="center", no_wrap=True)

    if not riwayat:
        tabel.add_row("-", "-", "[dim]Belum ada riwayat pembayaran.[/dim]", "-", "-")
    else:
        for r in riwayat:
            warna = "green" if r["status"] == "valid" else "red"
            tabel.add_row(
                str(r["tanggal"]),
                escape(r["kode_trx"]),
                escape(r["keterangan"]),
                format_rupiah(r["nominal"]),
                f"[{warna}]{r['status']}[/{warna}]",
            )
    console.print(tabel)


# ---------- Menu 1: Manajemen Anggota & QR ID ----------
def _anggota_lihat() -> None:
    console.print("\n  [cyan]1.[/cyan] Semua siswa (aktif & nonaktif)")
    console.print("  [cyan]2.[/cyan] Hanya siswa aktif")
    pilihan = _tanya("Pilih filter [default: 1]: ") or "1"
    hanya_aktif = pilihan == "2"
    daftar = db.list_anggota(hanya_aktif=hanya_aktif)
    judul = "Daftar Siswa Aktif" if hanya_aktif else "Daftar Seluruh Siswa"
    console.print(_buat_tabel_anggota(daftar, judul=judul))
    _pause()


def _anggota_tambah() -> None:
    console.print("\n[bold cyan]Tambah Siswa Baru[/bold cyan]")
    nis = _input_teks("NIS", "NIS", 32)
    nama = _input_teks("Nama Lengkap", "Nama Lengkap", 120)
    saran = db.saran_kode_qr()
    kode_qr = _input_teks("Kode QR", "Kode QR", 32, default=saran)

    ringkasan = Table(show_header=False, box=None, padding=(0, 2))
    ringkasan.add_column(style="bold")
    ringkasan.add_column()
    ringkasan.add_row("NIS", escape(nis))
    ringkasan.add_row("Nama", escape(nama))
    ringkasan.add_row("Kode QR", escape(kode_qr))
    console.print(Panel(ringkasan, title="Konfirmasi Data Siswa", box=box.ROUNDED, expand=False))

    if not _konfirmasi("Simpan siswa baru?", default=True):
        _info("Penambahan siswa dibatalkan.", "yellow")
        _pause()
        return

    try:
        db.tambah_anggota(nis, nama, kode_qr)
    except (ValueError, mysql.connector.Error) as exc:
        _info(f"Gagal menyimpan siswa: {format_error_db(exc)}", "red")
        _pause()
        return

    _info(f"Siswa '{nama}' ({kode_qr}) berhasil ditambahkan.", "green")
    if _konfirmasi("Buat file QR ID (.png) sekarang?", default=True):
        try:
            path = qr_utils.generate_qr_siswa(kode_qr, nama, nis)
            _info(f"QR ID tersimpan di: {path}", "green")
        except Exception as exc:
            _info(f"Gagal membuat QR ID: {exc}", "red")
    _pause()


def _anggota_ubah() -> None:
    daftar = db.list_anggota(hanya_aktif=False)
    if not daftar:
        _info("Belum ada data siswa.", "yellow")
        _pause()
        return
    console.print(_buat_tabel_anggota(daftar))
    anggota = _pilih_anggota_manual("Masukkan NIS / Kode QR siswa yang akan diubah (kosong = batal)")
    if not anggota:
        _pause()
        return

    console.print("\n[dim]Tekan Enter untuk mempertahankan nilai lama.[/dim]")
    nis_baru = _input_teks("NIS baru", "NIS", 32, default=anggota["nis"])
    nama_baru = _input_teks("Nama baru", "Nama", 120, default=anggota["nama"])

    if nis_baru == anggota["nis"] and nama_baru == anggota["nama"]:
        _info("Tidak ada perubahan data.", "yellow")
        _pause()
        return

    if not _konfirmasi(f"Simpan perubahan untuk {anggota['kode_qr']}?", default=True):
        _info("Perubahan dibatalkan.", "yellow")
        _pause()
        return

    try:
        db.update_anggota(anggota["id"], nis_baru, nama_baru)
        _info("Data siswa berhasil diperbarui.", "green")
    except (ValueError, mysql.connector.Error) as exc:
        _info(f"Gagal memperbarui siswa: {format_error_db(exc)}", "red")
    _pause()


def _anggota_toggle_status() -> None:
    daftar = db.list_anggota(hanya_aktif=False)
    if not daftar:
        _info("Belum ada data siswa.", "yellow")
        _pause()
        return
    console.print(_buat_tabel_anggota(daftar))
    anggota = _pilih_anggota_manual("Masukkan NIS / Kode QR siswa (kosong = batal)")
    if not anggota:
        _pause()
        return

    status_baru = not bool(anggota["aktif"])
    aksi = "mengaktifkan" if status_baru else "menonaktifkan"
    label_baru = "Aktif" if status_baru else "Nonaktif"
    console.print(
        f"Siswa: [bold]{escape(anggota['nama'])}[/bold] ({escape(anggota['nis'])}) "
        f"— status saat ini: {'Aktif' if anggota['aktif'] else 'Nonaktif'}"
    )
    if not status_baru:
        _info("Catatan: menonaktifkan siswa tidak menghapus riwayat transaksi lama.", "dim")

    if not _konfirmasi(f"Yakin ingin {aksi} siswa ini?", default=False):
        _info("Aksi dibatalkan.", "yellow")
        _pause()
        return

    try:
        db.set_status_anggota(anggota["id"], status_baru)
        _info(f"Status siswa berhasil diubah menjadi {label_baru}.", "green")
    except (ValueError, mysql.connector.Error) as exc:
        _info(f"Gagal mengubah status: {format_error_db(exc)}", "red")
    _pause()


def _anggota_qr_satuan() -> None:
    daftar = db.list_anggota(hanya_aktif=False)
    if not daftar:
        _info("Belum ada data siswa.", "yellow")
        _pause()
        return
    console.print(_buat_tabel_anggota(daftar))
    anggota = _pilih_anggota_manual("Masukkan NIS / Kode QR siswa (kosong = batal)")
    if not anggota:
        _pause()
        return

    try:
        path = qr_utils.generate_qr_siswa(anggota["kode_qr"], anggota["nama"], anggota["nis"])
        _info(f"File QR ID berhasil dibuat: {path}", "green")
        if _konfirmasi("Tampilkan preview QR di terminal?", default=False):
            art = qr_utils.render_qr_ascii(anggota["kode_qr"], border=2)
            console.print()
            for line in art.splitlines():
                console.print(line, style="black on white", markup=False)
            console.print(f"{anggota['kode_qr']} | {anggota['nama']} (NIS: {anggota['nis']})", markup=False)
    except Exception as exc:
        _info(f"Gagal membuat QR ID: {exc}", "red")
    _pause()


def _anggota_qr_massal() -> None:
    daftar_aktif = db.list_anggota(hanya_aktif=True)
    if not daftar_aktif:
        _info("Belum ada siswa aktif untuk dibuatkan QR ID.", "yellow")
        _pause()
        return
    console.print(f"Akan membuat [bold]{len(daftar_aktif)}[/bold] file QR ID siswa aktif di:")
    _info(str(DIR_QR_SISWA), "cyan")
    if not _konfirmasi("Lanjutkan generate QR massal?", default=True):
        _info("Generate QR massal dibatalkan.", "yellow")
        _pause()
        return

    try:
        hasil = qr_utils.generate_qr_massal(daftar_aktif)
        _info(f"Berhasil membuat {len(hasil)} file QR ID di {DIR_QR_SISWA}", "green")
    except Exception as exc:
        _info(f"Gagal generate QR massal: {exc}", "red")
    _pause()


def menu_anggota() -> None:
    """Menu 1: Manajemen Anggota & Generate QR ID Siswa."""
    while True:
        _clear()
        _header("Menu Manajemen Anggota & QR ID", "Kelola data siswa dan cetak kartu QR ID")
        console.print("  [cyan]1.[/cyan] Lihat Daftar Siswa")
        console.print("  [cyan]2.[/cyan] Tambah Siswa Baru")
        console.print("  [cyan]3.[/cyan] Ubah Data Siswa (NIS / Nama)")
        console.print("  [cyan]4.[/cyan] Aktifkan / Nonaktifkan Siswa")
        console.print("  [cyan]5.[/cyan] Generate QR ID Siswa (Satuan)")
        console.print("  [cyan]6.[/cyan] Generate QR ID Siswa (Massal - Semua Aktif)")
        console.print("  [red]0.[/red] Kembali ke Dashboard")
        pilihan = _tanya("\nPilih menu [0-6]: ")

        if pilihan == "1":
            _anggota_lihat()
        elif pilihan == "2":
            _anggota_tambah()
        elif pilihan == "3":
            _anggota_ubah()
        elif pilihan == "4":
            _anggota_toggle_status()
        elif pilihan == "5":
            _anggota_qr_satuan()
        elif pilihan == "6":
            _anggota_qr_massal()
        elif pilihan == "0":
            return
        else:
            _info("Pilihan tidak dikenal.", "yellow")
            _pause()


# ---------- Menu 2: Catat Pemasukan Kas ----------
def menu_pemasukan() -> None:
    """Menu 2: Pencatatan Pemasukan Kas (Scan QR / Manual)."""
    _clear()
    _header("Catat Pemasukan Kas", "Scan QR ID siswa atau input manual NIS / Kode QR")

    anggota = _identifikasi_siswa_scan_atau_manual()
    if not anggota:
        _pause()
        return

    console.print()
    _tampilkan_profil_dan_riwayat(anggota)

    if not anggota["aktif"]:
        _info("Siswa berstatus nonaktif dan tidak dapat melakukan pembayaran.", "red")
        _pause()
        return

    tarif = db.get_tarif_iuran()
    daftar_periode = db.list_periode()
    default_periode = daftar_periode[0] if daftar_periode else None

    console.print("\n[bold cyan]Detail Pembayaran[/bold cyan]")
    if tarif is not None:
        _info(f"Tarif iuran aktif: {format_rupiah(tarif)}", "dim")
    nominal = _input_nominal("Nominal (Rp)", default=tarif)
    tanggal = _input_tanggal("Tanggal (YYYY-MM-DD)", default_today=True)
    periode = _input_teks(
        "Periode / Keterangan (contoh: Minggu ke-1)",
        "Periode",
        255,
        default=default_periode,
    )

    ringkasan = Table(show_header=False, box=None, padding=(0, 2))
    ringkasan.add_column(style="bold cyan")
    ringkasan.add_column()
    ringkasan.add_row("Siswa", f"{escape(anggota['nama'])} ({escape(anggota['nis'])})")
    ringkasan.add_row("Nominal", f"[bold green]{format_rupiah(nominal)}[/bold green]")
    ringkasan.add_row("Tanggal", tanggal.isoformat())
    ringkasan.add_row("Periode", escape(periode))
    console.print(Panel(ringkasan, title="Konfirmasi Pemasukan", border_style="green", box=box.ROUNDED, expand=False))

    if not _konfirmasi("Simpan transaksi pemasukan ini?", default=True):
        _info("Transaksi pemasukan dibatalkan.", "yellow")
        _pause()
        return

    try:
        kode_trx = db.tambah_pemasukan(anggota["id"], nominal, tanggal, periode)
    except (ValueError, mysql.connector.Error) as exc:
        _info(f"Gagal menyimpan pemasukan: {format_error_db(exc)}", "red")
        _pause()
        return

    console.print(
        Panel(
            f"[bold green]Pemasukan berhasil disimpan![/bold green]\n"
            f"Kode Transaksi: [bold]{escape(kode_trx)}[/bold]\n"
            f"Saldo Kas Terbaru: [bold cyan]{format_rupiah(db.get_ringkasan_saldo()['saldo'])}[/bold cyan]",
            border_style="green",
            box=box.ROUNDED,
            expand=False,
        )
    )

    if _konfirmasi("Buat file QR bukti transaksi (.png) sekarang?", default=True):
        try:
            path = qr_utils.generate_qr_transaksi(kode_trx, nominal, tanggal.isoformat(), periode)
            _info(f"QR bukti transaksi tersimpan di: {path}", "green")
        except Exception as exc:
            _info(f"Gagal membuat QR bukti transaksi: {exc}", "red")
    _pause()


# ---------- Menu 3: Catat Pengeluaran Kas ----------
def menu_pengeluaran() -> None:
    """Menu 3: Pencatatan Pengeluaran Kas dengan peringatan saldo."""
    _clear()
    _header("Catat Pengeluaran Kas", "Masukkan keperluan pengeluaran dari kas kelas")

    saldo_awal = db.get_ringkasan_saldo()["saldo"]
    warna_saldo = "bold green" if saldo_awal >= 0 else "bold red"
    console.print(
        Panel(
            f"[{warna_saldo}]{format_rupiah(saldo_awal)}[/{warna_saldo}]",
            title="Saldo Kas Tersedia Saat Ini",
            border_style="cyan",
            box=box.ROUNDED,
            expand=False,
        )
    )

    nominal = _input_nominal("\nNominal pengeluaran (Rp)")
    tanggal = _input_tanggal("Tanggal (YYYY-MM-DD)", default_today=True)
    kategori = _input_teks(
        "Kategori (contoh: ATK, Kebersihan, Fotokopi, Konsumsi)",
        "Kategori",
        50,
    )
    # Di db.py format keterangan = f"[{kategori}] {catatan}" dengan batas 255 karakter
    sisa_catatan = max(0, 255 - len(f"[{kategori}] "))
    catatan = _input_teks(
        f"Catatan tambahan (opsional, maks {sisa_catatan} karakter)",
        "Catatan",
        sisa_catatan,
        default="",
        wajib=False,
    )

    sisa_saldo = saldo_awal - nominal
    if nominal > saldo_awal:
        console.print(
            Panel(
                f"[bold red]PERINGATAN: Nominal melebihi saldo kas saat ini![/bold red]\n"
                f"Saldo saat ini : {format_rupiah(saldo_awal)}\n"
                f"Pengeluaran    : {format_rupiah(nominal)}\n"
                f"Saldo akhir    : [bold red]{format_rupiah(sisa_saldo)}[/bold red]",
                title="Saldo Tidak Mencukupi",
                border_style="red",
                box=box.ROUNDED,
                expand=False,
            )
        )
        if not _konfirmasi("Tetap lanjutkan pengeluaran melebihi saldo?", default=False):
            _info("Pengeluaran dibatalkan.", "yellow")
            _pause()
            return

    ringkasan = Table(show_header=False, box=None, padding=(0, 2))
    ringkasan.add_column(style="bold cyan")
    ringkasan.add_column()
    ringkasan.add_row("Nominal", f"[bold yellow]{format_rupiah(nominal)}[/bold yellow]")
    ringkasan.add_row("Tanggal", tanggal.isoformat())
    ringkasan.add_row("Kategori", escape(kategori))
    ringkasan.add_row("Catatan", escape(catatan) if catatan else "-")
    ringkasan.add_row(
        "Saldo Setelahnya",
        f"[{'green' if sisa_saldo >= 0 else 'red'}]{format_rupiah(sisa_saldo)}[/{'green' if sisa_saldo >= 0 else 'red'}]",
    )
    console.print(Panel(ringkasan, title="Konfirmasi Pengeluaran", border_style="yellow", box=box.ROUNDED, expand=False))

    if not _konfirmasi("Simpan transaksi pengeluaran ini?", default=True):
        _info("Pengeluaran dibatalkan.", "yellow")
        _pause()
        return

    try:
        kode_trx = db.tambah_pengeluaran(nominal, tanggal, kategori, catatan)
    except (ValueError, mysql.connector.Error) as exc:
        _info(f"Gagal menyimpan pengeluaran: {format_error_db(exc)}", "red")
        _pause()
        return

    console.print(
        Panel(
            f"[bold green]Pengeluaran berhasil disimpan![/bold green]\n"
            f"Kode Transaksi: [bold]{escape(kode_trx)}[/bold]\n"
            f"Saldo Kas Terbaru: [bold cyan]{format_rupiah(db.get_ringkasan_saldo()['saldo'])}[/bold cyan]",
            border_style="green",
            box=box.ROUNDED,
            expand=False,
        )
    )
    _pause()


# ---------- Menu 5: Rekap Periode & Ekspor Laporan (Hook Teman 4) ----------
def _tampilkan_rekap_periode(periode: str) -> None:
    rekap = db.get_rekap_periode(periode)
    tarif = rekap["tarif"]
    info_tarif = f"Tarif Iuran: {format_rupiah(tarif)}" if tarif is not None else "Tarif Iuran: Belum diatur"
    console.print(f"\n[bold cyan]Rekap Periode:[/bold cyan] {escape(periode)}  [dim]({info_tarif})[/dim]")

    tabel_sudah = Table(
        title=f"Sudah Bayar ({len(rekap['sudah_bayar'])} siswa)",
        box=box.ROUNDED,
        expand=True,
        border_style="green",
    )
    tabel_sudah.add_column("No", justify="right", width=4)
    tabel_sudah.add_column("NIS", no_wrap=True)
    tabel_sudah.add_column("Nama Siswa", overflow="fold")
    tabel_sudah.add_column("Total Bayar", justify="right", no_wrap=True)
    if not rekap["sudah_bayar"]:
        tabel_sudah.add_row("-", "-", "[dim]Belum ada.[/dim]", "-")
    else:
        for i, s in enumerate(rekap["sudah_bayar"], start=1):
            tabel_sudah.add_row(str(i), escape(s["nis"]), escape(s["nama"]), format_rupiah(s["total"]))
    console.print(tabel_sudah)

    if rekap["kurang_bayar"]:
        tabel_kurang = Table(
            title=f"Kurang Bayar ({len(rekap['kurang_bayar'])} siswa)",
            box=box.ROUNDED,
            expand=True,
            border_style="yellow",
        )
        tabel_kurang.add_column("No", justify="right", width=4)
        tabel_kurang.add_column("NIS", no_wrap=True)
        tabel_kurang.add_column("Nama Siswa", overflow="fold")
        tabel_kurang.add_column("Terbayar", justify="right", no_wrap=True)
        tabel_kurang.add_column("Kurang", justify="right", no_wrap=True)
        for i, s in enumerate(rekap["kurang_bayar"], start=1):
            tabel_kurang.add_row(
                str(i),
                escape(s["nis"]),
                escape(s["nama"]),
                format_rupiah(s["total"]),
                format_rupiah(s["kekurangan"]),
            )
        console.print(tabel_kurang)

    tabel_belum = Table(
        title=f"Belum Bayar ({len(rekap['belum_bayar'])} siswa)",
        box=box.ROUNDED,
        expand=True,
        border_style="red",
    )
    tabel_belum.add_column("No", justify="right", width=4)
    tabel_belum.add_column("NIS", no_wrap=True)
    tabel_belum.add_column("Nama Siswa", overflow="fold")
    if not rekap["belum_bayar"]:
        tabel_belum.add_row("-", "-", "[dim]Tidak ada — semua sudah tercatat![/dim]")
    else:
        for i, s in enumerate(rekap["belum_bayar"], start=1):
            tabel_belum.add_row(str(i), escape(s["nis"]), escape(s["nama"]))
    console.print(tabel_belum)


def menu_rekap_ekspor() -> None:
    """Menu 5: Rekap Periode & Ekspor Laporan (integrasi modul exporter.py Teman 4)."""
    while True:
        _clear()
        _header("Rekap Periode & Ekspor Laporan", f"Folder output laporan: {DIR_LAPORAN}")
        daftar_periode = db.list_periode()
        if daftar_periode:
            console.print("[bold]Daftar Periode Tercatat:[/bold]")
            for idx, p in enumerate(daftar_periode, start=1):
                console.print(f"  [cyan]{idx}.[/cyan] {escape(p)}")
        else:
            _info("Belum ada periode pemasukan tercatat.", "yellow")

        console.print("\n[bold]Aksi Cepat:[/bold]")
        console.print("  [cyan]R.[/cyan] Ekspor seluruh riwayat transaksi ke CSV")
        console.print("  [red]0.[/red] Kembali ke Dashboard")
        pilih = _tanya("\nPilih nomor periode, ketik nama periode, R, atau 0: ")

        if pilih == "0":
            return
        if pilih.lower() == "r":
            try:
                path = exporter.ekspor_riwayat_csv()
                _info(f"Riwayat transaksi berhasil diekspor ke: {path}", "green")
            except Exception as exc:
                _info(f"Gagal mengekspor riwayat: {exc}", "red")
            _pause()
            continue

        if pilih.isdigit() and 1 <= int(pilih) <= len(daftar_periode):
            periode = daftar_periode[int(pilih) - 1]
        elif pilih:
            periode = pilih
        else:
            continue

        while True:
            _clear()
            _header("Rekap & Ekspor Periode", periode)
            _tampilkan_rekap_periode(periode)
            rekap_cek = db.get_rekap_periode(periode)
            if rekap_cek["kurang_bayar"]:
                _info(
                    "Catatan: modul ekspor (exporter.py) saat ini hanya mengekspor kategori Sudah Bayar dan Belum Bayar.",
                    "dim",
                )
            console.print("\n  [cyan]1.[/cyan] Ekspor Rekap Periode ke CSV")
            console.print("  [cyan]2.[/cyan] Ekspor Seluruh Riwayat Transaksi ke CSV")
            console.print("  [cyan]3.[/cyan] Ekspor Ringkasan Kas ke TXT")
            console.print("  [red]0.[/red] Kembali")
            aksi = _tanya("\nPilih aksi [0-3]: ")
            try:
                if aksi == "1":
                    path = exporter.ekspor_rekap_csv(periode)
                    _info(f"Rekap periode tersimpan di: {path}", "green")
                    _pause()
                elif aksi == "2":
                    path = exporter.ekspor_riwayat_csv()
                    _info(f"Riwayat transaksi tersimpan di: {path}", "green")
                    _pause()
                elif aksi == "3":
                    path = exporter.ekspor_ringkasan_txt(periode)
                    _info(f"Ringkasan kas tersimpan di: {path}", "green")
                    _pause()
                elif aksi == "0":
                    break
                else:
                    _info("Pilihan tidak dikenal.", "yellow")
                    _pause()
            except Exception as exc:
                _info(f"Gagal mengekspor laporan: {exc}", "red")
                _pause()


# ---------- Menu 6: Pengaturan Tarif Iuran ----------
def menu_tarif_iuran() -> None:
    """Lihat dan atur tarif iuran kas per periode (opsional)."""
    _clear()
    _header("Pengaturan Tarif Iuran", "Digunakan untuk menghitung status Kurang Bayar pada rekap periode")
    tarif_lama = db.get_tarif_iuran()
    teks_tarif = format_rupiah(tarif_lama) if tarif_lama is not None else "Belum diatur"
    console.print(f"Tarif iuran saat ini: [bold cyan]{teks_tarif}[/bold cyan]\n")

    if not _konfirmasi("Ingin mengubah/mengatur tarif iuran?", default=True):
        return

    tarif_baru = _input_nominal("Masukkan tarif iuran per periode (Rp)")
    if not _konfirmasi(f"Simpan tarif iuran sebesar {format_rupiah(tarif_baru)}?", default=True):
        _info("Perubahan tarif dibatalkan.", "yellow")
        _pause()
        return

    try:
        db.set_tarif_iuran(tarif_baru)
        _info(f"Tarif iuran berhasil disimpan: {format_rupiah(tarif_baru)}.", "green")
    except (ValueError, mysql.connector.Error) as exc:
        _info(f"Gagal menyimpan tarif: {format_error_db(exc)}", "red")
    _pause()


# ---------- Loop Utama ----------
def run() -> None:
    """Jalankan aplikasi KasKelas TUI."""
    while True:
        try:
            _clear()
            _tampilkan_dashboard()
            pilihan = _tanya("\nPilih menu [0-6]: ")

            if pilihan == "1":
                menu_anggota()
            elif pilihan == "2":
                menu_pemasukan()
            elif pilihan == "3":
                menu_pengeluaran()
            elif pilihan == "4":
                _clear()
                audit_menu.menu_audit()
            elif pilihan == "5":
                menu_rekap_ekspor()
            elif pilihan == "6":
                menu_tarif_iuran()
            elif pilihan == "0":
                _info("Terima kasih telah menggunakan KasKelas TUI!", "cyan")
                return
            else:
                _info("Pilihan tidak dikenal. Masukkan angka 0 sampai 6.", "yellow")
                _pause()
        except KeyboardInterrupt:
            console.print()
            _info("Kembali ke menu utama. Pilih 0 untuk keluar.", "yellow")
            _pause()
        except EOFError:
            console.print()
            _info("Input ditutup. Keluar dari KasKelas TUI.", "cyan")
            return
        except mysql.connector.Error as exc:
            console.print()
            console.print(
                Panel(
                    f"[bold red]Terjadi kesalahan database:[/bold red]\n{escape(format_error_db(exc))}",
                    border_style="red",
                    box=box.ROUNDED,
                )
            )
            _pause()
