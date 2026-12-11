from flask import Flask, jsonify, request, send_file, render_template, send_from_directory
import os
from flask_cors import CORS
import random
import string
import sqlite3
import io
import qrcode
from flask import session, redirect
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
CORS(app)
app.secret_key = os.environ.get("SECRET_KEY", "cle-de-dev-a-changer")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "playlist.db")
MUSIC_FOLDER = os.path.join(BASE_DIR, "musique")


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS parties (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            date TEXT NOT NULL,
            code TEXT NOT NULL UNIQUE
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS songs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            party_code TEXT NOT NULL,
            title TEXT NOT NULL,
            artist TEXT NOT NULL,
            votes INTEGER NOT NULL DEFAULT 0
        )
    """)
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(songs)")]
    if "file" not in columns:
        conn.execute("ALTER TABLE songs ADD COLUMN file TEXT")

    if "played" not in columns:
        conn.execute("ALTER TABLE songs ADD COLUMN played INTEGER NOT NULL DEFAULT 0")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS votes (
            song_id INTEGER NOT NULL,
            voter_id TEXT NOT NULL,
            PRIMARY KEY (song_id, voter_id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        )
    """)

    party_columns = [row["name"] for row in conn.execute("PRAGMA table_info(parties)")]
    if "owner_id" not in party_columns:
        conn.execute("ALTER TABLE parties ADD COLUMN owner_id INTEGER")

    conn.commit()
    conn.close()

def generate_code():
    characters = string.ascii_uppercase + string.digits
    conn = get_db()
    while True:
        code = ''.join(random.choices(characters, k=6))
        exists = conn.execute(
            "SELECT 1 FROM parties WHERE code = ?", (code,)
        ).fetchone()
        if exists is None:
            conn.close()
            return code


def find_party(code):
    conn = get_db()
    party = conn.execute(
        "SELECT * FROM parties WHERE code = ?", (code,)
    ).fetchone()
    conn.close()
    return party


@app.route("/")
def home():
    if "user_id" not in session:
        return redirect("/login")
    return render_template("home.html", username=session["username"])


@app.route("/parties", methods=["POST"])
def create_party():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    data = request.get_json()
    if not data or "name" not in data or "date" not in data:
        return jsonify({"error": "name and date are required"}), 400

    code = generate_code()

    conn = get_db()
    cursor = conn.execute(
        "INSERT INTO parties (name, date, code, owner_id) VALUES (?, ?, ?, ?)",
        (data["name"], data["date"], code, session["user_id"])
    )
    conn.commit()
    party_id = cursor.lastrowid
    conn.close()

    party = {
        "id": party_id,
        "name": data["name"],
        "date": data["date"],
        "code": code
    }
    return jsonify(party), 201


@app.route("/parties", methods=["GET"])
def get_parties():
    conn = get_db()
    rows = conn.execute("SELECT * FROM parties").fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@app.route("/parties/<code>", methods=["GET"])
def get_party(code):
    party = find_party(code)
    if party is None:
        return jsonify({"error": "Party not found"}), 404
    return jsonify(dict(party))

@app.route("/parties/<code>/songs", methods=["POST"])
def add_song(code):
    if find_party(code) is None:
        return jsonify({"error": "Party not found"}), 404

    data = request.get_json()
    if not data or "title" not in data or "artist" not in data:
        return jsonify({"error": "title and artist are required"}), 400

    filename = data.get("file")
    if filename is not None:
        filename = os.path.basename(filename)
        if not os.path.isfile(os.path.join(MUSIC_FOLDER, filename)):
            return jsonify({"error": "File not found in library"}), 400

    conn = get_db()

    if filename is not None:
        existing = conn.execute(
            "SELECT 1 FROM songs WHERE party_code = ? AND file = ?",
            (code, filename)
        ).fetchone()
        if existing:
            conn.close()
            return jsonify({"error": "Song already in playlist"}), 409

    cursor = conn.execute(
        "INSERT INTO songs (party_code, title, artist, file) VALUES (?, ?, ?, ?)",
        (code, data["title"], data["artist"], filename)
    )
    conn.commit()
    song_id = cursor.lastrowid
    conn.close()

    song = {
        "id": song_id,
        "party_code": code,
        "title": data["title"],
        "artist": data["artist"],
        "file": filename,
        "votes": 0
    }
    return jsonify(song), 201

@app.route("/parties/<code>/songs", methods=["GET"])
def get_songs(code):
    if find_party(code) is None:
        return jsonify({"error": "Party not found"}), 404

    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM songs WHERE party_code = ? ORDER BY votes DESC, id ASC",
        (code,)
    ).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@app.route("/parties/<code>/songs/<int:song_id>/vote", methods=["POST"])
def vote_song(code, song_id):
    if find_party(code) is None:
        return jsonify({"error": "Party not found"}), 404

    data = request.get_json(silent=True) or {}
    voter_id = data.get("voter_id")
    if not voter_id:
        return jsonify({"error": "voter_id is required"}), 400

    conn = get_db()
    song = conn.execute(
        "SELECT * FROM songs WHERE id = ? AND party_code = ?", (song_id, code)
    ).fetchone()
    if song is None:
        conn.close()
        return jsonify({"error": "Song not found"}), 404

    already = conn.execute(
        "SELECT 1 FROM votes WHERE song_id = ? AND voter_id = ?",
        (song_id, voter_id)
    ).fetchone()

    if already:
        conn.execute("DELETE FROM votes WHERE song_id = ? AND voter_id = ?",
                     (song_id, voter_id))
        conn.execute("UPDATE songs SET votes = votes - 1 WHERE id = ?", (song_id,))
    else:
        conn.execute("INSERT INTO votes (song_id, voter_id) VALUES (?, ?)",
                     (song_id, voter_id))
        conn.execute("UPDATE songs SET votes = votes + 1 WHERE id = ?", (song_id,))
    conn.commit()

    song = conn.execute("SELECT * FROM songs WHERE id = ?", (song_id,)).fetchone()
    conn.close()
    return jsonify(dict(song))


@app.route("/parties/<code>/qrcode", methods=["GET"])
def get_qrcode(code):
    if find_party(code) is None:
        return jsonify({"error": "Party not found"}), 404

    # L'URL que les invités ouvriront en scannant le QR code
    join_url = request.host_url + "join/" + code

    img = qrcode.make(join_url)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)

    return send_file(buffer, mimetype="image/png")

@app.route("/join/<code>")
def join_party(code):
    return render_template("party.html", code=code)


@app.route("/library", methods=["GET"])
def get_library():
    tracks = []
    if os.path.isdir(MUSIC_FOLDER):
        for filename in sorted(os.listdir(MUSIC_FOLDER)):
            if filename.lower().endswith(".mp3"):
                name = filename[:-4]
                if " - " in name:
                    artist, title = name.split(" - ", 1)
                else:
                    artist, title = "", name
                tracks.append({"file": filename, "title": title, "artist": artist})
    return jsonify(tracks)


@app.route("/music/<path:filename>")
def serve_music(filename):
    return send_from_directory(MUSIC_FOLDER, filename)

@app.route("/player/<code>")
def player(code):
    if "user_id" not in session:
        return redirect("/login")
    party = find_party(code)
    if party is None or party["owner_id"] != session["user_id"]:
        return "Soirée introuvable ou accès refusé", 403
    return render_template("player.html", code=code)

@app.route("/parties/<code>/songs/<int:song_id>/played", methods=["POST"])
def mark_played(code, song_id):
    if find_party(code) is None:
        return jsonify({"error": "Party not found"}), 404

    conn = get_db()
    conn.execute(
        "UPDATE songs SET played = 1 WHERE id = ? AND party_code = ?",
        (song_id, code)
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})

@app.route("/login")
def login_page():
    return render_template("auth.html")


@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if len(username) < 3 or len(password) < 6:
        return jsonify({"error": "Identifiant (3 caractères min.) et mot de passe (6 min.) requis"}), 400

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, generate_password_hash(password))
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "Cet identifiant existe déjà"}), 409
    user = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()

    session["user_id"] = user["id"]
    session["username"] = username
    return jsonify({"username": username}), 201


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Identifiant ou mot de passe incorrect"}), 401

    session["user_id"] = user["id"]
    session["username"] = user["username"]
    return jsonify({"username": user["username"]})


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/me")
def me():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401
    return jsonify({"username": session["username"]})

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=True)