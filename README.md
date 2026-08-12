# SIMPANJAM — Sistem Peminjaman Barang Unit Produksi TJKT

Web aplikasi untuk mengelola simpan pinjam barang/peralatan Unit Produksi TJKT (Teknik Jaringan Komputer dan Telekomunikasi).

## Fitur

- **Dashboard**: Monitoring barang, peminjam, peminjaman aktif + panel notifikasi jatuh tempo
- **Statistik Visual**: Grafik tren peminjaman 6 bulan, barang terpopuler, kelas paling aktif (Chart.js)
- **Notifikasi Jatuh Tempo**: Peringatan barang lewat tempo dan jatuh tempo hari ini/besok
- **Manajemen Barang**: Tambah, edit, hapus, upload foto, pencarian & filter kategori
- **Riwayat per Barang**: Detail barang beserta seluruh riwayat peminjamannya
- **QR Code Label**: Generate QR otomatis per barang, cetak label satuan atau massal
- **Scan QR via Kamera**: Scan label barang untuk langsung pinjam/kembalikan (html5-qrcode), dengan input manual sebagai cadangan
- **Bukti Peminjaman**: Surat jalan siap cetak dengan nomor dokumen, rincian barang, dan kolom tanda tangan
- **Manajemen Peminjam**: Data siswa/guru dengan pencarian
- **Peminjaman**: Catat pinjam & kembali, stok otomatis terupdate, catatan keterlambatan
- **Laporan Bulanan**: Rekap transaksi per bulan, export ke **Excel**, cetak langsung
- **Multi-User**: Role Admin & Petugas, ganti password, kelola user (khusus admin)
- **History**: Riwayat lengkap dengan filter tanggal, status, dan pencarian

## Teknologi

- Python 3.x + Flask
- SQLAlchemy + SQLite
- Bootstrap 5 + Font Awesome + Chart.js
- openpyxl (export Excel), qrcode (QR label), html5-qrcode (scan via kamera)

## Instalasi

```bash
cd aplikasi-peminjaman
pip install -r requirements.txt
python app.py
```

Akses: `http://127.0.0.1:5000`

## Membuat Akun Admin

Setelah aplikasi dijalankan pertama kali, buat akun admin secara interaktif:

```bash
python create_admin.py
```

Masukkan username, nama lengkap, dan password minimal 8 karakter. Password tidak disimpan di dalam kode atau repository.

## Cara Penggunaan

1. **Tambah Barang** — Menu Barang → Tambah Barang. QR code dibuat otomatis.
2. **Cetak Label QR** — Menu Barang → "Cetak Semua Label QR" atau ikon QR per barang.
3. **Tambah Peminjam** — Menu Peminjam → isi NIS/NIP, kelas/unit.
4. **Buat Peminjaman** — Menu Peminjaman → pilih barang & peminjam. Stok berkurang otomatis. Setelah simpan, bukti peminjaman otomatis terbuka dan siap dicetak.
5. **Scan QR** — Menu Scan QR → arahkan kamera ke label barang → langsung bisa buat peminjaman atau proses pengembalian.
6. **Pengembalian** — Menu Peminjaman → tombol "Kembali". Keterlambatan tercatat otomatis.
7. **Laporan** — Menu Laporan → pilih bulan → Export Excel atau Cetak.

> **Catatan Scan QR**: Akses kamera butuh HTTPS atau `localhost`. Jika diakses lewat IP jaringan tanpa HTTPS, gunakan input kode manual di halaman yang sama.

## Struktur Folder

```
aplikasi-peminjaman/
├── app.py                 # Main application
├── database.py            # Database models
├── create_admin.py        # Script buat akun admin
├── requirements.txt
├── instance/peminjaman.db # Database SQLite
├── static/
│   ├── uploads/           # Foto barang
│   └── qr/                # QR code barang (auto-generated)
└── templates/             # HTML templates
```

## Troubleshooting

- **ModuleNotFoundError** → `pip install -r requirements.txt`
- **Port dipakai** → ubah `app.run(debug=True, port=5001)`
- **Reset database** → hapus `instance/peminjaman.db`, lalu jalankan `python create_admin.py`

## Lisensi

Free to use untuk keperluan pendidikan.
