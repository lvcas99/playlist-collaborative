# NOM_DU_PROJET

Playlist collaborative pour soirées : les invités scannent un QR code, proposent des morceaux et votent ; le morceau le plus voté est joué en premier.

## Fonctionnalités
- Compte organisateur (inscription, connexion, mots de passe hachés)
- Création de soirée avec code unique et QR code
- Répertoire de MP3 choisi par l'organisateur
- Ajout de morceaux et vote (un vote par invité, retrait possible)
- Lecteur qui enchaîne les morceaux selon les votes

## Architecture
Téléphone / navigateur -> serveur Flask (API REST) -> base SQLite

## Installation
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Puis ouvrir http://127.0.0.1:5000

## Musique
Placer des MP3 libres de droits dans `musique/`, nommés `Artiste - Titre.mp3`.

## Technologies
Python, Flask, SQLite, HTML/CSS/JavaScript