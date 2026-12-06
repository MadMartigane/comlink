#!/usr/bin/env python3
"""Sauvegarde de l'index photos vers Shadow Drive (Photos/Index/).

Copie photos.db (via VACUUM INTO pour un fichier propre et coherent),
la documentation et les scripts. Verifie chaque upload par un GET et un
SHA-256 identique.

Verrou de base (db_lock.py, agent/LOCKS/photos_db.lock) :
- photos.db n'est envoyee QUE si cette machine detient le verrou (jeton de
  l'etat local identique au jeton lu sur le Drive, verrou non expire) ;
- et seulement si la base du Drive n'a pas change depuis `db_lock.py pull`
  (SHA-256 du Drive == base de reference enregistree au pull) : on n'ecrase
  jamais le travail d'un autre agent.
Sinon le script REFUSE et n'envoie rien (code 3).
`--no-db` envoie seulement la documentation et les scripts (pas de verrou
requis, la base n'est pas touchee).

Dossier local : PHOTOS_INDEX_DIR, sinon le dossier du script
(Butler : ${PHOTOS_BASE_DIR}/Index ; Nod : ${NOD_PHOTOS_DIR}).
"""
import argparse
import base64
import hashlib
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import db_lock  # noqa: E402  (livre avec ce script, meme dossier)

BASE = os.environ.get("SHADOW_BASE_URL", "https://shadow-drive.example.invalid").rstrip("/")
REMOTE_DIR = "Photos/Index"
LOCAL_DIR = os.environ.get("PHOTOS_INDEX_DIR") or SCRIPT_DIR
DB_FILE = "photos.db"
FILES = ["photos.db", "INDEX.md", "photos_index.py", "skill.md",
         "backup_to_drive.py", "db_lock.py", "PROMPT_NIGHT.md",
         "HANDOFF_PHOTOS_AGENT.md"]
# Fichiers indispensables : absents => echec. Les autres sont ignores s'ils
# n'existent pas sur la machine (Nod n'a pas forcement le HANDOFF).
REQUIRED = {"photos.db", "backup_to_drive.py", "db_lock.py"}

AUTH = None


def dav_url(path):
    return "%s/remote.php/webdav/%s" % (BASE, urllib.parse.quote(path))


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def request(method, url, data=None, headers=None, timeout=600):
    time.sleep(10)  # une requete WebDAV a la fois, ~10 s d'ecart (skill.md)
    h = {"Authorization": AUTH, "User-Agent": "NodPhotosBackup/1.1"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def mkcol(path):
    try:
        request("MKCOL", dav_url(path))
        print("  dossier cree : %s" % path)
        return True
    except urllib.error.HTTPError as e:
        if e.code in (405, 301):
            print("  dossier deja present : %s" % path)
            return True
        print("  MKCOL ECHEC %s : %s" % (path, e))
        return False


def upload(name, data):
    path = "%s/%s" % (REMOTE_DIR, name)
    st, _ = request("PUT", dav_url(path), data=data,
                    headers={"Content-Type": "application/octet-stream"})
    print("  PUT %-24s -> HTTP %s" % (name, st))
    if st not in (200, 201, 204):
        return False
    st, back = request("GET", dav_url(path))
    if st != 200:
        print("  GET %-24s -> HTTP %s (ECHEC)" % (name, st))
        return False
    local, remote = sha256(data), sha256(back)
    ok = local == remote
    print("  GET %-24s -> HTTP %s  %d octets  SHA-256 %s" %
          (name, st, len(back), "identique" if ok else "DIVERGENT"))
    if not ok:
        print("     attendu %s\n     obtenu  %s" % (local, remote))
    return ok


def check_db_lock():
    """Verifie verrou + base de reference. Retourne l'etat local ou leve LockError."""
    dav = db_lock.Dav()
    st, d = db_lock.verify_held(dav)
    print("  verrou OK : owner=%s task=%s expires_at=%s" % (
        d.get("owner"), d.get("task"), d.get("expires_at")))
    base = st.get("base_sha256")
    if not base:
        raise db_lock.LockError("aucune base de reference : lancez db_lock.py pull "
                                "(apres acquire, AVANT de modifier la base)")
    data = dav.get(db_lock.DB_REMOTE, timeout=900)
    remote = "absent" if data is None else sha256(data)
    if remote != base:
        raise db_lock.LockError(
            "la base du Drive a change depuis le pull (Drive %s..., reference %s...) : "
            "refus d'ecraser. Signalez-le a Mad." % (remote[:12], base[:12]))
    print("  base du Drive inchangee depuis le pull (sha256 %s...)" % remote[:12])
    return st


def main():
    global AUTH
    ap = argparse.ArgumentParser(description="Sauvegarde de l'index photos vers Photos/Index/.")
    ap.add_argument("--no-db", action="store_true",
                    help="n'envoie pas photos.db (docs et scripts seulement, sans verrou)")
    args = ap.parse_args()
    try:
        _, auth = db_lock.load_credentials()
    except db_lock.LockError as e:
        print("ERREUR : %s" % e)
        sys.exit(2)
    AUTH = auth

    print("Backup de l'index photos vers %s/%s%s" % (
        BASE, REMOTE_DIR, " (sans photos.db)" if args.no_db else ""))
    files = [f for f in FILES if not (args.no_db and f == DB_FILE)]

    state = None
    if not args.no_db:
        try:
            state = check_db_lock()
        except db_lock.LockError as e:
            print("REFUS : photos.db non envoyee, rien n'a ete envoye : %s" % e)
            sys.exit(3)

    if not mkcol(REMOTE_DIR):
        sys.exit(1)

    tmpdir = tempfile.mkdtemp(prefix="photos_backup_")
    dbcopy = os.path.join(tmpdir, DB_FILE)
    if DB_FILE in files:
        # photos.db : VACUUM INTO pour un fichier propre, coherent et compact
        src = sqlite3.connect(os.path.join(LOCAL_DIR, DB_FILE))
        src.execute("VACUUM INTO ?", (dbcopy,))
        src.close()

    all_ok, sent = True, 0
    for name in files:
        src_path = dbcopy if name == DB_FILE else os.path.join(LOCAL_DIR, name)
        if not os.path.exists(src_path):
            if name in REQUIRED:
                print("  %-24s ABSENT (ECHEC)" % name)
                all_ok = False
            else:
                print("  %-24s absent sur cette machine, ignore" % name)
            continue
        with open(src_path, "rb") as fh:
            data = fh.read()
        print("  %-24s %d octets" % (name, len(data)))
        if upload(name, data):
            sent += 1
            if name == DB_FILE and state is not None:
                # La nouvelle reference est ce que nous venons d'envoyer :
                # une seconde sauvegarde sous le meme verrou reste possible.
                state["base_sha256"] = sha256(data)
                db_lock.save_state(state)
        else:
            all_ok = False

    shutil.rmtree(tmpdir, ignore_errors=True)
    print("RESULTAT : %s" % ("OK, %d fichiers verifies" % sent if all_ok else "ECHEC"))
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
