"""KantinKu: REST API pemesanan makanan kantin kampus (Flask, data disimpan di memori proses)."""
from __future__ import annotations

import logging
import os
import secrets
import socket
import threading
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from . import logika as L
from .api import bp
from .auth import Penerbit
from .seed import buat_data_awal

__all__ = ["create_app"]

PESAN_HTTP = {
    400: "permintaan tidak valid",
    404: "rute tidak ditemukan",
    405: "metode HTTP tidak diizinkan untuk rute ini",
    413: "isi permintaan terlalu besar",
}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Toko:
    """Satu-satunya tempat data hidup. Kunci menjamin satu permintaan selesai dulu sebelum yang lain menyentuh data."""

    def __init__(self, data, penerbit, instance):
        self.data = data
        self.kunci = threading.RLock()
        self.penerbit = penerbit
        self.instance = instance


def _env(nama, bawaan=None):
    return os.environ.get("KANTINKU_" + nama, bawaan)


def _baca_konfigurasi(config):
    cfg = {
        "SECRET_KEY": _env("SECRET_KEY"),
        "TOKEN_TTL": int(_env("TOKEN_TTL", "28800")),
        "CORS_ORIGINS": _env("CORS_ORIGINS", ""),
        "SEED_PASSWORD": _env("SEED_PASSWORD", "kantinku123"),
        "HASH_METHOD": _env("HASH_METHOD", "scrypt"),
        "SERVE_FRONTEND": _env("SERVE_FRONTEND", "0") == "1",
        "FRONTEND_DIR": _env("FRONTEND_DIR", str(Path(__file__).resolve().parents[2] / "frontend")),
        "INSTANCE": _env("INSTANCE_ID") or socket.gethostname(),
    }
    cfg.update(config or {})
    return cfg


def create_app(config=None):
    """Membuat aplikasi. Argumen config (dict) menimpa variabel lingkungan KANTINKU_*."""
    cfg = _baca_konfigurasi(config)
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    kunci = cfg["SECRET_KEY"]
    if not kunci:
        kunci = secrets.token_urlsafe(32)
        app.logger.warning("KANTINKU_SECRET_KEY kosong, memakai kunci acak. Token gagal dipakai setelah restart "
                           "dan tidak berlaku di instance lain.")
    penerbit = Penerbit(kunci, ttl=cfg["TOKEN_TTL"], metode_hash=cfg["HASH_METHOD"])
    data = buat_data_awal(penerbit.hash, cfg["SEED_PASSWORD"])
    app.extensions["kantinku"] = Toko(data, penerbit, cfg["INSTANCE"])
    app.register_blueprint(bp)

    asal_izin = set()
    daftar_asal = cfg["CORS_ORIGINS"]
    if isinstance(daftar_asal, str):
        daftar_asal = daftar_asal.split(",")
    for a in daftar_asal:
        a = a.strip().rstrip("/")
        if a:
            asal_izin.add(a)

    # ------------------------------------------------------------ CORS dan header keamanan
    @app.before_request
    def _preflight():
        if request.method == "OPTIONS" and asal_izin:
            resp = app.make_response(("", 204))
            if request.headers.get("Origin") in asal_izin:
                resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
                resp.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
                resp.headers["Access-Control-Max-Age"] = "600"
            return resp
        return None

    @app.after_request
    def _header(resp):
        asal = request.headers.get("Origin")
        if asal_izin:
            resp.vary.add("Origin")
            if asal in asal_izin:
                resp.headers["Access-Control-Allow-Origin"] = asal
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        else:
            resp.headers.setdefault("Content-Security-Policy", CSP)
        return resp

    # ------------------------------------------------------------ penanganan galat (selalu JSON)
    @app.errorhandler(L.ErrorAplikasi)
    def _galat_aplikasi(e):
        resp = jsonify(error=str(e))
        resp.status_code = e.status
        if e.status == 401:
            resp.headers["WWW-Authenticate"] = 'Bearer realm="kantinku"'
        return resp

    @app.errorhandler(HTTPException)
    def _galat_http(e):
        resp = jsonify(error=PESAN_HTTP.get(e.code, e.name.lower()))
        resp.status_code = e.code
        if e.code == 405 and getattr(e, "valid_methods", None):
            resp.headers["Allow"] = ", ".join(e.valid_methods)
        return resp

    @app.errorhandler(Exception)
    def _galat_lain(e):
        app.logger.exception("galat tak terduga: %s", e)
        resp = jsonify(error="terjadi kesalahan pada server")
        resp.status_code = 500
        return resp

    # ------------------------------------------------------------ front-end statis (opsional)
    if cfg["SERVE_FRONTEND"]:
        akar = Path(cfg["FRONTEND_DIR"]).resolve()

        @app.get("/")
        def indeks():
            return send_from_directory(akar, "index.html")

        @app.get("/<path:berkas>")
        def statik(berkas):
            if berkas == "api" or berkas.startswith("api/"):
                abort(404)
            return send_from_directory(akar, berkas)

    if not app.debug:
        logging.getLogger("werkzeug").setLevel(logging.INFO)
    return app
