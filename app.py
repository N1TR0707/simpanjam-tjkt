from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, send_file, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from database import db, Barang, Peminjam, Peminjaman, User, Kategori
from datetime import datetime, timedelta
from werkzeug.utils import secure_filename
from sqlalchemy import or_, func
from functools import wraps
import os
import io

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'ganti-secret-key-untuk-production')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///peminjaman.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['QR_FOLDER'] = 'static/qr'
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif'}

# Buat folder upload & qr jika belum ada
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['QR_FOLDER'], exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

db.init_app(app)

# Setup Login Manager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Silakan login terlebih dahulu.'
login_manager.login_message_category = 'warning'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# Decorator khusus admin
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            flash('Akses ditolak! Halaman ini khusus admin.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function


# Filter tanggal format Indonesia: "12 Agustus 2026"
BULAN_ID = ['', 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
            'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']


@app.template_filter('tanggal_id')
def tanggal_id_filter(tgl, jam=False):
    if not tgl:
        return '-'
    hasil = f'{tgl.day} {BULAN_ID[tgl.month]} {tgl.year}'
    if jam and hasattr(tgl, 'strftime'):
        hasil += f', {tgl.strftime("%H:%M")} WIB'
    return hasil


@app.template_filter('durasi_telat')
def durasi_telat_filter(tgl):
    if not tgl or tgl >= datetime.now():
        return 'Belum terlambat'
    total_menit = int((datetime.now() - tgl).total_seconds() // 60)
    hari, sisa_menit = divmod(total_menit, 1440)
    jam, menit = divmod(sisa_menit, 60)
    if hari > 0:
        return f'{hari} hari {jam} jam' if jam else f'{hari} hari'
    if jam > 0:
        return f'{jam} jam {menit} menit' if menit else f'{jam} jam'
    return f'{max(menit, 1)} menit'


def generate_qr(barang):
    """Generate QR code untuk barang, return filename."""
    import qrcode
    qr_data = f'SIMPANJAM-TJKT|{barang.kode}|{barang.nama}'
    filename = f'qr_{barang.kode}.png'
    filepath = os.path.join(app.config['QR_FOLDER'], filename)
    if not os.path.exists(filepath):
        img = qrcode.make(qr_data)
        img.save(filepath)
    return filename


def get_notifikasi():
    """Ambil data peminjaman yang jatuh tempo / lewat tempo."""
    now = datetime.now()
    besok = now + timedelta(days=1)
    aktif = Peminjaman.query.filter_by(status='Dipinjam').all()
    lewat_tempo = [p for p in aktif if p.tanggal_kembali_rencana < now]
    jatuh_tempo = [p for p in aktif if now <= p.tanggal_kembali_rencana <= besok]
    return lewat_tempo, jatuh_tempo


# === AUTH ROUTES ===
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            flash(f'Selamat datang, {user.nama_lengkap or user.username}!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('index'))
        flash('Username atau password salah!', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Anda telah logout.', 'info')
    return redirect(url_for('login'))


# === DASHBOARD ===
@app.route('/')
@login_required
def index():
    total_barang = Barang.query.count()
    total_peminjam = Peminjam.query.count()
    peminjaman_aktif = Peminjaman.query.filter_by(status='Dipinjam').count()
    lewat_tempo, jatuh_tempo = get_notifikasi()
    now = datetime.now()

    # Chart 1: Tren peminjaman 6 bulan terakhir
    tren_labels, tren_data = [], []
    for i in range(5, -1, -1):
        bulan_ke = now.month - i
        tahun_ke = now.year
        while bulan_ke <= 0:
            bulan_ke += 12
            tahun_ke -= 1
        awal = datetime(tahun_ke, bulan_ke, 1)
        akhir = datetime(tahun_ke + 1, 1, 1) if bulan_ke == 12 else datetime(tahun_ke, bulan_ke + 1, 1)
        jumlah = Peminjaman.query.filter(
            Peminjaman.tanggal_pinjam >= awal,
            Peminjaman.tanggal_pinjam < akhir).count()
        tren_labels.append(f'{BULAN_ID[bulan_ke][:3]} {tahun_ke}')
        tren_data.append(jumlah)

    # Chart 2: 5 barang paling sering dipinjam
    top_barang = db.session.query(
        Barang.nama, func.sum(Peminjaman.jumlah).label('total')
    ).join(Peminjaman).group_by(Barang.id)\
     .order_by(func.sum(Peminjaman.jumlah).desc()).limit(5).all()

    # Chart 3: Kelas/unit paling aktif meminjam
    top_kelas = db.session.query(
        Peminjam.kelas_unit, func.count(Peminjaman.id).label('total')
    ).join(Peminjaman).filter(Peminjam.kelas_unit.isnot(None))\
     .group_by(Peminjam.kelas_unit)\
     .order_by(func.count(Peminjaman.id).desc()).limit(5).all()

    return render_template('index.html',
                           total_barang=total_barang,
                           total_peminjam=total_peminjam,
                           peminjaman_aktif=peminjaman_aktif,
                           lewat_tempo=lewat_tempo,
                           jatuh_tempo=jatuh_tempo,
                           now=now,
                           tren_labels=tren_labels,
                           tren_data=tren_data,
                           top_barang_labels=[t[0] for t in top_barang],
                           top_barang_data=[int(t[1]) for t in top_barang],
                           top_kelas_labels=[k[0] for k in top_kelas],
                           top_kelas_data=[k[1] for k in top_kelas])


# === BARANG ROUTES ===
@app.route('/barang')
@login_required
def barang_list():
    q = request.args.get('q', '').strip()
    kategori_id = request.args.get('kategori', '').strip()
    query = Barang.query
    if q:
        query = query.filter(or_(Barang.nama.ilike(f'%{q}%'),
                                 Barang.kode.ilike(f'%{q}%')))
    if kategori_id:
        query = query.filter_by(kategori_id=int(kategori_id))
    barang = query.order_by(Barang.nama).all()
    kategori_list = Kategori.query.order_by(Kategori.nama).all()
    return render_template('barang.html', barang=barang,
                           kategori_list=kategori_list,
                           q=q, kategori_id=kategori_id)

@app.route('/barang/<int:id>')
@login_required
def barang_detail(id):
    barang = Barang.query.get_or_404(id)
    riwayat = Peminjaman.query.filter_by(barang_id=id)\
        .order_by(Peminjaman.tanggal_pinjam.desc()).all()
    if not barang.qr_code:
        barang.qr_code = generate_qr(barang)
        db.session.commit()
    return render_template('barang_detail.html', barang=barang, riwayat=riwayat)

@app.route('/barang/tambah', methods=['GET', 'POST'])
@login_required
def barang_tambah():
    kategori_list = Kategori.query.order_by(Kategori.nama).all()
    if request.method == 'POST':
        try:
            barang = Barang(
                kode=request.form.get('kode'),
                nama=request.form.get('nama'),
                kategori_id=request.form.get('kategori_id') or None,
                jumlah_total=int(request.form.get('jumlah_total', 0)),
                jumlah_tersedia=int(request.form.get('jumlah_total', 0)),
                kondisi=request.form.get('kondisi', 'Baik'),
                keterangan=request.form.get('keterangan')
            )
            # Upload gambar
            if 'gambar' in request.files:
                file = request.files['gambar']
                if file and file.filename and allowed_file(file.filename):
                    filename = secure_filename(f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}")
                    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                    barang.gambar = filename
            db.session.add(barang)
            db.session.commit()
            # Generate QR code
            barang.qr_code = generate_qr(barang)
            db.session.commit()
            flash('Barang berhasil ditambahkan!', 'success')
            return redirect(url_for('barang_list'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')
    return render_template('barang_form.html', kategori_list=kategori_list, barang=None)

@app.route('/barang/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def barang_edit(id):
    barang = Barang.query.get_or_404(id)
    kategori_list = Kategori.query.order_by(Kategori.nama).all()
    if request.method == 'POST':
        try:
            barang.kode = request.form.get('kode')
            barang.nama = request.form.get('nama')
            barang.kategori_id = request.form.get('kategori_id') or None
            jumlah_total_baru = int(request.form.get('jumlah_total', 0))
            selisih = jumlah_total_baru - barang.jumlah_total
            barang.jumlah_total = jumlah_total_baru
            barang.jumlah_tersedia += selisih
            barang.kondisi = request.form.get('kondisi', 'Baik')
            barang.keterangan = request.form.get('keterangan')
            # Upload gambar baru
            if 'gambar' in request.files:
                file = request.files['gambar']
                if file and file.filename and allowed_file(file.filename):
                    filename = secure_filename(f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}")
                    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                    barang.gambar = filename
            db.session.commit()
            flash('Barang berhasil diupdate!', 'success')
            return redirect(url_for('barang_list'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')
    return render_template('barang_form.html', barang=barang, kategori_list=kategori_list)

@app.route('/barang/hapus/<int:id>')
@login_required
def barang_hapus(id):
    barang = Barang.query.get_or_404(id)
    try:
        if barang.peminjaman_list:
            flash('Barang tidak bisa dihapus karena memiliki riwayat peminjaman!', 'danger')
            return redirect(url_for('barang_list'))
        db.session.delete(barang)
        db.session.commit()
        flash('Barang berhasil dihapus!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error: {str(e)}', 'danger')
    return redirect(url_for('barang_list'))

@app.route('/barang/label/<int:id>')
@login_required
def barang_label(id):
    barang = Barang.query.get_or_404(id)
    if not barang.qr_code:
        barang.qr_code = generate_qr(barang)
        db.session.commit()
    return render_template('barang_label.html', barang=barang)

@app.route('/barang/label-semua')
@login_required
def barang_label_semua():
    barang = Barang.query.order_by(Barang.kode).all()
    for b in barang:
        if not b.qr_code:
            b.qr_code = generate_qr(b)
    db.session.commit()
    return render_template('barang_label.html', barang_semua=barang, barang=None)


# === KATEGORI ROUTES ===
@app.route('/kategori')
@login_required
def kategori_list():
    kategori = Kategori.query.order_by(Kategori.nama).all()
    return render_template('kategori.html', kategori=kategori)

@app.route('/kategori/tambah', methods=['GET', 'POST'])
@login_required
def kategori_tambah():
    if request.method == 'POST':
        try:
            kategori = Kategori(
                nama=request.form.get('nama'),
                keterangan=request.form.get('keterangan')
            )
            db.session.add(kategori)
            db.session.commit()
            flash('Kategori berhasil ditambahkan!', 'success')
            return redirect(url_for('kategori_list'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')
    return render_template('kategori_form.html', kategori=None)

@app.route('/kategori/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def kategori_edit(id):
    kategori = Kategori.query.get_or_404(id)
    if request.method == 'POST':
        try:
            kategori.nama = request.form.get('nama')
            kategori.keterangan = request.form.get('keterangan')
            db.session.commit()
            flash('Kategori berhasil diupdate!', 'success')
            return redirect(url_for('kategori_list'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')
    return render_template('kategori_form.html', kategori=kategori)

@app.route('/kategori/hapus/<int:id>')
@login_required
def kategori_hapus(id):
    kategori = Kategori.query.get_or_404(id)
    try:
        db.session.delete(kategori)
        db.session.commit()
        flash('Kategori berhasil dihapus!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error: {str(e)}', 'danger')
    return redirect(url_for('kategori_list'))


# === PEMINJAM ROUTES ===
@app.route('/peminjam')
@login_required
def peminjam_list():
    q = request.args.get('q', '').strip()
    query = Peminjam.query
    if q:
        query = query.filter(or_(Peminjam.nama.ilike(f'%{q}%'),
                                 Peminjam.nis_nip.ilike(f'%{q}%'),
                                 Peminjam.kelas_unit.ilike(f'%{q}%')))
    peminjam = query.order_by(Peminjam.nama).all()
    return render_template('peminjam.html', peminjam=peminjam, q=q)

@app.route('/peminjam/tambah', methods=['GET', 'POST'])
@login_required
def peminjam_tambah():
    if request.method == 'POST':
        try:
            peminjam = Peminjam(
                nama=request.form.get('nama'),
                nis_nip=request.form.get('nis_nip'),
                kelas_unit=request.form.get('kelas_unit'),
                kontak=request.form.get('kontak'),
                alamat=request.form.get('alamat')
            )
            db.session.add(peminjam)
            db.session.commit()
            flash('Peminjam berhasil ditambahkan!', 'success')
            return redirect(url_for('peminjam_list'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')
    return render_template('peminjam_form.html', peminjam=None)

@app.route('/peminjam/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def peminjam_edit(id):
    peminjam = Peminjam.query.get_or_404(id)
    if request.method == 'POST':
        try:
            peminjam.nama = request.form.get('nama')
            peminjam.nis_nip = request.form.get('nis_nip')
            peminjam.kelas_unit = request.form.get('kelas_unit')
            peminjam.kontak = request.form.get('kontak')
            peminjam.alamat = request.form.get('alamat')
            db.session.commit()
            flash('Peminjam berhasil diupdate!', 'success')
            return redirect(url_for('peminjam_list'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')
    return render_template('peminjam_form.html', peminjam=peminjam)

@app.route('/peminjam/hapus/<int:id>')
@login_required
def peminjam_hapus(id):
    peminjam = Peminjam.query.get_or_404(id)
    try:
        if peminjam.peminjaman_list:
            flash('Peminjam tidak bisa dihapus karena memiliki riwayat peminjaman!', 'danger')
            return redirect(url_for('peminjam_list'))
        db.session.delete(peminjam)
        db.session.commit()
        flash('Peminjam berhasil dihapus!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error: {str(e)}', 'danger')
    return redirect(url_for('peminjam_list'))


# === PEMINJAMAN ROUTES ===
@app.route('/peminjaman')
@login_required
def peminjaman_list():
    peminjaman = Peminjaman.query.filter_by(status='Dipinjam')\
        .order_by(Peminjaman.tanggal_kembali_rencana).all()
    return render_template('peminjaman.html', peminjaman=peminjaman, now=datetime.now())

@app.route('/peminjaman/tambah', methods=['GET', 'POST'])
@login_required
def peminjaman_tambah():
    barang_list = Barang.query.filter(Barang.jumlah_tersedia > 0).order_by(Barang.nama).all()
    peminjam_list = Peminjam.query.order_by(Peminjam.nama).all()
    if request.method == 'POST':
        try:
            barang_id = int(request.form.get('barang_id'))
            jumlah = int(request.form.get('jumlah', 1))
            barang = Barang.query.get_or_404(barang_id)
            if jumlah > barang.jumlah_tersedia:
                flash(f'Stok tidak cukup! Tersedia: {barang.jumlah_tersedia}', 'danger')
                return render_template('peminjaman_form.html',
                                       barang_list=barang_list,
                                       peminjam_list=peminjam_list,
                                       barang_terpilih=barang_id)
            peminjaman = Peminjaman(
                barang_id=barang_id,
                peminjam_id=int(request.form.get('peminjam_id')),
                jumlah=jumlah,
                tanggal_kembali_rencana=datetime.strptime(
                    request.form.get('tanggal_kembali_rencana'), '%Y-%m-%dT%H:%M'),
                keterangan=request.form.get('keterangan')
            )
            barang.jumlah_tersedia -= jumlah
            db.session.add(peminjaman)
            db.session.commit()
            flash('Peminjaman berhasil dicatat!', 'success')
            return redirect(url_for('peminjaman_bukti', id=peminjaman.id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')
    barang_terpilih = request.args.get('barang_id', type=int)
    return render_template('peminjaman_form.html',
                           barang_list=barang_list,
                           peminjam_list=peminjam_list,
                           barang_terpilih=barang_terpilih)

@app.route('/peminjaman/kembali/<int:id>')
@login_required
def peminjaman_kembali(id):
    peminjaman = Peminjaman.query.get_or_404(id)
    try:
        sekarang = datetime.now()
        peminjaman.status = 'Dikembalikan'
        peminjaman.tanggal_kembali_aktual = sekarang
        peminjaman.barang.jumlah_tersedia += peminjaman.jumlah
        db.session.commit()
        if sekarang.date() > peminjaman.tanggal_kembali_rencana.date():
            hari = (sekarang.date() - peminjaman.tanggal_kembali_rencana.date()).days
            flash(f'Barang dikembalikan (terlambat {hari} hari dari jadwal).', 'warning')
        else:
            flash('Barang berhasil dikembalikan tepat waktu!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error: {str(e)}', 'danger')
    return redirect(url_for('peminjaman_list'))


# === HISTORY ===
@app.route('/history')
@login_required
def history():
    q = request.args.get('q', '').strip()
    status = request.args.get('status', '').strip()
    dari = request.args.get('dari', '').strip()
    sampai = request.args.get('sampai', '').strip()

    query = Peminjaman.query.join(Barang).join(Peminjam)
    if q:
        query = query.filter(or_(Barang.nama.ilike(f'%{q}%'),
                                 Peminjam.nama.ilike(f'%{q}%')))
    if status:
        query = query.filter(Peminjaman.status == status)
    if dari:
        query = query.filter(Peminjaman.tanggal_pinjam >= datetime.strptime(dari, '%Y-%m-%d'))
    if sampai:
        query = query.filter(Peminjaman.tanggal_pinjam <= datetime.strptime(sampai, '%Y-%m-%d') + timedelta(days=1))

    peminjaman = query.order_by(Peminjaman.tanggal_pinjam.desc()).all()
    return render_template('history.html', peminjaman=peminjaman,
                           q=q, status=status, dari=dari, sampai=sampai)


# === LAPORAN ===
@app.route('/laporan')
@login_required
def laporan():
    bulan = request.args.get('bulan', datetime.now().strftime('%Y-%m'))
    tahun, bln = map(int, bulan.split('-'))
    awal = datetime(tahun, bln, 1)
    if bln == 12:
        akhir = datetime(tahun + 1, 1, 1)
    else:
        akhir = datetime(tahun, bln + 1, 1)

    transaksi = Peminjaman.query.filter(
        Peminjaman.tanggal_pinjam >= awal,
        Peminjaman.tanggal_pinjam < akhir
    ).order_by(Peminjaman.tanggal_pinjam).all()

    nama_bulan = f'{BULAN_ID[bln]} {tahun}'
    return render_template('laporan.html', transaksi=transaksi,
                           bulan=bulan, nama_bulan=nama_bulan)

@app.route('/laporan/export')
@login_required
def laporan_export():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    bulan = request.args.get('bulan', datetime.now().strftime('%Y-%m'))
    tahun, bln = map(int, bulan.split('-'))
    awal = datetime(tahun, bln, 1)
    akhir = datetime(tahun + 1, 1, 1) if bln == 12 else datetime(tahun, bln + 1, 1)

    transaksi = Peminjaman.query.filter(
        Peminjaman.tanggal_pinjam >= awal,
        Peminjaman.tanggal_pinjam < akhir
    ).order_by(Peminjaman.tanggal_pinjam).all()

    wb = Workbook()
    ws = wb.active
    ws.title = 'Laporan Peminjaman'

    # Header
    ws.merge_cells('A1:I1')
    ws['A1'] = f'LAPORAN PEMINJAMAN BARANG - UNIT PRODUKSI TJKT'
    ws['A1'].font = Font(bold=True, size=14)
    ws['A1'].alignment = Alignment(horizontal='center')
    ws.merge_cells('A2:I2')
    ws['A2'] = f'Periode: {BULAN_ID[bln]} {tahun}'
    ws['A2'].alignment = Alignment(horizontal='center')

    headers = ['No', 'Tgl Pinjam', 'Kode', 'Barang', 'Jml', 'Peminjam',
               'Kelas/Unit', 'Rencana Kembali', 'Status']
    header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=4, column=col, value=h)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = header_fill

    for i, t in enumerate(transaksi, 1):
        ws.cell(row=4 + i, column=1, value=i)
        ws.cell(row=4 + i, column=2, value=t.tanggal_pinjam.strftime('%d/%m/%Y'))
        ws.cell(row=4 + i, column=3, value=t.barang.kode)
        ws.cell(row=4 + i, column=4, value=t.barang.nama)
        ws.cell(row=4 + i, column=5, value=t.jumlah)
        ws.cell(row=4 + i, column=6, value=t.peminjam.nama)
        ws.cell(row=4 + i, column=7, value=t.peminjam.kelas_unit or '-')
        ws.cell(row=4 + i, column=8, value=t.tanggal_kembali_rencana.strftime('%d/%m/%Y %H:%M WIB'))
        ws.cell(row=4 + i, column=9, value=t.status)

    # Lebar kolom
    widths = [5, 12, 10, 25, 6, 20, 12, 15, 14]
    for col, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + col)].width = w

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True,
                     download_name=f'laporan_peminjaman_{bulan}.xlsx')


# === USER MANAGEMENT (Admin only) ===
@app.route('/users')
@login_required
@admin_required
def users_list():
    users = User.query.order_by(User.username).all()
    return render_template('users.html', users=users)

@app.route('/users/tambah', methods=['GET', 'POST'])
@login_required
@admin_required
def users_tambah():
    if request.method == 'POST':
        try:
            username = request.form.get('username')
            if User.query.filter_by(username=username).first():
                flash('Username sudah digunakan!', 'danger')
                return redirect(url_for('users_tambah'))
            user = User(
                username=username,
                nama_lengkap=request.form.get('nama_lengkap'),
                role=request.form.get('role', 'petugas')
            )
            user.set_password(request.form.get('password'))
            db.session.add(user)
            db.session.commit()
            flash('User berhasil ditambahkan!', 'success')
            return redirect(url_for('users_list'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')
    return render_template('user_form.html', user=None)

@app.route('/users/hapus/<int:id>')
@login_required
@admin_required
def users_hapus(id):
    user = User.query.get_or_404(id)
    if user.id == current_user.id:
        flash('Tidak bisa menghapus akun sendiri!', 'danger')
        return redirect(url_for('users_list'))
    try:
        db.session.delete(user)
        db.session.commit()
        flash('User berhasil dihapus!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error: {str(e)}', 'danger')
    return redirect(url_for('users_list'))


# === GANTI PASSWORD ===
@app.route('/ganti-password', methods=['GET', 'POST'])
@login_required
def ganti_password():
    if request.method == 'POST':
        password_lama = request.form.get('password_lama')
        password_baru = request.form.get('password_baru')
        konfirmasi = request.form.get('konfirmasi')
        if not current_user.check_password(password_lama):
            flash('Password lama salah!', 'danger')
        elif password_baru != konfirmasi:
            flash('Konfirmasi password tidak cocok!', 'danger')
        elif len(password_baru) < 6:
            flash('Password baru minimal 6 karakter!', 'danger')
        else:
            current_user.set_password(password_baru)
            db.session.commit()
            flash('Password berhasil diganti!', 'success')
            return redirect(url_for('index'))
    return render_template('ganti_password.html')


# === BUKTI PEMINJAMAN (SURAT JALAN) ===
@app.route('/peminjaman/bukti/<int:id>')
@login_required
def peminjaman_bukti(id):
    p = Peminjaman.query.get_or_404(id)
    return render_template('bukti.html', p=p, petugas=current_user,
                           tanggal_cetak=datetime.now())


# === SCAN QR ===
@app.route('/scan')
@login_required
def scan():
    return render_template('scan.html')

@app.route('/api/scan/<kode>')
@login_required
def api_scan(kode):
    barang = Barang.query.filter_by(kode=kode).first()
    if not barang:
        return jsonify({'success': False, 'message': f'Barang dengan kode "{kode}" tidak ditemukan.'}), 404

    peminjaman_aktif = Peminjaman.query.filter_by(
        barang_id=barang.id, status='Dipinjam').all()

    return jsonify({
        'success': True,
        'barang': {
            'id': barang.id,
            'kode': barang.kode,
            'nama': barang.nama,
            'kondisi': barang.kondisi,
            'jumlah_tersedia': barang.jumlah_tersedia,
            'jumlah_total': barang.jumlah_total,
        },
        'peminjaman_aktif': [{
            'id': p.id,
            'peminjam': p.peminjam.nama,
            'jumlah': p.jumlah,
            'tanggal_kembali': p.tanggal_kembali_rencana.strftime('%d/%m/%Y'),
            'telat': p.tanggal_kembali_rencana < datetime.now(),
        } for p in peminjaman_aktif],
        'url_pinjam': url_for('peminjaman_tambah', barang_id=barang.id),
        'url_detail': url_for('barang_detail', id=barang.id),
    })


if __name__ == '__main__':
    app.run(debug=True)
