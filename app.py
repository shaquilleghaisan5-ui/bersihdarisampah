"""BersihPoin - klik dua kali Buka BersihPoin.bat; data lokal disimpan di data.json."""
import json
import os
import secrets
import threading
import uuid
import webbrowser
from datetime import date, datetime, timedelta
from functools import wraps

from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
FOLDER = os.path.dirname(os.path.abspath(__file__))
DATA_FOLDER = "/tmp" if os.environ.get("VERCEL") else FOLDER
DB = os.path.join(DATA_FOLDER, "data.json")
AKUN = os.path.join(DATA_FOLDER, "akun.json")
TPS_DB = os.path.join(DATA_FOLDER, "tps.json")
ADUAN_DB = os.path.join(DATA_FOLDER, "aduan.json")
ARMADA_DB = os.path.join(DATA_FOLDER, "armada.json")
SECRET = os.path.join(FOLDER, "secret.key")
LOKASI = []
AMBANG_PERINGATAN = 0.8
BATAS_PETA = {"barat": 105.75, "timur": 106.45, "selatan": -6.25, "utara": -5.7}


def baca_kunci():
    try:
        with open(SECRET, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        key = secrets.token_hex(32)
        with open(SECRET, "w", encoding="utf-8") as f:
            f.write(key)
        return key


app.secret_key = os.environ.get("SECRET_KEY", "kunci-rahasia-sementara-123")
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)

def baca():
    try:
        with open(DB, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []
    except json.JSONDecodeError as exc:
        raise RuntimeError("data.json rusak dan tidak dapat dibaca; file tidak ditimpa.") from exc


def simpan_json(path, data):
    sementara = path + ".tmp"
    with open(sementara, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(sementara, path)


def baca_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{os.path.basename(path)} rusak dan tidak dapat dibaca.") from exc


def simpan(rows):
    simpan_json(DB, rows)


def baca_tps():
    rows = baca_json(TPS_DB, [])
    if not isinstance(rows, list):
        raise RuntimeError("Format data TPS tidak valid.")
    return rows


def cari_tps(nama):
    nama = nama_tps(nama)
    return next((t for t in baca_tps() if t.get("nama", "").casefold() == nama.casefold()), None)


def berat_hari_ini(nama):
    hari_ini = date.today().isoformat()
    return round(sum(
        float(r.get("berat", 0)) for r in baca()
        if r.get("tanggal") == hari_ini and nama_tps(r.get("lokasi")) == nama
    ), 1)


def data_tps_public(tps):
    berat = berat_hari_ini(tps["nama"])
    kapasitas = float(tps.get("kapasitas", 150))
    return {
        "nama": tps["nama"], "alamat": tps.get("alamat", ""),
        "lat": tps.get("lat"), "lng": tps.get("lng"),
        "kapasitas": kapasitas, "berat_hari_ini": berat,
        "isi": min(berat / kapasitas, 1) if kapasitas else 0,
    }


def nama_tps(value):
    if not isinstance(value, str):
        return ""
    nama = " ".join(value.split())
    if nama.casefold() == "tps":
        return ""
    if nama[:4].casefold() == "tps ":
        nama = nama[4:].strip()
    if not nama:
        return ""
    return f"TPS {nama}"


def baca_akun():
    try:
        with open(AKUN, encoding="utf-8") as f:
            akun = json.load(f)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as exc:
        raise RuntimeError("akun.json rusak dan tidak dapat dibaca.") from exc
    if not isinstance(akun, dict) or not isinstance(akun.get("username"), str) or not isinstance(akun.get("password"), str):
        raise RuntimeError("Format akun.json tidak valid.")
    return akun


def perlu_login(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("username"):
            if request.path.startswith("/api/"):
                return jsonify(error="Silakan login kembali."), 401
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


@app.get("/")
def beranda():
    return render_template("portals.html")


@app.get("/warga")
def portal_warga():
    return render_template("warga.html")


@app.get("/warga/aduan")
def halaman_aduan_warga():
    return render_template("warga_aduan.html")


@app.get("/edukasi")
def halaman_edukasi():
    return render_template("edukasi.html")


@app.get("/dashboard")
@perlu_login
def dashboard_lama():
    return redirect(url_for("portal_operator"))


@app.get("/operator")
@perlu_login
def portal_operator():
    return render_template("operator.html")


@app.get("/operator/tps")
@perlu_login
def halaman_tps():
    return render_template("tps.html")


@app.get("/operator/armada")
@perlu_login
def halaman_armada():
    return render_template("armada.html")


@app.get("/operator/aduan")
@perlu_login
def halaman_aduan():
    return render_template("aduan.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    akun = baca_akun()
    if session.get("username") and akun:
        return redirect(url_for("portal_operator"))

    pesan = ""
    setup = akun is None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if setup:
            if len(username) < 3 or len(username) > 40 or len(password) < 8:
                pesan = "Nama pengguna minimal 3 karakter dan kata sandi minimal 8 karakter."
            else:
                simpan_json(AKUN, {"username": username, "password": generate_password_hash(password)})
                session.clear()
                session["username"] = username
                session.permanent = True
                return redirect(url_for("portal_operator"))
        elif akun and username == akun["username"] and check_password_hash(akun["password"], password):
            session.clear()
            session["username"] = username
            session.permanent = True
            return redirect(url_for("portal_operator"))
        else:
            pesan = "Nama pengguna atau kata sandi salah."

    return render_template("login.html", setup=setup, pesan=pesan)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("beranda"))


@app.get("/api/public/tps")
def api_public_tps():
    return jsonify([data_tps_public(tps) for tps in baca_tps()])


@app.get("/api/public/data")
def api_public_data():
    lokasi = nama_tps(request.args.get("lokasi", ""))
    rows = [
        {"id": r.get("id"), "tanggal": r.get("tanggal"), "berat": r.get("berat"),
         "lokasi": nama_tps(r.get("lokasi"))}
        for r in baca()
        if not lokasi or nama_tps(r.get("lokasi")) == lokasi
    ]
    return jsonify(sorted(rows, key=lambda r: (r["tanggal"], r["id"] or ""), reverse=True))


@app.post("/api/public/aduan")
def api_public_aduan():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Format permintaan tidak valid."), 400
    nama_input = body.get("nama", "")
    isi_input = body.get("isi", "")
    if not isinstance(nama_input, str) or not isinstance(isi_input, str):
        return jsonify(error="Nama dan isi aduan harus berupa teks."), 400
    tps = cari_tps(body.get("tps"))
    nama = " ".join(nama_input.split())[:80]
    isi = " ".join(isi_input.split())
    if not tps:
        return jsonify(error="Pilih TPS yang terdaftar."), 400
    if not isi or len(isi) > 2000:
        return jsonify(error="Isi aduan wajib diisi (maksimal 2.000 karakter)."), 400
    rows = baca_json(ADUAN_DB, [])
    aduan = {
        "id": uuid.uuid4().hex[:12], "tps": tps["nama"], "nama": nama,
        "isi": isi, "waktu": datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "baru",
    }
    rows.append(aduan)
    simpan_json(ADUAN_DB, rows)
    return jsonify(ok=True, aduan={"id": aduan["id"], "waktu": aduan["waktu"]}), 201


@app.get("/api/operator/tps")
@perlu_login
def api_operator_tps():
    return jsonify([data_tps_public(tps) for tps in baca_tps()])


@app.post("/api/operator/tps")
@perlu_login
def api_simpan_tps():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Format permintaan tidak valid."), 400
    nama = nama_tps(body.get("nama"))
    alamat = " ".join(str(body.get("alamat", "")).split())
    try:
        lat, lng = float(body.get("lat")), float(body.get("lng"))
        kapasitas = float(body.get("kapasitas", 150))
    except (ValueError, TypeError):
        return jsonify(error="Koordinat dan kapasitas harus berupa angka."), 400
    if not nama or len(nama) > 100 or len(alamat) > 200:
        return jsonify(error="Nama TPS dan alamat wajib diisi dengan panjang yang valid."), 400
    if not BATAS_PETA["selatan"] <= lat <= BATAS_PETA["utara"] or not BATAS_PETA["barat"] <= lng <= BATAS_PETA["timur"]:
        return jsonify(error="Titik TPS harus berada di Cilegon dan sekitarnya."), 400
    if not 10 <= kapasitas <= 5000:
        return jsonify(error="Kapasitas harus antara 10 dan 5.000 kg."), 400
    tps_rows = baca_tps()
    lama = next((t for t in tps_rows if t.get("nama", "").casefold() == nama.casefold()), None)
    record = {"nama": nama, "alamat": alamat, "lat": lat, "lng": lng, "kapasitas": kapasitas}
    if lama:
        lama.update(record)
    else:
        tps_rows.append(record)
    simpan_json(TPS_DB, tps_rows)
    return jsonify(ok=True, tps=data_tps_public(record)), 201 if not lama else 200


@app.delete("/api/operator/tps")
@perlu_login
def api_hapus_tps():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Format permintaan tidak valid."), 400
    if body.get("konfirmasi") is not True:
        return jsonify(error="Penghapusan TPS harus dikonfirmasi melalui tombol hapus."), 400
    nama = nama_tps(body.get("nama"))
    tps_rows = baca_tps()
    tps = next((t for t in tps_rows if t.get("nama", "").casefold() == nama.casefold()), None)
    if not tps:
        return jsonify(error="TPS tidak ditemukan."), 404

    catatan = [r for r in baca() if nama_tps(r.get("lokasi")).casefold() == nama.casefold()]
    aduan = [
        r for r in baca_json(ADUAN_DB, [])
        if nama_tps(r.get("tps")).casefold() == nama.casefold()
    ]
    armada = [
        r for r in baca_json(ARMADA_DB, [])
        if nama_tps(r.get("tps")).casefold() == nama.casefold()
    ]
    if catatan or aduan or armada:
        return jsonify(
            error=(
                f"TPS belum dapat dihapus karena masih memiliki {len(catatan)} riwayat data, "
                f"{len(aduan)} aduan, dan {len(armada)} armada terkait. "
                "Riwayat dipertahankan; hapus armada terkait terlebih dahulu."
            )
        ), 409

    simpan_json(
        TPS_DB,
        [t for t in tps_rows if t.get("nama", "").casefold() != nama.casefold()],
    )
    return jsonify(ok=True)


@app.post("/api/operator/data")
@perlu_login
def api_operator_data():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Format permintaan tidak valid."), 400
    tps = cari_tps(body.get("tps"))
    if not tps:
        return jsonify(error="Pilih TPS yang terdaftar sebelum memasukkan data."), 400
    try:
        tanggal = date.fromisoformat(body.get("tanggal", "")).isoformat()
        berat = float(body.get("berat"))
    except (ValueError, TypeError):
        return jsonify(error="Isi tanggal dan berat dengan benar."), 400
    if not 0 < berat <= 100000:
        return jsonify(error="Berat harus lebih dari 0 kg."), 400
    rows = baca()
    rows.append({
        "id": uuid.uuid4().hex[:8], "tanggal": tanggal, "berat": round(berat, 1),
        "lokasi": tps["nama"],
    })
    simpan(rows)
    akumulasi = round(sum(
        float(r["berat"]) for r in rows
        if r["tanggal"] == tanggal and nama_tps(r.get("lokasi")) == tps["nama"]
    ), 1)
    status = "maksimum" if akumulasi >= tps["kapasitas"] else "hampir" if akumulasi >= tps["kapasitas"] * AMBANG_PERINGATAN else None
    return jsonify(ok=True, akumulasi=akumulasi, kapasitas=tps["kapasitas"], status=status), 201


@app.get("/api/operator/aduan")
@perlu_login
def api_operator_aduan():
    lokasi = nama_tps(request.args.get("tps", ""))
    rows = baca_json(ADUAN_DB, [])
    return jsonify(sorted(
        [r for r in rows if not lokasi or nama_tps(r.get("tps")) == lokasi],
        key=lambda r: r["waktu"], reverse=True,
    ))


@app.patch("/api/operator/aduan/<aid>")
@perlu_login
def api_tandai_aduan(aid):
    rows = baca_json(ADUAN_DB, [])
    aduan = next((r for r in rows if r.get("id") == aid), None)
    if not aduan:
        return jsonify(error="Aduan tidak ditemukan."), 404
    aduan["status"] = "ditangani"
    aduan["waktu_ditangani"] = datetime.now().astimezone().isoformat(timespec="seconds")
    simpan_json(ADUAN_DB, rows)
    return jsonify(ok=True)


def status_armada(armada):
    tps = cari_tps(armada.get("tps"))
    isi = berat_hari_ini(armada.get("tps")) / float(tps.get("kapasitas", 150)) if tps else 0
    if armada.get("status") == "mengangkut":
        return "mengangkut"
    return "butuh_angkut" if isi >= AMBANG_PERINGATAN else "siaga"


@app.get("/api/operator/armada")
@perlu_login
def api_operator_armada():
    rows = baca_json(ARMADA_DB, [])
    for armada in rows:
        armada["status_efektif"] = status_armada(armada)
    return jsonify(rows)


@app.post("/api/operator/armada")
@perlu_login
def api_tambah_armada():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Format permintaan tidak valid."), 400
    nama = " ".join(str(body.get("nama", "")).split())[:80]
    tps = cari_tps(body.get("tps"))
    if not nama or not tps:
        return jsonify(error="Nama armada dan TPS wajib dipilih."), 400
    rows = baca_json(ARMADA_DB, [])
    item = {"id": uuid.uuid4().hex[:12], "nama": nama, "tps": tps["nama"], "status": "siaga"}
    rows.append(item)
    simpan_json(ARMADA_DB, rows)
    item["status_efektif"] = status_armada(item)
    return jsonify(item), 201


@app.patch("/api/operator/armada/<aid>")
@perlu_login
def api_status_armada(aid):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Format permintaan tidak valid."), 400
    status = body.get("status")
    if status not in {"mengangkut", "siaga"}:
        return jsonify(error="Status armada tidak valid."), 400
    rows = baca_json(ARMADA_DB, [])
    armada = next((r for r in rows if r.get("id") == aid), None)
    if not armada:
        return jsonify(error="Armada tidak ditemukan."), 404
    armada["status"] = status
    simpan_json(ARMADA_DB, rows)
    armada["status_efektif"] = status_armada(armada)
    return jsonify(armada)


@app.delete("/api/operator/armada/<aid>")
@perlu_login
def api_hapus_armada(aid):
    rows = baca_json(ARMADA_DB, [])
    armada = next((r for r in rows if r.get("id") == aid), None)
    if not armada:
        return jsonify(error="Armada tidak ditemukan."), 404
    simpan_json(ARMADA_DB, [r for r in rows if r.get("id") != aid])
    return jsonify(ok=True)


@app.get("/api/data")
@perlu_login
def api_data():
    lok = request.args.get("lokasi", "")
    rows = [
        {"id": r.get("id"), "tanggal": r.get("tanggal"), "berat": r.get("berat"),
         "lokasi": nama_tps(r.get("lokasi"))}
        for r in baca()
        if not lok or nama_tps(r.get("lokasi")) == lok
    ]
    return jsonify(sorted(rows, key=lambda r: (r["tanggal"], r["id"]), reverse=True))


@app.get("/api/lokasi")
@perlu_login
def api_lokasi():
    lokasi = []
    for row in baca():
        nama = nama_tps(row.get("lokasi"))
        if nama and nama not in lokasi:
            lokasi.append(nama)
    return jsonify(lokasi)


@app.delete("/api/data/<rid>")
@perlu_login
def api_hapus(rid):
    simpan([r for r in baca() if r["id"] != rid])
    return jsonify(ok=True)


if __name__ == "__main__":
    threading.Timer(1.0, webbrowser.open, args=("http://127.0.0.1:5000",)).start()
    app.run(host="127.0.0.1", port=5000, debug=False)
