"""Menu Audit Transaksi (Teman 4). Versi mandiri, nanti disambung ke tui.py."""
from decimal import Decimal, InvalidOperation

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from kaskelas import db
from kaskelas.qr_utils import (QRScannerError, generate_qr_transaksi,
                               render_qr_ascii, scan_qr_webcam)

console = Console()


def _rupiah(nilai):
    return "Rp" + f"{Decimal(str(nilai)):,.0f}".replace(",", ".")


def _tunggu():
    input("\nTekan Enter untuk lanjut...")


def tampilkan_daftar(limit=10):
    """Daftar transaksi terbaru, supaya kode TRX mudah dilihat."""
    tabel = Table(title=f"{limit} Transaksi Terakhir")
    tabel.add_column("Kode TRX", no_wrap=True, min_width=17)
    tabel.add_column("Tanggal", no_wrap=True, min_width=17)
    tabel.add_column("Tipe", no_wrap=True, min_width=11)
    tabel.add_column("Nominal", no_wrap=True)
    tabel.add_column("Status", no_wrap=True)
    for t in db.list_transaksi(limit=limit):
        warna = "green" if t["status"] == "valid" else "red"
        tabel.add_row(escape(t["kode_trx"]), str(t["tanggal"]), t["tipe"],
                      _rupiah(t["nominal"]), f"[{warna}]{t['status']}[/{warna}]")
    console.print(tabel)


def tampilkan_detail(trx):
    """Detail lengkap satu transaksi."""
    tabel = Table(show_header=False, box=None, padding=(0, 2))
    tabel.add_column(style="bold cyan")
    tabel.add_column()
    warna = "green" if trx["status"] == "valid" else "red"
    siswa = f"{trx['nama']} ({trx['nis']})" if trx["nama"] else "-"
    # Catatan audit disimpan satu baris dipisah " | ", kita pecah per baris
    audit = (trx["catatan_audit"] or "-").replace(" | ", "\n")
    tabel.add_row("Kode TRX", escape(trx["kode_trx"]))
    tabel.add_row("Tanggal", str(trx["tanggal"]))
    tabel.add_row("Tipe", trx["tipe"])
    tabel.add_row("Siswa", escape(siswa))
    tabel.add_row("Nominal", _rupiah(trx["nominal"]))
    tabel.add_row("Keterangan", escape(trx["keterangan"]))
    tabel.add_row("Status", f"[{warna}]{trx['status']}[/{warna}]")
    tabel.add_row("Catatan Audit", escape(audit))
    console.print(Panel(tabel, title="Detail Transaksi", expand=False))


def cari_transaksi_interaktif():
    """Cari lewat scan QR atau ketik kode TRX. Mengembalikan dict atau None."""
    console.print("\n[bold]Cari transaksi[/bold]")
    console.print("  1. Scan QR bukti transaksi (webcam)")
    console.print("  2. Ketik kode TRX")
    console.print("  0. Kembali")
    pilihan = input("Pilih: ").strip()

    if pilihan == "1":
        try:
            kode = scan_qr_webcam()
        except QRScannerError as e:
            console.print(f"[red]{escape(str(e))}[/red]")
            kode = input("Ketik kode TRX secara manual: ").strip()
        else:
            if not kode:
                console.print("[yellow]Scan dibatalkan.[/yellow]")
                return None
    elif pilihan == "2":
        kode = input("Kode TRX: ").strip()
    else:
        return None

    if not kode:
        return None
    trx = db.cari_transaksi(kode)
    if not trx:
        console.print(f"[red]Transaksi '{escape(kode)}' tidak ditemukan.[/red]")
    return trx


def _batalkan(trx):
    alasan = input("Alasan pembatalan (wajib): ").strip()
    if not alasan:
        console.print("[red]Alasan wajib diisi. Dibatalkan.[/red]")
        return
    yakin = input(f"Yakin batalkan {trx['kode_trx']}? (y/n): ").strip().lower()
    if yakin != "y":
        console.print("[yellow]Tidak jadi dibatalkan.[/yellow]")
        return
    try:
        db.batalkan_transaksi(trx["kode_trx"], alasan)
        console.print("[green]Transaksi dibatalkan. Data tetap tersimpan.[/green]")
    except ValueError as e:
        console.print(f"[red]{escape(str(e))}[/red]")


def _koreksi(trx):
    console.print("Kosongkan lalu tekan Enter bila tidak ingin mengubah.")
    if trx["tipe"] == "pemasukan":
        console.print("[yellow]Perhatian: pada pemasukan, keterangan = nama periode. "
                      "Mengubahnya memindahkan pembayaran ke periode lain.[/yellow]")
    nominal_txt = input(f"Nominal baru (sekarang {_rupiah(trx['nominal'])}, "
                        "angka tanpa titik): ").strip()
    keterangan = input(f"Keterangan baru (sekarang: {trx['keterangan']}): ").strip()

    try:
        nominal = Decimal(nominal_txt) if nominal_txt else trx["nominal"]
    except InvalidOperation:
        console.print("[red]Nominal harus berupa angka.[/red]")
        return
    keterangan = keterangan or trx["keterangan"]

    if nominal == trx["nominal"] and keterangan == trx["keterangan"]:
        console.print("[yellow]Tidak ada yang berubah.[/yellow]")
        return
    alasan = input("Alasan koreksi (wajib): ").strip()
    if not alasan:
        console.print("[red]Alasan wajib diisi. Dibatalkan.[/red]")
        return
    try:
        db.koreksi_transaksi(trx["kode_trx"], nominal, keterangan, alasan)
        console.print("[green]Koreksi tersimpan beserta catatan audit.[/green]")
    except ValueError as e:
        console.print(f"[red]{escape(str(e))}[/red]")

def _cetak_qr(trx):
    """Buat file PNG QR bukti transaksi dan tampilkan juga di terminal."""
    try:
        path = generate_qr_transaksi(trx["kode_trx"], trx["nominal"],
                                     trx["tanggal"], trx["keterangan"])
        art = render_qr_ascii(trx["kode_trx"])
    except (ValueError, OSError) as e:
        console.print(f"[red]Gagal membuat QR: {escape(str(e))}[/red]")
        return
    console.print()
    console.print(Text(art, style="black on white"))
    console.print(f"[green]File QR disimpan di:[/green] {escape(str(path))}")
    _tunggu()

def _menu_transaksi(kode_trx):
    """Detail + pilihan batal/koreksi untuk satu transaksi."""
    while True:
        trx = db.cari_transaksi(kode_trx)  # ambil ulang agar selalu terbaru
        tampilkan_detail(trx)
        if trx["status"] != "valid":
            console.print("[yellow]Transaksi sudah dibatalkan, "
                          "tidak bisa diubah lagi.[/yellow]")
            _tunggu()
            return
                console.print("  1. Batalkan transaksi")
        console.print("  2. Koreksi transaksi")
        console.print("  3. Cetak/Generate QR bukti transaksi")
        console.print("  0. Kembali")
        pilihan = input("Pilih: ").strip()
        if pilihan == "1":
            _batalkan(trx)
        elif pilihan == "2":
            _koreksi(trx)
        elif pilihan == "3":
            _cetak_qr(trx)
        elif pilihan == "0":
            return
        else:
            console.print("[red]Pilihan tidak dikenal.[/red]")


def menu_audit():
    """Menu utama Audit Transaksi."""
    while True:
        console.print(Panel("MENU AUDIT TRANSAKSI", expand=False))
        console.print("  1. Cari transaksi (scan QR / kode TRX)")
        console.print("  2. Lihat 10 transaksi terakhir")
        console.print("  0. Kembali")
        pilihan = input("Pilih: ").strip()
        if pilihan == "1":
            trx = cari_transaksi_interaktif()
            if trx:
                _menu_transaksi(trx["kode_trx"])
        elif pilihan == "2":
            tampilkan_daftar()
            _tunggu()
        elif pilihan == "0":
            return
        else:
            console.print("[red]Pilihan tidak dikenal.[/red]")


if __name__ == "__main__":
    menu_audit()