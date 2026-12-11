CREATE TABLE IF NOT EXISTS anggota (
  id INT AUTO_INCREMENT PRIMARY KEY,
  kode_qr VARCHAR(32) NOT NULL UNIQUE,
  nis VARCHAR(32) NOT NULL UNIQUE,
  nama VARCHAR(120) NOT NULL,
  aktif TINYINT(1) NOT NULL DEFAULT 1,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS transaksi_kas (
  id INT AUTO_INCREMENT PRIMARY KEY,
  kode_trx VARCHAR(40) NOT NULL UNIQUE,
  anggota_id INT NULL,
  tipe ENUM('pemasukan','pengeluaran') NOT NULL,
  nominal DECIMAL(12,2) NOT NULL CHECK (nominal > 0),
  tanggal DATE NOT NULL,
  keterangan VARCHAR(255) NOT NULL,
  status ENUM('valid','dibatalkan') NOT NULL DEFAULT 'valid',
  catatan_audit VARCHAR(255) NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_transaksi_anggota FOREIGN KEY (anggota_id)
    REFERENCES anggota(id) ON DELETE RESTRICT,
  INDEX idx_anggota (anggota_id),
  INDEX idx_status_tipe (status, tipe),
  INDEX idx_tanggal (tanggal),
  INDEX idx_periode (keterangan)
) ENGINE=InnoDB;
