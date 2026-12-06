#!/usr/bin/env python3
"""Verrou de la base photos (Photos/Index/photos.db) partage entre agents.

Un seul agent a la fois (Butler, Nod, BB8) a le droit de MODIFIER la base :
sync/entretien, labellisation, rangement (applymoves), sauvegarde.
Le verrou est un petit fichier texte cle=valeur sur le Shadow Drive :

    agent/LOCKS/photos_db.lock

Il est DISTINCT de agent/MISSIONS/.lock (qui dit seulement "une mission Nod
est en cours") : ce script ne lit ni n'ecrit jamais ce dernier.

Ordre obligatoire pour toute tache qui modifie la base :
    1. db_lock.py acquire --owner <butler|nod> --task <tache>
    2. db_lock.py pull        (rafraichit la copie locale depuis le Drive)
    3. modifier la base (photos_index.py sync / label / applymoves ...)
       + db_lock.py renew si la tache depasse la duree du verrou
    4. backup_to_drive.py     (refuse photos.db sans verrou valide)
    5. db_lock.py release     (state=libre ; le fichier n'est jamais supprime)
Si acquire echoue (code 3 ou 4) : ne rien modifier, reessayer au cycle suivant.

WebDAV n'a pas de creation atomique : la prise se fait par ecriture puis
relecture apres un delai (PHOTOS_DB_LOCK_SETTLE, 15 s par defaut). Si le jeton
relu n'est pas le sien, on abandonne.

Python standard uniquement (urllib), une requete WebDAV a la fois, ~10 s
d'ecart (PHOTOS_DELAY). Les identifiants (SHADOW_WEBDAV_USER /
SHADOW_WEBDAV_PASS) ne sont jamais affiches.

Variables d'environnement (toutes optionnelles) :
    PHOTOS_INDEX_DIR        dossier contenant photos.db (defaut : dossier du script)
    PHOTOS_BASE_DIR         racine Butler (defaut ~/photo-indexing), pour .secrets
    PHOTOS_SECRETS          fichier env des identifiants (sinon
                            $PHOTOS_BASE_DIR/.secrets/shadow-drive.env puis
                            ~/.secrets/shadow-drive.env)
    SHADOW_WEBDAV_URL       defaut ${SHADOW_BASE_URL}/remote.php/webdav
    PHOTOS_DB_LOCK_REMOTE   defaut agent/LOCKS/photos_db.lock
    PHOTOS_DB_REMOTE        defaut Photos/Index/photos.db
    PHOTOS_DB_LOCK_STATE    fichier d'etat local (defaut <INDEX_DIR>/.<nom du verrou>.state)
    PHOTOS_DB_LOCK_TTL      duree de vie en minutes (defaut 45)
    PHOTOS_DB_LOCK_SETTLE   attente avant relecture, en secondes (defaut 15)
    PHOTOS_DELAY            ecart entre requetes WebDAV, en secondes (defaut 10)

Codes de sortie : 0 ok ; 2 configuration ; 3 verrou pris par un autre / non
detenu ; 4 course perdue a la relecture ; 5 erreur reseau ; 6 base telechargee
invalide.
"""
import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import secrets
import socket
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "1"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INDEX_DIR = os.environ.get("PHOTOS_INDEX_DIR") or SCRIPT_DIR
BASE_DIR = os.environ.get("PHOTOS_BASE_DIR", os.path.expanduser("~/photo-indexing"))
DEFAULT_WEBDAV_URL = os.environ.get("SHADOW_BASE_URL", "https://shadow-drive.example.invalid").rstrip("/") + "/remote.php/webdav"
LOCK_REMOTE = os.environ.get("PHOTOS_DB_LOCK_REMOTE", "agent/LOCKS/photos_db.lock").strip("/")
DB_REMOTE = os.environ.get("PHOTOS_DB_REMOTE", "Photos/Index/photos.db").strip("/")
DELAY = float(os.environ.get("PHOTOS_DELAY", "10"))
SETTLE = max(float(os.environ.get("PHOTOS_DB_LOCK_SETTLE", "15")), DELAY + 5)
DEFAULT_TTL = int(os.environ.get("PHOTOS_DB_LOCK_TTL", "45"))
OWNERS = ("butler", "nod", "bb8")
FORBIDDEN_PREFIXES = ("Photos/RECHERCHE -",)

EXIT_CONFIG, EXIT_HELD, EXIT_RACE, EXIT_NET, EXIT_BADDB = 2, 3, 4, 5, 6


class LockError(Exception):
    def __init__(self, msg, code=EXIT_HELD):
        super().__init__(msg)
        self.code = code


# ------------------------------------------------------------ configuration

def state_path():
    p = os.environ.get("PHOTOS_DB_LOCK_STATE")
    if p:
        return p
    return os.path.join(INDEX_DIR, ".%s.state" % os.path.basename(LOCK_REMOTE))


def _read_env_file(path):
    if not path or not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_credentials():
    if not (os.environ.get("SHADOW_WEBDAV_USER") and os.environ.get("SHADOW_WEBDAV_PASS")):
        for p in (os.environ.get("PHOTOS_SECRETS"),
                  os.path.join(BASE_DIR, ".secrets", "shadow-drive.env"),
                  os.path.expanduser("~/.secrets/shadow-drive.env")):
            _read_env_file(p)
    if not (os.environ.get("SHADOW_WEBDAV_USER") and os.environ.get("SHADOW_WEBDAV_PASS")):
        raise LockError("identifiants Shadow Drive absents (SHADOW_WEBDAV_USER / "
                        "SHADOW_WEBDAV_PASS ou PHOTOS_SECRETS)", EXIT_CONFIG)
    url = os.environ.get("SHADOW_WEBDAV_URL") or DEFAULT_WEBDAV_URL
    if "/remote.php/dav/files/" in url:
        raise LockError("SHADOW_WEBDAV_URL doit etre %s" % DEFAULT_WEBDAV_URL, EXIT_CONFIG)
    raw = ("%s:%s" % (os.environ["SHADOW_WEBDAV_USER"], os.environ["SHADOW_WEBDAV_PASS"])).encode()
    return url.rstrip("/"), "Basic " + base64.b64encode(raw).decode()


def now():
    return dt.datetime.now().astimezone().replace(microsecond=0)


def iso(t):
    return t.isoformat() if t else ""


def parse_iso(s):
    try:
        t = dt.datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else None


# ------------------------------------------------------------ WebDAV

class Dav:
    """Client WebDAV minimal : une requete a la fois, DELAY s d'ecart."""

    def __init__(self):
        self.url, self.auth = load_credentials()
        self.last = 0.0

    def _wait(self):
        # Premiere requete du processus : on attend aussi DELAY, car un autre
        # outil vient peut-etre d'interroger le Drive.
        gap = time.time() - self.last
        if gap < DELAY:
            time.sleep(DELAY - gap)

    def request(self, method, path, data=None, headers=None, timeout=120, retries=4):
        for p in FORBIDDEN_PREFIXES:
            if method not in ("GET", "PROPFIND") and path.startswith(p):
                raise LockError("ecriture interdite dans %s" % p, EXIT_CONFIG)
        url = "%s/%s" % (self.url, urllib.parse.quote(path))
        h = {"Authorization": self.auth, "User-Agent": "PhotosDbLock/%s" % VERSION}
        if headers:
            h.update(headers)
        for attempt in range(retries):
            self._wait()
            req = urllib.request.Request(url, data=data, method=method, headers=h)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    body = r.read()
                    self.last = time.time()
                    return r.status, body
            except urllib.error.HTTPError as e:
                self.last = time.time()
                if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                    time.sleep(DELAY * (attempt + 2))
                    continue
                return e.code, b""
            except (urllib.error.URLError, socket.timeout, ConnectionError) as e:
                self.last = time.time()
                if attempt < retries - 1:
                    time.sleep(DELAY * (attempt + 2))
                    continue
                raise LockError("reseau : %s %s : %s" % (method, path, e), EXIT_NET)
        raise LockError("reseau : %s %s : echec apres %d essais" % (method, path, retries), EXIT_NET)

    def get(self, path, timeout=120):
        st, body = self.request("GET", path, timeout=timeout)
        if st == 404:
            return None
        if st != 200:
            raise LockError("GET %s -> HTTP %s" % (path, st), EXIT_NET)
        return body

    def put(self, path, data):
        st, _ = self.request("PUT", path, data=data,
                             headers={"Content-Type": "text/plain; charset=utf-8"})
        if st not in (200, 201, 204):
            raise LockError("PUT %s -> HTTP %s" % (path, st), EXIT_NET)

    def mkcol(self, path):
        st, _ = self.request("MKCOL", path)
        if st not in (201, 405, 301):
            raise LockError("MKCOL %s -> HTTP %s" % (path, st), EXIT_NET)
        return st == 201


# ------------------------------------------------------------ fichier verrou

FIELDS = ("state", "owner", "task", "token", "acquired_at", "expires_at",
          "updated_at", "host", "last_owner", "last_task", "released_at", "version")


def parse_lock(body):
    d = {}
    for line in body.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        d[k.strip()] = v.strip()
    return d


def render_lock(d):
    lines = ["# Verrou de la base photos (Photos/Index/photos.db). NE PAS SUPPRIMER.",
             "# Gere par db_lock.py. Distinct de agent/MISSIONS/.lock.",
             "# state=libre : personne ne modifie la base. state=pris : voir owner/task/expires_at."]
    for k in FIELDS:
        lines.append("%s=%s" % (k, d.get(k, "")))
    return ("\n".join(lines) + "\n").encode("utf-8")


def lock_view(d, t=None):
    """'absent', 'libre', 'pris' ou 'expire'."""
    if d is None:
        return "absent"
    if d.get("state") != "pris":
        return "libre"
    exp = parse_iso(d.get("expires_at", ""))
    if exp is None or exp <= (t or now()):
        return "expire"
    return "pris"


def describe(d):
    if not d:
        return "absent"
    return "state=%s owner=%s task=%s acquired_at=%s expires_at=%s token=%s..." % (
        d.get("state"), d.get("owner"), d.get("task"), d.get("acquired_at"),
        d.get("expires_at"), (d.get("token") or "")[:8])


# ------------------------------------------------------------ etat local

def load_state():
    p = state_path()
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def save_state(st):
    p = state_path()
    tmp = p + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(st, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def local_held(t=None):
    """Verification locale (sans reseau) : l'etat local dit-il qu'on detient
    le verrou, non expire ? Retourne l'etat ou None. Utilise par photos_index.py."""
    st = load_state()
    if not st or st.get("state") != "pris" or st.get("remote") != LOCK_REMOTE:
        return None
    exp = parse_iso(st.get("expires_at", ""))
    if exp is None or exp <= (t or now()):
        return None
    return st


def verify_held(dav, allow_expired=False):
    """Verifie sur le Drive que le verrou est pris avec NOTRE jeton.
    Leve LockError sinon. Retourne (etat_local, contenu_distant)."""
    st = load_state()
    if not st or st.get("state") != "pris" or not st.get("token"):
        raise LockError("aucun verrou detenu localement (%s) : lancez d'abord "
                        "db_lock.py acquire" % state_path())
    if st.get("remote") != LOCK_REMOTE:
        raise LockError("l'etat local concerne %s, pas %s" % (st.get("remote"), LOCK_REMOTE))
    body = dav.get(LOCK_REMOTE)
    d = parse_lock(body) if body is not None else None
    if d is None or d.get("state") != "pris" or d.get("token") != st["token"]:
        raise LockError("verrou PERDU : le Drive indique %s ; ne plus modifier la "
                        "base ni la sauvegarder" % describe(d))
    if lock_view(d) == "expire" and not allow_expired:
        raise LockError("notre verrou a expire (%s) : lancez db_lock.py renew "
                        "avant de continuer" % d.get("expires_at"))
    return st, d


# ------------------------------------------------------------ commandes

def cmd_init(dav, args):
    body = dav.get(LOCK_REMOTE)
    if body is not None:
        print("verrou deja present, rien ecrit : %s" % describe(parse_lock(body)))
        return 0
    parent = os.path.dirname(LOCK_REMOTE)
    parts = parent.split("/")
    for i in range(1, len(parts) + 1):
        if dav.mkcol("/".join(parts[:i])):
            print("dossier cree : %s" % "/".join(parts[:i]))
    t = now()
    dav.put(LOCK_REMOTE, render_lock({"state": "libre", "updated_at": iso(t),
                                      "host": socket.gethostname(), "version": VERSION}))
    d = parse_lock(dav.get(LOCK_REMOTE) or b"")
    print("verrou cree : %s -> %s" % (LOCK_REMOTE, describe(d)))
    return 0 if d.get("state") == "libre" else EXIT_NET


def cmd_acquire(dav, args):
    ttl = args.ttl or DEFAULT_TTL
    t0 = time.time()
    body = dav.get(LOCK_REMOTE)
    read_done = time.time()
    if body is None:
        parent = os.path.dirname(LOCK_REMOTE)
        parts = parent.split("/")
        for i in range(1, len(parts) + 1):
            dav.mkcol("/".join(parts[:i]))
        read_done = time.time()
    cur = parse_lock(body) if body is not None else None
    view = lock_view(cur)
    st = load_state()
    if view == "pris":
        if st and st.get("state") == "pris" and st.get("token") == cur.get("token"):
            print("verrou deja detenu par nous (%s) : utilisez renew" % describe(cur))
            return 0
        print("REFUS : verrou pris (%s). Ne rien modifier, reessayer au cycle suivant." % describe(cur))
        return EXIT_HELD
    takeover = view == "expire"
    if takeover:
        print("ALERTE A SIGNALER A MAD : reprise d'un verrou EXPIRE (%s)" % describe(cur))
    token = secrets.token_hex(16)
    t = now()
    mine = {"state": "pris", "owner": args.owner, "task": args.task, "token": token,
            "acquired_at": iso(t), "expires_at": iso(t + dt.timedelta(minutes=ttl)),
            "updated_at": iso(t), "host": socket.gethostname(), "version": VERSION,
            "last_owner": (cur or {}).get("owner") or (cur or {}).get("last_owner", ""),
            "last_task": (cur or {}).get("task") or (cur or {}).get("last_task", "")}
    # Garde-fou de course : l'ecart lecture -> ecriture doit rester bien
    # inferieur au delai de relecture, sinon un concurrent pourrait ecrire
    # apres notre relecture.
    # Le PUT partira au plus tot DELAY s apres la lecture (cadence WebDAV).
    if max(time.time() - read_done, DELAY) > SETTLE - 2:
        print("ABANDON : lecture trop ancienne pour ecrire sans risque ; reessayer.")
        return EXIT_RACE
    dav.put(LOCK_REMOTE, render_lock(mine))
    put_done = time.time()
    wait = SETTLE - (time.time() - put_done)
    if wait > 0:
        time.sleep(wait)
    back = dav.get(LOCK_REMOTE)
    got = parse_lock(back) if back is not None else None
    if not got or got.get("token") != token or got.get("state") != "pris":
        print("ABANDON : verrou pris par un autre pendant la prise (%s). "
              "Ne rien modifier, reessayer au cycle suivant." % describe(got))
        return EXIT_RACE
    save_state({"remote": LOCK_REMOTE, "state": "pris", "token": token,
                "owner": args.owner, "task": args.task, "acquired_at": mine["acquired_at"],
                "expires_at": mine["expires_at"], "took_over_expired": takeover,
                "previous": describe(cur) if takeover else "", "base_sha256": None,
                "pulled_at": None})
    print("OK verrou pris : owner=%s task=%s expires_at=%s token=%s... (%.0f s)%s" % (
        args.owner, args.task, mine["expires_at"], token[:8], time.time() - t0,
        " [REPRISE APRES EXPIRATION : a signaler a Mad]" if takeover else ""))
    return 0


def cmd_renew(dav, args):
    ttl = args.ttl or DEFAULT_TTL
    st, d = verify_held(dav, allow_expired=True)
    was_expired = lock_view(d) == "expire"
    t = now()
    d["expires_at"] = iso(t + dt.timedelta(minutes=ttl))
    d["updated_at"] = iso(t)
    dav.put(LOCK_REMOTE, render_lock(d))
    back = dav.get(LOCK_REMOTE)
    got = parse_lock(back) if back is not None else None
    if not got or got.get("token") != st["token"] or got.get("state") != "pris":
        print("ECHEC renew : verrou perdu (%s). Ne plus modifier la base." % describe(got))
        return EXIT_RACE
    st["expires_at"] = d["expires_at"]
    save_state(st)
    print("OK verrou prolonge jusqu'a %s%s" % (
        d["expires_at"], " (il avait expire sans etre repris)" if was_expired else ""))
    return 0


def cmd_release(dav, args):
    st = load_state()
    if not st or st.get("state") != "pris":
        print("aucun verrou detenu localement : rien a liberer")
        return 0
    body = dav.get(LOCK_REMOTE)
    d = parse_lock(body) if body is not None else None
    if not d or d.get("token") != st.get("token") or d.get("state") != "pris":
        print("REFUS : le verrou distant n'est plus le notre (%s). Rien ecrit." % describe(d))
        st["state"] = "perdu"
        save_state(st)
        return EXIT_HELD
    t = now()
    free = {"state": "libre", "updated_at": iso(t), "released_at": iso(t),
            "last_owner": d.get("owner", ""), "last_task": d.get("task", ""),
            "host": socket.gethostname(), "version": VERSION}
    dav.put(LOCK_REMOTE, render_lock(free))
    back = dav.get(LOCK_REMOTE)
    got = parse_lock(back) if back is not None else None
    st["state"] = "libre"
    st["released_at"] = iso(t)
    save_state(st)
    if not got or got.get("state") != "libre":
        print("ATTENTION : relecture apres liberation : %s" % describe(got))
        return EXIT_RACE
    print("OK verrou libere (%s/%s)" % (free["last_owner"], free["last_task"]))
    return 0


def cmd_status(dav, args):
    body = dav.get(LOCK_REMOTE)
    d = parse_lock(body) if body is not None else None
    view = lock_view(d)
    st = load_state()
    mine = bool(st and d and st.get("state") == "pris" and st.get("token") == d.get("token"))
    if args.json:
        out = {k: (d or {}).get(k, "") for k in FIELDS if k != "token"}
        out.update({"view": view, "remote": LOCK_REMOTE, "held_by_me": mine})
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        print("STATUS=%s" % view)
        print("verrou : %s" % LOCK_REMOTE)
        print("distant : %s" % describe(d))
        print("local   : %s" % (state_path() if st else "aucun etat local"))
        print("detenu par cette machine : %s" % ("oui" if mine else "non"))
    return 0


def _sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _db_summary(path):
    c = sqlite3.connect("file:%s?mode=ro" % urllib.parse.quote(path), uri=True)
    try:
        total, labeled = c.execute(
            "SELECT COUNT(*), SUM(CASE WHEN label_done=1 THEN 1 ELSE 0 END) FROM media").fetchone()
        return total or 0, labeled or 0
    finally:
        c.close()


def cmd_pull(dav, args):
    """Rafraichit la copie locale depuis le Drive (verrou requis)."""
    st, _ = verify_held(dav)
    local = os.path.join(INDEX_DIR, "photos.db")
    data = dav.get(DB_REMOTE, timeout=900)
    if data is None:
        print("aucune base sur le Drive (%s) : copie locale conservee" % DB_REMOTE)
        st["base_sha256"] = "absent"
        st["pulled_at"] = iso(now())
        save_state(st)
        return 0
    remote_sha = hashlib.sha256(data).hexdigest()
    tmp = os.path.join(INDEX_DIR, "photos.db.pull-tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
    try:
        c = sqlite3.connect("file:%s?mode=ro" % urllib.parse.quote(tmp), uri=True)
        res = c.execute("PRAGMA integrity_check").fetchall()
        c.close()
        if res != [("ok",)]:
            raise sqlite3.DatabaseError("integrity_check : %s" % res[:3])
        r_total, r_lab = _db_summary(tmp)
    except sqlite3.Error as e:
        bad = tmp + ".invalide"
        os.replace(tmp, bad)
        print("ECHEC : base du Drive invalide (%s), copie locale intacte ; fichier "
              "telecharge garde dans %s" % (e, bad))
        return EXIT_BADDB
    print("Drive  : %d octets sha256 %s... integrity ok, media %d, etiquetes %d" % (
        len(data), remote_sha[:12], r_total, r_lab))
    if os.path.exists(local):
        c = sqlite3.connect(local, timeout=60)
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.close()
        l_total, l_lab = _db_summary(local)
        print("Local  : media %d, etiquetes %d" % (l_total, l_lab))
        if _sha_file(local) == remote_sha:
            os.remove(tmp)  # fichier temporaire cree par nous, identique
            print("copie locale deja identique au Drive")
        else:
            stamp = now().strftime("%Y%m%d-%H%M%S")
            prev = "%s.prev-%s" % (local, stamp)
            os.replace(local, prev)
            for suf in ("-wal", "-shm"):
                if os.path.exists(local + suf):
                    os.replace(local + suf, prev + suf)
            os.replace(tmp, local)
            print("copie locale remplacee par celle du Drive ; ancienne copie : %s" % prev)
    else:
        os.replace(tmp, local)
        print("copie locale creee depuis le Drive")
    st["base_sha256"] = remote_sha
    st["pulled_at"] = iso(now())
    save_state(st)
    print("OK base de reference enregistree (sha256 %s...)" % remote_sha[:12])
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Verrou partage de la base photos (Shadow Drive).")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", help="cree le fichier verrou (state=libre) s'il est absent")
    s = sub.add_parser("acquire", help="prendre le verrou")
    s.add_argument("--owner", required=True, choices=OWNERS)
    s.add_argument("--task", required=True)
    s.add_argument("--ttl", type=int, help="minutes (defaut %d)" % DEFAULT_TTL)
    s = sub.add_parser("renew", help="prolonger le verrou detenu")
    s.add_argument("--ttl", type=int, help="minutes a partir de maintenant (defaut %d)" % DEFAULT_TTL)
    sub.add_parser("release", help="liberer le verrou detenu (state=libre)")
    s = sub.add_parser("status", help="afficher l'etat du verrou")
    s.add_argument("--json", action="store_true")
    sub.add_parser("pull", help="rafraichir photos.db locale depuis le Drive (verrou requis)")
    args = p.parse_args(argv)
    try:
        dav = Dav()
        fn = {"init": cmd_init, "acquire": cmd_acquire, "renew": cmd_renew,
              "release": cmd_release, "status": cmd_status, "pull": cmd_pull}[args.cmd]
        return fn(dav, args)
    except LockError as e:
        print("ERREUR : %s" % e, file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
