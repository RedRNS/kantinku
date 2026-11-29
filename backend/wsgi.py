"""Titik masuk WSGI untuk gunicorn: gunicorn --workers 1 --threads 8 wsgi:app

Data hidup di memori satu proses, jadi jumlah worker harus 1 (thread boleh banyak, kunci di dalam
aplikasi menjaga konsistensi). Menambah worker membuat tiap worker punya data sendiri.
"""
from kantinku import create_app

app = create_app()


if __name__ == "__main__":
    # Hanya untuk pengembangan lokal, misalnya di Windows yang tidak bisa menjalankan gunicorn.
    # threaded=True sudah aman karena kunci data berada di dalam aplikasi.
    import os

    app.run(host=os.environ.get("KANTINKU_HOST", "127.0.0.1"), port=int(os.environ.get("KANTINKU_PORT", "5000")), threaded=True)
