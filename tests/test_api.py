"""Tes otomatis API KantinKu. Jalankan: python -m pytest -v  (atau python tests/test_api.py)"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as kantin  # noqa: E402


def H(uid):
    return {'X-User-Id': uid}


class Dasar(unittest.TestCase):
    def setUp(self):
        kantin.reset_data()
        self.c = kantin.app.test_client()


class TestPesanan(Dasar):
    def test_contoh_dokumen_p003(self):
        """Siti (U02) pesan 1 M01 dan 3 M02 dari K01 jam 12:45 = Rp30.000."""
        r = self.c.post('/api/pesanan', headers=H('U02'), json={
            'id_kios': 'K01', 'waktu_ambil': '12:45',
            'items': [{'id_menu': 'M01', 'jumlah': 1},
                      {'id_menu': 'M02', 'jumlah': 3}]})
        self.assertEqual(r.status_code, 201)
        j = r.get_json()
        self.assertEqual(j['id'], 'P003')
        self.assertEqual(j['total'], 30000)
        self.assertEqual(j['status'], 'baru')
        self.assertEqual(kantin.DATA['menu']['M01']['stok'], 27)
        self.assertEqual(kantin.DATA['menu']['M02']['stok'], 45)

    def test_stok_kurang_409_dan_tidak_ada_yang_berubah(self):
        kantin.DATA['menu']['M02']['stok'] = 2
        r = self.c.post('/api/pesanan', headers=H('U02'), json={
            'id_kios': 'K01', 'waktu_ambil': '12:45',
            'items': [{'id_menu': 'M01', 'jumlah': 1},
                      {'id_menu': 'M02', 'jumlah': 3}]})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(kantin.DATA['menu']['M01']['stok'], 28)  # utuh
        self.assertEqual(kantin.DATA['menu']['M02']['stok'], 2)
        self.assertNotIn('P003', kantin.DATA['pesanan'])

    def test_baris_menu_sama_dijumlahkan(self):
        kantin.DATA['menu']['M02']['stok'] = 4
        r = self.c.post('/api/pesanan', headers=H('U01'), json={
            'id_kios': 'K01', 'waktu_ambil': '12:00',
            'items': [{'id_menu': 'M02', 'jumlah': 3},
                      {'id_menu': 'M02', 'jumlah': 3}]})
        self.assertEqual(r.status_code, 409)

    def test_validasi_400(self):
        base = {'id_kios': 'K01', 'waktu_ambil': '12:45',
                'items': [{'id_menu': 'M01', 'jumlah': 1}]}
        for ubah in ({'waktu_ambil': '25:00'}, {'waktu_ambil': '1245'},
                     {'items': []},
                     {'items': [{'id_menu': 'M01', 'jumlah': 0}]},
                     {'items': [{'id_menu': 'M01', 'jumlah': 1.5}]},
                     {'items': [{'id_menu': 'M01', 'jumlah': True}]}):
            body = dict(base, **ubah)
            r = self.c.post('/api/pesanan', headers=H('U01'), json=body)
            self.assertEqual(r.status_code, 400, ubah)

    def test_kios_tutup_409(self):
        kantin.DATA['kios']['K01']['buka'] = False
        r = self.c.post('/api/pesanan', headers=H('U01'), json={
            'id_kios': 'K01', 'waktu_ambil': '12:45',
            'items': [{'id_menu': 'M01', 'jumlah': 1}]})
        self.assertEqual(r.status_code, 409)

    def test_menu_bukan_milik_kios_409(self):
        r = self.c.post('/api/pesanan', headers=H('U01'), json={
            'id_kios': 'K01', 'waktu_ambil': '12:45',
            'items': [{'id_menu': 'M03', 'jumlah': 1}]})
        self.assertEqual(r.status_code, 409)

    def test_bukan_pembeli_403_tanpa_header_400_tak_dikenal_404(self):
        body = {'id_kios': 'K01', 'waktu_ambil': '12:45',
                'items': [{'id_menu': 'M01', 'jumlah': 1}]}
        self.assertEqual(self.c.post('/api/pesanan', headers=H('U03'),
                                     json=body).status_code, 403)
        self.assertEqual(self.c.post('/api/pesanan', json=body).status_code,
                         400)
        self.assertEqual(self.c.post('/api/pesanan', headers=H('U99'),
                                     json=body).status_code, 404)

    def test_batalkan_mengembalikan_stok(self):
        r = self.c.post('/api/pesanan', headers=H('U02'), json={
            'id_kios': 'K01', 'waktu_ambil': '12:45',
            'items': [{'id_menu': 'M01', 'jumlah': 1},
                      {'id_menu': 'M02', 'jumlah': 3}]})
        pid = r.get_json()['id']
        r = self.c.delete('/api/pesanan/' + pid, headers=H('U02'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(kantin.DATA['menu']['M01']['stok'], 28)
        self.assertEqual(kantin.DATA['menu']['M02']['stok'], 48)
        self.assertNotIn(pid, kantin.DATA['pesanan'])

    def test_batalkan_aturan(self):
        # P001 berstatus diproses, tidak boleh dibatalkan
        self.assertEqual(self.c.delete('/api/pesanan/P001',
                                       headers=H('U01')).status_code, 409)
        # P002 milik U02, U01 tidak berhak
        self.assertEqual(self.c.delete('/api/pesanan/P002',
                                       headers=H('U01')).status_code, 403)
        self.assertEqual(self.c.delete('/api/pesanan/P999',
                                       headers=H('U01')).status_code, 404)

    def test_status_maju_satu_langkah(self):
        url = '/api/pesanan/P001/status'
        # lompat dua langkah ditolak
        self.assertEqual(self.c.patch(url, headers=H('U03'),
                                      json={'status': 'selesai'}).status_code,
                         409)
        # mundur ditolak
        self.assertEqual(self.c.patch(url, headers=H('U03'),
                                      json={'status': 'baru'}).status_code, 409)
        # status ngawur 400
        self.assertEqual(self.c.patch(url, headers=H('U03'),
                                      json={'status': 'x'}).status_code, 400)
        # penjual kios lain 403
        self.assertEqual(self.c.patch(url, headers=H('U04'),
                                      json={'status': 'siap'}).status_code, 403)
        # pembeli 403
        self.assertEqual(self.c.patch(url, headers=H('U01'),
                                      json={'status': 'siap'}).status_code, 403)
        # benar
        r = self.c.patch(url, headers=H('U03'), json={'status': 'siap'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['status'], 'siap')
        r = self.c.patch(url, headers=H('U03'), json={'status': 'selesai'})
        self.assertEqual(r.get_json()['status'], 'selesai')
        self.assertEqual(self.c.patch(url, headers=H('U03'),
                                      json={'status': 'selesai'}).status_code,
                         409)

    def test_visibilitas_pesanan(self):
        ids = lambda uid: sorted(p['id'] for p in self.c.get(
            '/api/pesanan', headers=H(uid)).get_json())
        self.assertEqual(ids('U01'), ['P001'])
        self.assertEqual(ids('U02'), ['P002'])
        self.assertEqual(ids('U03'), ['P001'])
        self.assertEqual(ids('U04'), ['P002'])
        self.assertEqual(ids('U05'), ['P001', 'P002'])
        self.assertEqual(self.c.get('/api/pesanan/P002',
                                    headers=H('U01')).status_code, 403)
        j = self.c.get('/api/pesanan/P001', headers=H('U01')).get_json()
        self.assertEqual(j['nama_kios'], 'Warung Bu Sari')
        self.assertEqual(j['nama_pembeli'], 'Andi Pratama')
        self.assertEqual(j['items'][0]['nama_menu'], 'Nasi Ayam Geprek')


class TestPengguna(Dasar):
    def test_crud(self):
        r = self.c.post('/api/pengguna', headers=H('U05'), json={
            'nama': 'Dewi', 'email': 'dewi@example.com', 'peran': 'pembeli'})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()['id'], 'U06')
        r = self.c.put('/api/pengguna/U06', headers=H('U05'), json={
            'nama': 'Dewi S', 'email': 'dewi@example.com', 'peran': 'pembeli'})
        self.assertEqual(r.get_json()['nama'], 'Dewi S')
        self.assertEqual(self.c.get('/api/pengguna/U06').get_json()['nama'],
                         'Dewi S')
        self.assertEqual(self.c.delete('/api/pengguna/U06',
                                       headers=H('U05')).status_code, 200)
        self.assertEqual(self.c.get('/api/pengguna/U06').status_code, 404)

    def test_aturan(self):
        # bukan admin
        self.assertEqual(self.c.post('/api/pengguna', headers=H('U01'), json={
            'nama': 'X', 'email': 'x@example.com',
            'peran': 'pembeli'}).status_code, 403)
        # email kembar 409
        self.assertEqual(self.c.post('/api/pengguna', headers=H('U05'), json={
            'nama': 'X', 'email': 'ANDI@example.com',
            'peran': 'pembeli'}).status_code, 409)
        # peran tidak valid 400, email tidak valid 400
        self.assertEqual(self.c.post('/api/pengguna', headers=H('U05'), json={
            'nama': 'X', 'email': 'x@example.com',
            'peran': 'dosen'}).status_code, 400)
        self.assertEqual(self.c.post('/api/pengguna', headers=H('U05'), json={
            'nama': 'X', 'email': 'bukan-email',
            'peran': 'pembeli'}).status_code, 400)
        # hapus pemilik kios dan pembeli beserta pesanan ditolak
        self.assertEqual(self.c.delete('/api/pengguna/U03',
                                       headers=H('U05')).status_code, 409)
        self.assertEqual(self.c.delete('/api/pengguna/U01',
                                       headers=H('U05')).status_code, 409)
        self.assertEqual(self.c.delete('/api/pengguna/U99',
                                       headers=H('U05')).status_code, 404)


class TestKios(Dasar):
    def test_crud_admin(self):
        r = self.c.post('/api/kios', headers=H('U05'), json={
            'nama': 'Kios Baru', 'lokasi': 'Kantin Utara',
            'id_pemilik': 'U03'})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()['id'], 'K03')
        self.assertTrue(r.get_json()['buka'])
        r = self.c.put('/api/kios/K03', headers=H('U05'), json={
            'nama': 'Kios B', 'lokasi': 'Utara', 'id_pemilik': 'U04',
            'buka': False})
        self.assertEqual(r.get_json()['nama'], 'Kios B')
        self.assertEqual(self.c.delete('/api/kios/K03',
                                       headers=H('U05')).status_code, 200)

    def test_pemilik_harus_penjual(self):
        self.assertEqual(self.c.post('/api/kios', headers=H('U05'), json={
            'nama': 'X', 'lokasi': 'Y', 'id_pemilik': 'U01'}).status_code, 400)
        self.assertEqual(self.c.post('/api/kios', headers=H('U05'), json={
            'nama': 'X', 'lokasi': 'Y', 'id_pemilik': 'U99'}).status_code, 404)

    def test_hapus_kios_dengan_menu_ditolak(self):
        self.assertEqual(self.c.delete('/api/kios/K01',
                                       headers=H('U05')).status_code, 409)

    def test_buka_tutup_oleh_pemilik(self):
        r = self.c.patch('/api/kios/K01', headers=H('U03'), json={'buka': False})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()['buka'])
        self.assertEqual(self.c.patch('/api/kios/K01', headers=H('U04'),
                                      json={'buka': True}).status_code, 403)
        self.assertEqual(self.c.patch('/api/kios/K01', headers=H('U03'),
                                      json={'buka': 'ya'}).status_code, 400)

    def test_baca_terbuka(self):
        j = self.c.get('/api/kios').get_json()
        self.assertEqual(len(j), 2)
        self.assertEqual(j[0]['jumlah_menu'], 2)
        self.assertEqual(self.c.get('/api/kios/K99').status_code, 404)


class TestMenu(Dasar):
    def test_crud_dan_filter(self):
        r = self.c.post('/api/menu', headers=H('U03'), json={
            'id_kios': 'K01', 'nama': 'Soto', 'harga': 12000, 'stok': 10,
            'kategori': 'makanan'})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()['id'], 'M05')
        self.assertEqual(len(self.c.get('/api/menu?id_kios=K01').get_json()), 3)
        r = self.c.put('/api/menu/M05', headers=H('U03'), json={
            'id_kios': 'K01', 'nama': 'Soto Ayam', 'harga': 13000, 'stok': 5,
            'kategori': 'makanan'})
        self.assertEqual(r.get_json()['harga'], 13000)
        self.assertEqual(self.c.delete('/api/menu/M05',
                                       headers=H('U03')).status_code, 200)

    def test_validasi(self):
        base = {'id_kios': 'K01', 'nama': 'Soto', 'harga': 12000, 'stok': 10,
                'kategori': 'makanan'}
        for ubah in ({'harga': 0}, {'harga': -1}, {'harga': '12000'},
                     {'stok': -1}, {'kategori': 'dessert'}, {'nama': ' '}):
            r = self.c.post('/api/menu', headers=H('U03'), json=dict(base, **ubah))
            self.assertEqual(r.status_code, 400, ubah)

    def test_kepemilikan(self):
        # U04 tidak boleh menambah menu ke K01 dan mengubah M01
        self.assertEqual(self.c.post('/api/menu', headers=H('U04'), json={
            'id_kios': 'K01', 'nama': 'X', 'harga': 1000, 'stok': 1,
            'kategori': 'makanan'}).status_code, 403)
        self.assertEqual(self.c.put('/api/menu/M01', headers=H('U04'), json={
            'id_kios': 'K01', 'nama': 'X', 'harga': 1000, 'stok': 1,
            'kategori': 'makanan'}).status_code, 403)
        # pembeli 403
        self.assertEqual(self.c.delete('/api/menu/M01',
                                       headers=H('U01')).status_code, 403)

    def test_menu_sudah_dipesan_tak_boleh_dihapus_atau_dipindah(self):
        self.assertEqual(self.c.delete('/api/menu/M01',
                                       headers=H('U03')).status_code, 409)
        self.assertEqual(self.c.delete('/api/menu/M02',
                                       headers=H('U03')).status_code, 409)
        # pindah kios: U03 hanya punya K01, jadi buat dulu K03 milik U03
        self.c.post('/api/kios', headers=H('U05'), json={
            'nama': 'K3', 'lokasi': 'L', 'id_pemilik': 'U03'})
        r = self.c.put('/api/menu/M01', headers=H('U03'), json={
            'id_kios': 'K03', 'nama': 'Nasi Ayam Geprek', 'harga': 15000,
            'stok': 28, 'kategori': 'makanan'})
        self.assertEqual(r.status_code, 409)
        # stok boleh dikosongkan
        r = self.c.put('/api/menu/M01', headers=H('U03'), json={
            'id_kios': 'K01', 'nama': 'Nasi Ayam Geprek', 'harga': 15000,
            'stok': 0, 'kategori': 'makanan'})
        self.assertEqual(r.status_code, 200)

    def test_kenaikan_harga_tidak_mengubah_total_pesanan_lama(self):
        self.c.put('/api/menu/M01', headers=H('U03'), json={
            'id_kios': 'K01', 'nama': 'Nasi Ayam Geprek', 'harga': 99000,
            'stok': 28, 'kategori': 'makanan'})
        j = self.c.get('/api/pesanan/P001', headers=H('U01')).get_json()
        self.assertEqual(j['total'], 40000)
        self.assertEqual(j['items'][0]['harga'], 15000)


class TestHalaman(Dasar):
    def test_rute_halaman_dan_health(self):
        self.assertEqual(self.c.get('/health').get_json(), {'status': 'ok'})
        for url in ('/', '/kios', '/kios/K01', '/pesanan', '/penjual',
                    '/admin'):
            r = self.c.get(url)
            self.assertEqual(r.status_code, 200, url)
            r.close()
        self.assertEqual(self.c.get('/api/tidak-ada').status_code, 404)


if __name__ == '__main__':
    unittest.main(verbosity=2)
