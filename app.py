from flask import Flask, jsonify, request, send_file, render_template, send_from_directory
import os
from flask_cors import CORS
import random
import string
import sqlite3
import io
import qrcode


app = Flask(__name__)
CORS(app)

DATABASE = "playlist.db"
MUSIC_FOLDER = "musique"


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
    return render_template("home.html")


@app.route("/parties", methods=["POST"])
def create_party():
    data = request.get_json()
    if not data or "name" not in data or "date" not in data:
        return jsonify({"error": "name and date are required"}), 400

    code = generate_code()

    conn = get_db()
    cursor = conn.execute(
        "INSERT INTO parties (name, date, code) VALUES (?, ?, ?)",
        (data["name"], data["date"], code)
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

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=True)