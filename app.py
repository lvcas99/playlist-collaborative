from flask import Flask, jsonify, request
from flask_cors import CORS
import random
import string

app = Flask(__name__)
CORS(app)

parties = []


def generate_code():
    characters = string.ascii_uppercase + string.digits
    return ''.join(random.choices(characters, k=6))


@app.route("/")
def home():
    return "Playlist collaborative"


@app.route("/parties", methods=["POST"])
def create_party():
    data = request.get_json()

    party = {
        "id": len(parties) + 1,
        "name": data["name"],
        "date": data["date"],
        "code": generate_code()
    }

    parties.append(party)

    return jsonify(party), 201


@app.route("/parties", methods=["GET"])
def get_parties():
    return jsonify(parties)


@app.route("/parties/<code>", methods=["GET"])
def get_party(code):
    for party in parties:
        if party["code"] == code:
            return jsonify(party)

    return jsonify({"error": "Party not found"}), 404

songs = []


def find_party(code):
    for party in parties:
        if party["code"] == code:
            return party
    return None


@app.route("/parties/<code>/songs", methods=["POST"])
def add_song(code):
    party = find_party(code)
    if party is None:
        return jsonify({"error": "Party not found"}), 404

    data = request.get_json()
    if not data or "title" not in data or "artist" not in data:
        return jsonify({"error": "title and artist are required"}), 400

    song = {
        "id": len(songs) + 1,
        "party_code": code,
        "title": data["title"],
        "artist": data["artist"],
        "votes": 0
    }

    songs.append(song)

    return jsonify(song), 201


@app.route("/parties/<code>/songs", methods=["GET"])
def get_songs(code):
    party = find_party(code)
    if party is None:
        return jsonify({"error": "Party not found"}), 404

    party_songs = [s for s in songs if s["party_code"] == code]
    return jsonify(party_songs)


if __name__ == "__main__":
    app.run(debug=True)