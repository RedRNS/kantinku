"""python -m kantinku: mencetak konfigurasi yang sedang aktif beserta asal tiap nilai (rahasia ditutup).

Dijalankan dari folder backend. Berguna untuk memeriksa nilai apa yang akan dipakai aplikasi sebelum menyalakannya.
"""
from .konfigurasi import main

raise SystemExit(main())
