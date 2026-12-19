"""Entry point aplikasi KasKelas TUI.

Penggunaan:
    python main.py             # Jalankan aplikasi TUI
    python main.py --init-db   # Buat database dan tabel dari sql/schema.sql
"""
from __future__ import annotations

import argparse
import sys

import mysql.connector
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from kaskelas import db

console = Console()


def _error_panel(judul: str, pesan: str) -> None:
    console.print(
        Panel(
            f"[bold red]{escape(judul)}[/bold red]\n{escape(pesan)}",
            border_style="red",
            expand=False,
        )
    )


def _jalankan_init_db() -> bool:
    try:
        db.init_db()
    except (ValueError, mysql.connector.Error) as exc:
        from kaskelas.tui import format_error_db

        _error_panel("Gagal menginisialisasi database", format_error_db(exc))
        return False
    console.print("[bold green]Database dan tabel KasKelas berhasil diinisialisasi.[/bold green]")
    return True


def _pastikan_db_siap() -> bool:
    """Pastikan koneksi & skema database siap sebelum membuka dashboard."""
    try:
        db.get_ringkasan_saldo()
        return True
    except mysql.connector.Error as exc:
        # 1049 = database belum ada, 1146 = tabel belum ada -> coba inisialisasi otomatis
        if getattr(exc, "errno", None) in (1049, 1146):
            console.print("[yellow]Database/tabel belum ditemukan. Menginisialisasi otomatis...[/yellow]")
            return _jalankan_init_db()
        from kaskelas.tui import format_error_db

        _error_panel(
            "Tidak dapat terhubung ke MySQL",
            f"{format_error_db(exc)}\nPastikan file .env sudah diatur sesuai .env.example dan MySQL aktif.",
        )
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KasKelas TUI — Manajemen Kas Kelas dengan QR Code")
    parser.add_argument(
        "--init-db",
        action="store_true",
        help="Buat database dan tabel berdasarkan sql/schema.sql lalu keluar.",
    )
    args = parser.parse_args(argv)

    if args.init_db:
        if _jalankan_init_db():
            console.print("[dim]Jalankan 'python main.py' untuk membuka aplikasi.[/dim]")
            return 0
        return 1

    if not _pastikan_db_siap():
        return 1

    from kaskelas import tui

    tui.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
