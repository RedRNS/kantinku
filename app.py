"""KantinKu - aplikasi web pemesanan makanan kantin.

Backend Flask dengan REST API (/api). Tanpa database: seluruh data berada
pada dict Python bernama DATA yang dimuat saat server mulai. Perubahan hanya
hidup di memori dan kembali ke data awal setiap server dijalankan ulang.
"""
import copy
import os
import re
import threading

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# --------------------------------------------------------------------------
# Data awal (Kode 1 pada dokumen tugas). Tanpa database.
# --------------------------------------------------------------------------
DATA_AWAL = {
    'pengguna': {
        'U01': {'nama': 'Andi Pratama', 'email': 'andi@example.com',
                'peran': 'pembeli'},
        'U02': {'nama': 'Siti Rahma', 'email': 'siti@example.com',
                'peran': 'pembeli'},
        'U03': {'nama': 'Bu Sari', 'email': 'sari@example.com',
                'peran': 'penjual'},
        'U04': {'nama': 'Pak Budi', 'email': 'budi@example.com',
                'peran': 'penjual'},
        'U05': {'nama': 'Admin Kantin', 'email': 'admin@example.com',
                'peran': 'admin'},
    },
    'kios': {
        'K01': {'nama': 'Warung Bu Sari', 'lokasi': 'Kantin Barat',
                'id_pemilik': 'U03', 'buka': True},
        'K02': {'nama': 'Kedai Pak Budi', 'lokasi': 'Kantin Timur',
                'id_pemilik': 'U04', 'buka': True},
    },
    'menu': {
        'M01': {'id_kios': 'K01', 'nama': 'Nasi Ayam Geprek', 'harga': 15000,
                'stok': 28, 'kategori': 'makanan'},
        'M02': {'id_kios': 'K01', 'nama': 'Es Teh Manis', 'harga': 5000,
                'stok': 48, 'kategori': 'minuman'},
        'M03': {'id_kios': 'K02', 'nama': 'Mie Goreng Spesial',
                'harga': 13000, 'stok': 24, 'kategori': 'makanan'},
        'M04': {'id_kios': 'K02', 'nama': 'Jus Alpukat', 'harga': 12000,
                'stok': 19, 'kategori': 'minuman'},
    },
    'pesanan': {
        'P001': {'id_pengguna': 'U01', 'id_kios': 'K01', 'total': 40000,
                 'waktu_ambil': '12:15', 'status': 'diproses',
                 'items': [{'id_menu': 'M01', 'jumlah': 2, 'harga': 15000},
                           {'id_menu': 'M02', 'jumlah': 2, 'harga': 5000}]},
        'P002': {'id_pengguna': 'U02', 'id_kios': 'K02', 'total': 25000,
                 'waktu_ambil': '12:30', 'status': 'baru',
                 'items': [{'id_menu': 'M03', 'jumlah': 1, 'harga': 13000},
                           {'id_menu': 'M04', 'jumlah': 1, 'harga': 12000}]},
    },
}

DATA = copy.deepcopy(DATA_AWAL)
LOCK = threading.RLock()

PERAN = ('pembeli', 'penjual', 'admin')
KATEGORI = ('makanan', 'minuman')
URUTAN_STATUS = ('baru', 'diproses', 'siap', 'selesai')
RE_WAKTU = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
RE_EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')

app = Flask(__name__, static_folder=None)
app.json.ensure_ascii = False
app.json.sort_keys = False


def reset_data():
    """Kembalikan DATA ke kondisi awal (dipakai oleh tes)."""
    global DATA
    with LOCK:
        DATA = copy.deepcopy(DATA_AWAL)


# --------------------------------------------------------------------------
# Utilitas
# --------------------------------------------------------------------------
class ApiError(Exception):
    def __init__(self, kode, pesan):
        super().__init__(pesan)
        self.kode = kode
        self.pesan = pesan


@app.errorhandler(ApiError)
def tangani_api_error(e):
    return jsonify({'galat': e.pesan}), e.kode


@app.errorhandler(404)
def tangani_404(_e):
    return jsonify({'galat': 'Alamat tidak ditemukan'}), 404


@app.errorhandler(405)
def tangani_405(_e):
    return jsonify({'galat': 'Metode HTTP tidak diizinkan'}), 405


def body_json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(400, 'Isi permintaan harus berupa objek JSON')
    return data


def pengguna_aktif():
    """Pengguna dari header X-User-Id (pemilih akun di frontend)."""
    uid = request.headers.get('X-User-Id', '').strip()
    if not uid:
        raise ApiError(400, 'Header X-User-Id wajib diisi')
    user = DATA['pengguna'].get(uid)
    if user is None:
        raise ApiError(404, 'Pengguna %s tidak ditemukan' % uid)
    return uid, user


def wajib_peran(*peran):
    uid, user = pengguna_aktif()
    if user['peran'] not in peran:
        raise ApiError(403, 'Aksi ini hanya untuk peran: %s' % ', '.join(peran))
    return uid, user


def id_berikutnya(koleksi, awalan, lebar):
    angka = [int(k[len(awalan):]) for k in DATA[koleksi]
             if k.startswith(awalan) and k[len(awalan):].isdigit()]
    return '%s%0*d' % (awalan, lebar, (max(angka) if angka else 0) + 1)


def teks_wajib(body, kunci, label):
    nilai = body.get(kunci)
    if not isinstance(nilai, str) or not nilai.strip():
        raise ApiError(400, '%s wajib diisi' % label)
    return nilai.strip()


def int_positif(nilai, label, minimum):
    if isinstance(nilai, bool) or not isinstance(nilai, int):
        raise ApiError(400, '%s harus berupa bilangan bulat' % label)
    if nilai < minimum:
        raise ApiError(400, '%s minimal %d' % (label, minimum))
    return nilai


def bool_wajib(nilai, label):
    if not isinstance(nilai, bool):
        raise ApiError(400, '%s harus berupa true atau false' % label)
    return nilai


def kios_milik(user_id, id_kios):
    kios = DATA['kios'].get(id_kios)
    if kios is None:
        raise ApiError(404, 'Kios %s tidak ditemukan' % id_kios)
    if kios['id_pemilik'] != user_id:
        raise ApiError(403, 'Kios ini bukan milik Anda')
    return kios


def menu_dipesan(id_menu):
    return any(i['id_menu'] == id_menu
               for p in DATA['pesanan'].values() for i in p['items'])


def tampilan_pesanan(id_pesanan, p):
    """Pesanan beserta nama kios, nama pembeli, dan nama menu."""
    out = {'id': id_pesanan}
    out.update(copy.deepcopy(p))
    out['nama_pembeli'] = DATA['pengguna'].get(
        p['id_pengguna'], {}).get('nama', '-')
    out['nama_kios'] = DATA['kios'].get(p['id_kios'], {}).get('nama', '-')
    for item in out['items']:
        item['nama_menu'] = DATA['menu'].get(
            item['id_menu'], {}).get('nama', '-')
    return out


def tampilan_kios(id_kios, k):
    out = {'id': id_kios}
    out.update(k)
    out['nama_pemilik'] = DATA['pengguna'].get(
        k['id_pemilik'], {}).get('nama', '-')
    out['jumlah_menu'] = sum(1 for m in DATA['menu'].values()
                             if m['id_kios'] == id_kios)
    out['jumlah_menu_tersedia'] = sum(
        1 for m in DATA['menu'].values()
        if m['id_kios'] == id_kios and m['stok'] > 0)
    return out


def dengan_id(id_, data):
    out = {'id': id_}
    out.update(data)
    return out


# --------------------------------------------------------------------------
# Halaman frontend
# --------------------------------------------------------------------------
@app.route('/')
@app.route('/kios')
@app.route('/kios/<id_kios>')
@app.route('/pesanan')
@app.route('/penjual')
@app.route('/admin')
def halaman(**_kw):
    return send_from_directory(os.path.join(BASE_DIR, 'static'), 'index.html')


@app.route('/static/<path:nama>')
def berkas_statis(nama):
    return send_from_directory(os.path.join(BASE_DIR, 'static'), nama)


@app.route('/health')
def health():
    return jsonify({'status': 'ok'})


# --------------------------------------------------------------------------
# Pengguna  (/api/pengguna)
# GET daftar dan detail terbuka supaya pemilih akun bisa dimuat.
# POST, PUT, DELETE hanya admin.
# --------------------------------------------------------------------------
def validasi_pengguna(body, id_abaikan=None):
    nama = teks_wajib(body, 'nama', 'Nama')
    email = teks_wajib(body, 'email', 'Email').lower()
    if not RE_EMAIL.match(email):
        raise ApiError(400, 'Format email tidak valid')
    peran = body.get('peran')
    if peran not in PERAN:
        raise ApiError(400, 'Peran harus salah satu dari: %s' % ', '.join(PERAN))
    for uid, u in DATA['pengguna'].items():
        if uid != id_abaikan and u['email'].lower() == email:
            raise ApiError(409, 'Email %s sudah dipakai' % email)
    return {'nama': nama, 'email': email, 'peran': peran}


@app.get('/api/pengguna')
def pengguna_daftar():
    with LOCK:
        return jsonify([dengan_id(k, v) for k, v in DATA['pengguna'].items()])


@app.get('/api/pengguna/<id_>')
def pengguna_detail(id_):
    with LOCK:
        if id_ not in DATA['pengguna']:
            raise ApiError(404, 'Pengguna %s tidak ditemukan' % id_)
        return jsonify(dengan_id(id_, DATA['pengguna'][id_]))


@app.post('/api/pengguna')
def pengguna_buat():
    with LOCK:
        wajib_peran('admin')
        baru = validasi_pengguna(body_json())
        id_ = id_berikutnya('pengguna', 'U', 2)
        DATA['pengguna'][id_] = baru
        return jsonify(dengan_id(id_, baru)), 201


@app.put('/api/pengguna/<id_>')
def pengguna_ubah(id_):
    with LOCK:
        wajib_peran('admin')
        if id_ not in DATA['pengguna']:
            raise ApiError(404, 'Pengguna %s tidak ditemukan' % id_)
        baru = validasi_pengguna(body_json(), id_abaikan=id_)
        lama = DATA['pengguna'][id_]
        if lama['peran'] == 'penjual' and baru['peran'] != 'penjual':
            if any(k['id_pemilik'] == id_ for k in DATA['kios'].values()):
                raise ApiError(409, 'Peran tidak dapat diubah, pengguna '
                                    'masih memiliki kios')
        if lama['peran'] == 'pembeli' and baru['peran'] != 'pembeli':
            if any(p['id_pengguna'] == id_ for p in DATA['pesanan'].values()):
                raise ApiError(409, 'Peran tidak dapat diubah, pengguna '
                                    'masih memiliki pesanan')
        DATA['pengguna'][id_] = baru
        return jsonify(dengan_id(id_, baru))


@app.delete('/api/pengguna/<id_>')
def pengguna_hapus(id_):
    with LOCK:
        wajib_peran('admin')
        if id_ not in DATA['pengguna']:
            raise ApiError(404, 'Pengguna %s tidak ditemukan' % id_)
        if any(k['id_pemilik'] == id_ for k in DATA['kios'].values()):
            raise ApiError(409, 'Pengguna masih memiliki kios')
        if any(p['id_pengguna'] == id_ for p in DATA['pesanan'].values()):
            raise ApiError(409, 'Pengguna masih memiliki pesanan')
        del DATA['pengguna'][id_]
        return jsonify({'pesan': 'Pengguna %s dihapus' % id_})


# --------------------------------------------------------------------------
# Kios  (/api/kios)
# GET terbuka. POST, PUT, DELETE admin. PATCH buka atau tutup oleh pemilik.
# --------------------------------------------------------------------------
def validasi_kios(body):
    nama = teks_wajib(body, 'nama', 'Nama kios')
    lokasi = teks_wajib(body, 'lokasi', 'Lokasi')
    id_pemilik = body.get('id_pemilik')
    pemilik = DATA['pengguna'].get(id_pemilik) if isinstance(
        id_pemilik, str) else None
    if pemilik is None:
        raise ApiError(404, 'Pemilik %s tidak ditemukan' % id_pemilik)
    if pemilik['peran'] != 'penjual':
        raise ApiError(400, 'Pemilik kios harus berperan penjual')
    buka = bool_wajib(body.get('buka', True), 'Status buka')
    return {'nama': nama, 'lokasi': lokasi, 'id_pemilik': id_pemilik,
            'buka': buka}


@app.get('/api/kios')
def kios_daftar():
    with LOCK:
        hasil = [tampilan_kios(k, v) for k, v in DATA['kios'].items()]
        pemilik = request.args.get('id_pemilik')
        if pemilik:
            hasil = [k for k in hasil if k['id_pemilik'] == pemilik]
        return jsonify(hasil)


@app.get('/api/kios/<id_>')
def kios_detail(id_):
    with LOCK:
        if id_ not in DATA['kios']:
            raise ApiError(404, 'Kios %s tidak ditemukan' % id_)
        return jsonify(tampilan_kios(id_, DATA['kios'][id_]))


@app.post('/api/kios')
def kios_buat():
    with LOCK:
        wajib_peran('admin')
        baru = validasi_kios(body_json())
        id_ = id_berikutnya('kios', 'K', 2)
        DATA['kios'][id_] = baru
        return jsonify(tampilan_kios(id_, baru)), 201


@app.put('/api/kios/<id_>')
def kios_ubah(id_):
    with LOCK:
        wajib_peran('admin')
        if id_ not in DATA['kios']:
            raise ApiError(404, 'Kios %s tidak ditemukan' % id_)
        baru = validasi_kios(body_json())
        lama = DATA['kios'][id_]
        if baru['id_pemilik'] != lama['id_pemilik']:
            if any(p['id_kios'] == id_ for p in DATA['pesanan'].values()):
                raise ApiError(409, 'Pemilik tidak dapat diganti, kios sudah '
                                    'punya pesanan')
        DATA['kios'][id_] = baru
        return jsonify(tampilan_kios(id_, baru))


@app.patch('/api/kios/<id_>')
def kios_buka_tutup(id_):
    with LOCK:
        uid, _user = wajib_peran('penjual')
        kios = kios_milik(uid, id_)
        kios['buka'] = bool_wajib(body_json().get('buka'), 'Status buka')
        return jsonify(tampilan_kios(id_, kios))


@app.delete('/api/kios/<id_>')
def kios_hapus(id_):
    with LOCK:
        wajib_peran('admin')
        if id_ not in DATA['kios']:
            raise ApiError(404, 'Kios %s tidak ditemukan' % id_)
        if any(m['id_kios'] == id_ for m in DATA['menu'].values()):
            raise ApiError(409, 'Kios masih memiliki menu')
        if any(p['id_kios'] == id_ for p in DATA['pesanan'].values()):
            raise ApiError(409, 'Kios masih memiliki pesanan')
        del DATA['kios'][id_]
        return jsonify({'pesan': 'Kios %s dihapus' % id_})


# --------------------------------------------------------------------------
# Menu  (/api/menu)
# GET terbuka. POST, PUT, DELETE hanya penjual pemilik kios.
# --------------------------------------------------------------------------
def validasi_menu(body):
    id_kios = body.get('id_kios')
    if not isinstance(id_kios, str) or id_kios not in DATA['kios']:
        raise ApiError(404, 'Kios %s tidak ditemukan' % id_kios)
    nama = teks_wajib(body, 'nama', 'Nama menu')
    harga = int_positif(body.get('harga'), 'Harga', 1)
    stok = int_positif(body.get('stok'), 'Stok', 0)
    kategori = body.get('kategori')
    if kategori not in KATEGORI:
        raise ApiError(400, 'Kategori harus makanan atau minuman')
    return {'id_kios': id_kios, 'nama': nama, 'harga': harga, 'stok': stok,
            'kategori': kategori}


@app.get('/api/menu')
def menu_daftar():
    with LOCK:
        hasil = [dengan_id(k, v) for k, v in DATA['menu'].items()]
        id_kios = request.args.get('id_kios')
        if id_kios:
            hasil = [m for m in hasil if m['id_kios'] == id_kios]
        return jsonify(hasil)


@app.get('/api/menu/<id_>')
def menu_detail(id_):
    with LOCK:
        if id_ not in DATA['menu']:
            raise ApiError(404, 'Menu %s tidak ditemukan' % id_)
        return jsonify(dengan_id(id_, DATA['menu'][id_]))


@app.post('/api/menu')
def menu_buat():
    with LOCK:
        uid, _user = wajib_peran('penjual')
        baru = validasi_menu(body_json())
        kios_milik(uid, baru['id_kios'])
        id_ = id_berikutnya('menu', 'M', 2)
        DATA['menu'][id_] = baru
        return jsonify(dengan_id(id_, baru)), 201


@app.put('/api/menu/<id_>')
def menu_ubah(id_):
    with LOCK:
        uid, _user = wajib_peran('penjual')
        if id_ not in DATA['menu']:
            raise ApiError(404, 'Menu %s tidak ditemukan' % id_)
        lama = DATA['menu'][id_]
        kios_milik(uid, lama['id_kios'])
        baru = validasi_menu(body_json())
        kios_milik(uid, baru['id_kios'])
        if baru['id_kios'] != lama['id_kios'] and menu_dipesan(id_):
            raise ApiError(409, 'Menu yang sudah pernah dipesan tidak dapat '
                                'dipindah kios')
        DATA['menu'][id_] = baru
        return jsonify(dengan_id(id_, baru))


@app.delete('/api/menu/<id_>')
def menu_hapus(id_):
    with LOCK:
        uid, _user = wajib_peran('penjual')
        if id_ not in DATA['menu']:
            raise ApiError(404, 'Menu %s tidak ditemukan' % id_)
        kios_milik(uid, DATA['menu'][id_]['id_kios'])
        if menu_dipesan(id_):
            raise ApiError(409, 'Menu sudah pernah dipesan dan tidak dapat '
                                'dihapus, cukup kosongkan stoknya')
        del DATA['menu'][id_]
        return jsonify({'pesan': 'Menu %s dihapus' % id_})


# --------------------------------------------------------------------------
# Pesanan  (/api/pesanan)
# --------------------------------------------------------------------------
def boleh_lihat_pesanan(uid, user, p):
    if user['peran'] == 'admin':
        return True
    if user['peran'] == 'pembeli':
        return p['id_pengguna'] == uid
    kios = DATA['kios'].get(p['id_kios'])
    return kios is not None and kios['id_pemilik'] == uid


@app.get('/api/pesanan')
def pesanan_daftar():
    with LOCK:
        uid, user = pengguna_aktif()
        hasil = [(k, v) for k, v in DATA['pesanan'].items()
                 if boleh_lihat_pesanan(uid, user, v)]
        f_pengguna = request.args.get('id_pengguna')
        f_kios = request.args.get('id_kios')
        if f_pengguna:
            hasil = [(k, v) for k, v in hasil if v['id_pengguna'] == f_pengguna]
        if f_kios:
            hasil = [(k, v) for k, v in hasil if v['id_kios'] == f_kios]
        return jsonify([tampilan_pesanan(k, v) for k, v in hasil])


@app.get('/api/pesanan/<id_>')
def pesanan_detail(id_):
    with LOCK:
        uid, user = pengguna_aktif()
        p = DATA['pesanan'].get(id_)
        if p is None:
            raise ApiError(404, 'Pesanan %s tidak ditemukan' % id_)
        if not boleh_lihat_pesanan(uid, user, p):
            raise ApiError(403, 'Anda tidak berhak melihat pesanan ini')
        return jsonify(tampilan_pesanan(id_, p))


@app.post('/api/pesanan')
def pesanan_buat():
    """Buat Pesanan (F6). Semua pemeriksaan dijalankan lebih dulu, perubahan
    data baru dilakukan di akhir sehingga hasilnya semua berhasil atau tidak
    ada yang berubah sama sekali."""
    with LOCK:
        body = body_json()
        # 1. Pengguna: harus ada dan berperan pembeli
        uid, user = pengguna_aktif()
        if user['peran'] != 'pembeli':
            raise ApiError(403, 'Hanya pembeli yang dapat membuat pesanan')
        # 2. Kios: harus ada dan sedang buka
        id_kios = body.get('id_kios')
        kios = DATA['kios'].get(id_kios) if isinstance(id_kios, str) else None
        if kios is None:
            raise ApiError(404, 'Kios %s tidak ditemukan' % id_kios)
        if not kios['buka']:
            raise ApiError(409, 'Kios sedang tutup dan tidak menerima pesanan')
        # 3. Isian: waktu ambil HH:MM, items tidak kosong, jumlah bulat >= 1
        waktu = body.get('waktu_ambil')
        if not isinstance(waktu, str) or not RE_WAKTU.match(waktu):
            raise ApiError(400, 'Waktu ambil harus berformat HH:MM (00:00 '
                                'sampai 23:59)')
        items = body.get('items')
        if not isinstance(items, list) or not items:
            raise ApiError(400, 'Daftar item tidak boleh kosong')
        diminta = {}
        for item in items:
            if not isinstance(item, dict):
                raise ApiError(400, 'Setiap item harus berupa objek')
            id_menu = item.get('id_menu')
            if not isinstance(id_menu, str) or not id_menu:
                raise ApiError(400, 'id_menu pada item wajib diisi')
            jumlah = int_positif(item.get('jumlah'), 'Jumlah', 1)
            # baris dengan menu yang sama dijumlahkan dulu
            diminta[id_menu] = diminta.get(id_menu, 0) + jumlah
        # 4. Menu: milik kios yang dipesan dan stok cukup
        for id_menu, jumlah in diminta.items():
            menu = DATA['menu'].get(id_menu)
            if menu is None:
                raise ApiError(404, 'Menu %s tidak ditemukan' % id_menu)
            if menu['id_kios'] != id_kios:
                raise ApiError(409, 'Menu %s bukan milik kios %s'
                               % (id_menu, id_kios))
            if menu['stok'] < jumlah:
                raise ApiError(409, 'Stok %s tidak cukup (tersisa %d, diminta '
                                    '%d)' % (menu['nama'], menu['stok'],
                                             jumlah))
        # 5. Pesanan: stok dikurangi, harga disalin, total dihitung
        total = 0
        item_baru = []
        for id_menu, jumlah in diminta.items():
            menu = DATA['menu'][id_menu]
            menu['stok'] -= jumlah
            item_baru.append({'id_menu': id_menu, 'jumlah': jumlah,
                              'harga': menu['harga']})
            total += jumlah * menu['harga']
        id_ = id_berikutnya('pesanan', 'P', 3)
        DATA['pesanan'][id_] = {
            'id_pengguna': uid, 'id_kios': id_kios, 'total': total,
            'waktu_ambil': waktu, 'status': 'baru', 'items': item_baru}
        return jsonify(tampilan_pesanan(id_, DATA['pesanan'][id_])), 201


@app.patch('/api/pesanan/<id_>/status')
def pesanan_ubah_status(id_):
    with LOCK:
        uid, _user = wajib_peran('penjual')
        p = DATA['pesanan'].get(id_)
        if p is None:
            raise ApiError(404, 'Pesanan %s tidak ditemukan' % id_)
        kios_milik(uid, p['id_kios'])
        status_baru = body_json().get('status')
        if status_baru not in URUTAN_STATUS:
            raise ApiError(400, 'Status harus salah satu dari: %s'
                           % ', '.join(URUTAN_STATUS))
        idx = URUTAN_STATUS.index(p['status'])
        if idx + 1 >= len(URUTAN_STATUS):
            raise ApiError(409, 'Pesanan sudah selesai')
        if status_baru != URUTAN_STATUS[idx + 1]:
            raise ApiError(409, 'Status hanya boleh maju satu langkah: '
                                '%s menjadi %s' % (p['status'],
                                                   URUTAN_STATUS[idx + 1]))
        p['status'] = status_baru
        return jsonify(tampilan_pesanan(id_, p))


@app.delete('/api/pesanan/<id_>')
def pesanan_batalkan(id_):
    with LOCK:
        uid, _user = wajib_peran('pembeli')
        p = DATA['pesanan'].get(id_)
        if p is None:
            raise ApiError(404, 'Pesanan %s tidak ditemukan' % id_)
        if p['id_pengguna'] != uid:
            raise ApiError(403, 'Hanya pembeli pemilik pesanan yang boleh '
                                'membatalkannya')
        if p['status'] != 'baru':
            raise ApiError(409, 'Pesanan hanya dapat dibatalkan saat status '
                                'baru')
        for item in p['items']:
            menu = DATA['menu'].get(item['id_menu'])
            if menu is not None:
                menu['stok'] += item['jumlah']
        del DATA['pesanan'][id_]
        return jsonify({'pesan': 'Pesanan %s dibatalkan, stok dikembalikan'
                                 % id_})


if __name__ == '__main__':
    port = int(os.environ.get('PORT', '5000'))
    app.run(host='0.0.0.0', port=port, debug=False)
