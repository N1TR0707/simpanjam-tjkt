from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    nama_lengkap = db.Column(db.String(100))
    role = db.Column(db.String(20), default='petugas')  # admin, petugas
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_admin(self):
        return self.role == 'admin'


class Kategori(db.Model):
    __tablename__ = 'kategori'
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(50), unique=True, nullable=False)
    keterangan = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Barang(db.Model):
    __tablename__ = 'barang'
    id = db.Column(db.Integer, primary_key=True)
    kode = db.Column(db.String(50), unique=True, nullable=False)
    nama = db.Column(db.String(100), nullable=False)
    kategori_id = db.Column(db.Integer, db.ForeignKey('kategori.id'))
    jumlah_total = db.Column(db.Integer, default=0)
    jumlah_tersedia = db.Column(db.Integer, default=0)
    kondisi = db.Column(db.String(50), default='Baik')
    gambar = db.Column(db.String(200))
    qr_code = db.Column(db.String(200))
    keterangan = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    kategori = db.relationship('Kategori', backref='barang_list')

class Peminjam(db.Model):
    __tablename__ = 'peminjam'
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(100), nullable=False)
    nis_nip = db.Column(db.String(50), unique=True)
    kelas_unit = db.Column(db.String(50))
    kontak = db.Column(db.String(50))
    alamat = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Peminjaman(db.Model):
    __tablename__ = 'peminjaman'
    id = db.Column(db.Integer, primary_key=True)
    barang_id = db.Column(db.Integer, db.ForeignKey('barang.id'), nullable=False)
    peminjam_id = db.Column(db.Integer, db.ForeignKey('peminjam.id'), nullable=False)
    jumlah = db.Column(db.Integer, nullable=False)
    tanggal_pinjam = db.Column(db.DateTime, default=datetime.utcnow)
    tanggal_kembali_rencana = db.Column(db.DateTime, nullable=False)
    tanggal_kembali_aktual = db.Column(db.DateTime)
    status = db.Column(db.String(20), default='Dipinjam')  # Dipinjam, Dikembalikan
    denda = db.Column(db.Integer, default=0)
    keterangan = db.Column(db.Text)

    barang = db.relationship('Barang', backref='peminjaman_list')
    peminjam = db.relationship('Peminjam', backref='peminjaman_list')
