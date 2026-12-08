"""Titik masuk WSGI untuk gunicorn: gunicorn --workers 1 --threads 8 wsgi:app

Data hidup di memori satu proses, jadi jumlah worker harus 1 (thread boleh banyak, kunci di dalam
aplikasi menjaga konsistensi). Menambah worker membuat tiap worker punya data sendiri.

Konfigurasi dibaca dari variabel lingkungan KANTINKU_* (lihat kantinku/konfigurasi.py dan .env.example).
Berkas .env hanya dimuat untuk pengembangan: otomatis saat dijalankan sebagai skrip (python backend/wsgi.py), atau bila
KANTINKU_ENV_FILE menunjuknya (scripts/run_local.sh melakukannya). Di server, tanpa KANTINKU_ENV_FILE, berkas .env diabaikan.
"""
from kantinku import create_app, konfigurasi

konfigurasi.muat_dotenv(pakai_bawaan=__name__ == "__main__")
app = create_app()


if __name__ == "__main__":
    # Hanya untuk pengembangan lokal, misalnya di Windows yang tidak bisa menjalankan gunicorn.
    # threaded=True sudah aman karena kunci data berada di dalam aplikasi.
    cfg = konfigurasi.baca()
    app.run(host=cfg["HOST"], port=cfg["PORT"], threaded=True)
