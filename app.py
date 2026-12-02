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


if __name__ == "__main__":
    app.run(debug=True)