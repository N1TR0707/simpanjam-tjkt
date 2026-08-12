import os
from getpass import getpass

from app import app, db
from database import User


def create_admin():
    username = os.environ.get('ADMIN_USERNAME') or input('Username admin [admin]: ').strip() or 'admin'
    nama_lengkap = os.environ.get('ADMIN_NAME') or input('Nama lengkap [Administrator]: ').strip() or 'Administrator'
    password = os.environ.get('ADMIN_PASSWORD') or getpass('Password admin (minimal 8 karakter): ')

    if len(password) < 8:
        raise ValueError('Password admin minimal 8 karakter.')

    with app.app_context():
        if User.query.filter_by(username=username).first():
            print(f'Admin dengan username {username} sudah ada.')
            return

        admin = User(username=username, nama_lengkap=nama_lengkap, role='admin')
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        print(f'Admin {username} berhasil dibuat.')


if __name__ == '__main__':
    create_admin()
