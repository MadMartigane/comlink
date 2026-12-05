#!/usr/bin/env python3
"""
photos_index.py — indexation et recherche de photos/videos sur Shadow Drive (Nextcloud).

CLI over API : ce script ne fait que de l'API (WebDAV + previews). Aucune logique
de vision n'est ici : les descriptions sont produites par le modele puis injectees
via la commande `label`.

Commandes :
  init                       cree le schema SQLite
  list     --path P         PROPFIND Depth: infinity -> table media
  fetch    [--limit N]      telecharge les miniatures manquantes (cadence 10s)
  exif     [--limit N]      lit EXIF/GPS via Range 128 Ko (cadence 10s)
  pending  [--limit N]      liste les fichiers sans description (pour la passe vision)
  label    --file F.json    injecte des descriptions dans la base
  search   --query "chien"  recherche plein texte + filtres
  status                    etat de l'index

Secrets : lus depuis SHADOW_WEBDAV_USER et SHADOW_WEBDAV_PASS
(jeton Sync), avec repli optionnel sur $PHOTOS_BASE_DIR/.secrets/shadow-drive.env.
Jamais affiches. URL WebDAV par defaut :
${SHADOW_BASE_URL}/remote.php/webdav
(la forme /remote.php/dav/files/<user> ne fonctionne pas avec ce jeton).
Repertoire de base : $PHOTOS_BASE_DIR (defaut ~/photo-indexing).
"""

import argparse
import base64
import io
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

# Layout (overridable via PHOTOS_BASE_DIR):
#   $PHOTOS_BASE_DIR/                  # default: ~/photo-indexing
#     Index/photos_index.py, photos.db, INDEX.md, skill.md
#     thumbs/, labels/, revue/
#     .secrets/shadow-drive.env        # optional fallback, never printed
#
# The database stays in Index/ (same layout as the Photos/Index/ Drive backup).
# Thumbnails, label batches and review files live at the tree root, not in Index/.

DEFAULT_BASE_DIR = os.path.expanduser("~/photo-indexing")
SHADOW_BASE_URL = os.environ.get("SHADOW_BASE_URL", "https://shadow-drive.example.invalid").rstrip("/")
DEFAULT_WEBDAV_URL = SHADOW_BASE_URL + "/remote.php/webdav"
OLD_NOD_THUMBS = os.path.join(os.environ.get("NOD_PHOTOS_DIR", "/srv/nod/photos_index"), "thumbs")

BASE_DIR = os.environ.get("PHOTOS_BASE_DIR", DEFAULT_BASE_DIR)
INDEX_DIR = os.path.join(BASE_DIR, "Index")
DB_PATH = os.path.join(INDEX_DIR, "photos.db")
THUMBS = os.path.join(BASE_DIR, "thumbs")
LABELS = os.path.join(BASE_DIR, "labels")
REVUE = os.path.join(BASE_DIR, "revue")
SECRETS = os.environ.get(
    "PHOTOS_SECRETS",
    os.path.join(BASE_DIR, ".secrets", "shadow-drive.env"),
)
# Kept as an alias: some commands write side files next to the script/db tree.
BASE = INDEX_DIR

# Commands that talk to Shadow Drive (need credentials). Local commands
# (init, status, search, pending, label, sortplan, backup) do not.
NETWORK_COMMANDS = {"list", "fetch", "exif", "sync", "applymoves"}

# Commands that MODIFY photos.db: they require the shared database lock
# (db_lock.py, agent/LOCKS/photos_db.lock) held by this machine. The check is
# local (state file written by `db_lock.py acquire`), no network request.
# PHOTOS_DB_LOCK_GUARD=off disables it, ONLY for a scratch copy of the base.
WRITE_COMMANDS = {"init", "list", "fetch", "exif", "label", "sync", "applymoves"}

DAV = "DAV:"
OC = "http://owncloud.org/ns"
NS = {"d": DAV, "oc": OC}

DELAY = float(os.environ.get("PHOTOS_DELAY", "10"))  # cadence WebDAV : ~1 req / 8-13 s
WORKERS = int(os.environ.get("PHOTOS_WORKERS", "8"))  # parallélisme previews / Range GET


# ---------------------------------------------------------------- secrets

def load_env():
    """Charge les identifiants WebDAV sans jamais les afficher.

    Ordre : variables d'environnement deja definies, puis fichier env
    optionnel. SHADOW_WEBDAV_URL prend la valeur WebDAV classique par defaut.
    La forme /remote.php/dav/files/<user> est refusee : le login du jeton
    Sync differe de l'identifiant interne Nextcloud.
    """
    if os.path.exists(SECRETS):
        with open(SECRETS) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'")
                os.environ.setdefault(k.strip(), v)
    os.environ.setdefault("SHADOW_WEBDAV_URL", DEFAULT_WEBDAV_URL)
    url = os.environ.get("SHADOW_WEBDAV_URL", "")
    if "/remote.php/dav/files/" in url:
        sys.exit(
            "SHADOW_WEBDAV_URL uses /remote.php/dav/files/<user>, which does "
            "not work with a Shadow Drive Sync token. Use %s instead."
            % DEFAULT_WEBDAV_URL
        )
    if not (os.environ.get("SHADOW_WEBDAV_USER") and os.environ.get("SHADOW_WEBDAV_PASS")):
        sys.exit(
            "Shadow Drive credentials missing: set SHADOW_WEBDAV_USER and "
            "SHADOW_WEBDAV_PASS, or create an env file at %s" % SECRETS
        )


def auth_header():
    user = os.environ["SHADOW_WEBDAV_USER"]
    pwd = os.environ["SHADOW_WEBDAV_PASS"]
    raw = ("%s:%s" % (user, pwd)).encode()
    return "Basic " + base64.b64encode(raw).decode()


# ---------------------------------------------------------------- reseau


class Fetcher:
    """Client HTTP avec cadence et reprise sur 429."""

    def __init__(self, delay=DELAY):
        self.delay = delay
        self.last = 0.0
        self.n = 0

    def wait(self):
        gap = time.time() - self.last
        if gap < self.delay:
            time.sleep(self.delay - gap)

    def get(self, url, headers=None, binary=False, retries=5):
        h = {"User-Agent": "NodPhotosIndex/1.0", "Authorization": auth_header()}
        if headers:
            h.update(headers)
        for attempt in range(retries):
            self.wait()
            self.last = time.time()
            self.n += 1
            req = urllib.request.Request(url, headers=h, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = r.read()
                    return data if binary else data.decode("utf-8", "replace"), r.status
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    back = 120 * (attempt + 1)
                    print("  429 -> pause %ds" % back, flush=True)
                    time.sleep(back)
                    continue
                raise
            except urllib.error.URLError as e:
                print("  reseau: %s" % e, flush=True)
                time.sleep(15)
        raise RuntimeError("trop de 429 sur %s" % url)


def parallel(tasks, workers=WORKERS):
    """Execute des callables en parallele, retourne les resultats dans l'ordre."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(lambda t: t(), tasks))


def dav_url(path):
    root = os.environ.get("SHADOW_WEBDAV_URL", DEFAULT_WEBDAV_URL).rstrip("/")
    return root + "/" + urllib.parse.quote(path.lstrip("/"))


def preview_url(fileid, size=512):
    # Nextcloud preview API (fileId, no username in the path). Same Basic auth
    # as WebDAV. Untested on this box with a Sync-tab token: if it 401s, a
    # later fallback would download via WebDAV and build the thumb locally.
    return SHADOW_BASE_URL + "/index.php/core/preview?fileId=%s&x=%d&y=%d" % (
        fileid, size, size)


def href_to_path(href):
    """Convertit un href WebDAV en chemin relatif (Photos/...)."""
    href = urllib.parse.unquote(href)
    marker = "/remote.php/webdav/"
    if marker in href:
        return href.split(marker, 1)[1].lstrip("/")
    # Defensif : la forme dav/files/<user> ne doit pas servir de racine,
    # mais si un href la contient on retire le segment utilisateur.
    marker = "/remote.php/dav/files/"
    if marker in href:
        rest = href.split(marker, 1)[1]
        if "/" in rest:
            return rest.split("/", 1)[1].lstrip("/")
        return ""
    return href.lstrip("/")


def local_thumb(path):
    """Reecrit les chemins de vignettes herites de la machine Nod, sans
    modifier la base. Les 14 796 chemins stockes pointent encore vers
    ${NOD_PHOTOS_DIR}/thumbs/."""
    if not path:
        return path
    if path.startswith(OLD_NOD_THUMBS):
        return THUMBS + path[len(OLD_NOD_THUMBS):]
    return path


# ---------------------------------------------------------------- base

SCHEMA = """
CREATE TABLE IF NOT EXISTS media (
    path TEXT PRIMARY KEY,
    fileid TEXT,
    size INTEGER,
    mtime TEXT,
    ext TEXT,
    dir TEXT,
    thumb TEXT,
    thumb_done INTEGER DEFAULT 0,
    exif_done INTEGER DEFAULT 0,
    label_done INTEGER DEFAULT 0,
    label_model TEXT,
    indexed_at TEXT,
    source TEXT DEFAULT 'phase1',
    removed INTEGER DEFAULT 0,
    removed_at TEXT
);
CREATE TABLE IF NOT EXISTS exif (
    path TEXT PRIMARY KEY,
    taken_at TEXT,
    gps_lat REAL,
    gps_lon REAL,
    camera TEXT,
    lens TEXT,
    iso TEXT,
    shutter TEXT,
    aperture TEXT,
    focal TEXT
);
CREATE TABLE IF NOT EXISTS labels (
    path TEXT PRIMARY KEY,
    keywords TEXT,
    description TEXT,
    people TEXT,
    model TEXT,
    created_at TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
    keywords, description, path
);
"""


def db(readonly=False):
    if not readonly:
        os.makedirs(THUMBS, exist_ok=True)
        os.makedirs(LABELS, exist_ok=True)
        os.makedirs(REVUE, exist_ok=True)
        c = sqlite3.connect(DB_PATH, timeout=60)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA busy_timeout=60000")
        cols = [r[1] for r in c.execute("PRAGMA table_info(media)").fetchall()]
        if "removed" not in cols:
            c.execute("ALTER TABLE media ADD COLUMN removed INTEGER DEFAULT 0")
            c.execute("ALTER TABLE media ADD COLUMN removed_at TEXT")
            c.commit()
        if "source" not in cols:
            c.execute("ALTER TABLE media ADD COLUMN source TEXT DEFAULT 'phase1'")
            c.commit()
    else:
        uri = "file:%s?mode=ro" % urllib.parse.quote(DB_PATH)
        c = sqlite3.connect(uri, uri=True, timeout=60)
        c.execute("PRAGMA busy_timeout=60000")
    c.row_factory = sqlite3.Row
    return c


def init_db(args=None):
    c = db()
    c.executescript(SCHEMA)
    c.commit()
    print("Base prete: %s" % DB_PATH)


# ---------------------------------------------------------------- listing

def cmd_list(args):
    f = Fetcher()
    body = (
        '<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:oc="%s"><d:prop>'
        "<oc:fileid/><d:getcontenttype/><d:getcontentlength/>"
        "<d:getlastmodified/><d:resourcetype/></d:prop></d:propfind>" % OC
    )
    req = urllib.request.Request(
        dav_url(args.path), data=body.encode(), method="PROPFIND",
        headers={"Depth": "infinity", "Content-Type": "application/xml; charset=utf-8",
                 "Authorization": auth_header(),
                 "User-Agent": "NodPhotosIndex/1.0"})
    with urllib.request.urlopen(req, timeout=180) as r:
        raw = r.read().decode("utf-8", "replace")
    root = ET.fromstring(raw)

    rows = []
    for res in root.findall(".//d:response", NS):
        href = res.find(".//d:href", NS)
        if href is None:
            continue
        href = urllib.parse.unquote(href.text)
        if href.endswith("/"):
            continue
        path = href_to_path(href)
        if path.startswith("Photos/Index/") or path.startswith("Photos/RECHERCHE -"):
            continue  # dossiers systeme de l'index, jamais comptes comme photos
        def txt(tag, ns=NS):
            e = res.find(".//" + tag, ns)
            return e.text if e is not None else None
        fid = txt("oc:fileid")
        if not fid:
            continue
        size = txt("d:getcontentlength")
        mt = txt("d:getlastmodified")
        name = path.rsplit("/", 1)[-1]
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        rows.append((path, fid, int(size) if size else 0, mt, ext,
                     path.rsplit("/", 1)[0] if "/" in path else ""))

    c = db()
    now = datetime.now(timezone.utc).isoformat()
    for attempt in range(10):
        try:
            c.executemany(
                """INSERT INTO media(path,fileid,size,mtime,ext,dir,indexed_at)
                   VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(path) DO UPDATE SET
                     fileid=excluded.fileid, size=excluded.size, mtime=excluded.mtime,
                     ext=excluded.ext, dir=excluded.dir""",
                [(p, fi, s, m, e, d, now) for p, fi, s, m, e, d in rows])
            c.commit()
            break
        except sqlite3.OperationalError as e:
            if "lock" not in str(e) or attempt == 9:
                raise
            print("  base occupée, nouvelle tentative dans 20 s (%d/10)" % (attempt + 1),
                  flush=True)
            time.sleep(20)
    print("%d fichiers listes sous %s" % (len(rows), args.path))
    return c, {r[0] for r in rows}


# ---------------------------------------------------------------- path filter

# --path P matches P itself and files under P/ (subfolders included).
# It does not match a sibling prefix such as P plus extra characters
# (e.g. "A/B" does not match "A/BC/..."). Trailing slashes on P are ignored.
# LIKE wildcards in the folder name (%, _ and the escape character) are escaped.
LIKE_ESCAPE = "\\"


def _like_escape(value, escape=LIKE_ESCAPE):
    """Escape LIKE wildcards and the escape character in a value used as a LIKE pattern."""
    return (
        value.replace(escape, escape + escape)
             .replace("%", escape + "%")
             .replace("_", escape + "_")
    )


def folder_path_clause(folder, column="path"):
    """Return (" AND ...", params) restricting `column` to folder + descendants.

    Empty or None folder yields no extra clause. The clause is safe to append
    to an existing WHERE and must be placed before ORDER BY.
    """
    if not folder:
        return "", ()
    folder = folder.rstrip("/")
    if not folder:
        return "", ()
    pattern = _like_escape(folder) + "/%"
    clause = " AND ({col} = ? OR {col} LIKE ? ESCAPE '\\')".format(col=column)
    return clause, (folder, pattern)


def media_select(where_sql, path=None, column="path", order_column=None):
    """Build SELECT ... WHERE ... [AND folder filter] ORDER BY ....

    `where_sql` must include the WHERE clause and must not include ORDER BY.
    """
    extra, params = folder_path_clause(path, column=column)
    order_column = order_column or column
    return where_sql + extra + " ORDER BY " + order_column, params


def dated_sibling_query(directory, stem, path):
    """SQL + params for a same-directory sibling with EXIF date, any extension.

    Intended semantics (original `dir + '/' + stem + '.%'`, with wildcards
    escaped and the directory pinned):
    - same directory only, not subfolders (`m.dir = directory`; otherwise
      LIKE '%' could match a slash and reach a nested path);
    - stem uses os.path.splitext(basename): only the last suffix is stripped,
      'a.b.jpg' looks for 'a.b.<any ext>' (e.g. 'a.b.png'), not 'a.*'
      ('a.jpg' / 'a.x.jpg' do not match);
    - the only wildcard is the final '%', so 'a.b.%' can still match a
      longer suffix such as 'a.b.tar.gz' — same as the original LIKE.
    `directory` and `stem` may contain '%', '_' or the escape character.
    """
    directory = directory or ""
    pattern = _like_escape(directory + "/" + stem + ".") + "%"
    sql = (
        "SELECT e.taken_at FROM media m JOIN exif e ON e.path=m.path "
        "WHERE m.removed=0 AND m.dir = ? AND m.path LIKE ? ESCAPE '\\' "
        "AND m.path<>? AND e.taken_at IS NOT NULL LIMIT 1"
    )
    return sql, (directory, pattern, path)


# ---------------------------------------------------------------- miniatures

def cmd_fetch(args):
    c = db()
    f = Fetcher(delay=0.0)
    q, params = media_select(
        "SELECT path,fileid FROM media WHERE thumb_done=0 AND removed=0",
        path=args.path,
    )
    rows = c.execute(q, params).fetchall()
    if args.limit:
        rows = rows[: args.limit]
    print("Miniatures a traiter: %d" % len(rows), flush=True)

    def thumb_path(fileid):
        """retourne le chemin de la vignette presente sur disque, quel que soit
        son format (.jpg pour les photos et videos, .png, .gif...)."""
        for ext in (".jpg", ".png", ".gif", ".bmp", ".webp"):
            p = os.path.join(THUMBS, fileid + ext)
            if os.path.exists(p):
                return p
        return None

    def one(r):
        dest = os.path.join(THUMBS, r["fileid"] + ".jpg")
        if os.path.exists(dest):
            return True
        try:
            data, st = f.get(preview_url(r["fileid"]), binary=True)
        except Exception as e:
            print("  ERREUR %s : %s" % (r["path"], e), flush=True)
            return False
        if not data:
            return False
        # Nextcloud renvoie l'image au format d'origine pour les PNG et GIF,
        # et un JPEG pour les photos et videos. On accepte tout format
        # d'image reconnu, pas seulement le JPEG.
        ext = None
        for magic, e in ((b"\xff\xd8", ".jpg"), (b"\x89PNG", ".png"),
                         (b"GIF8", ".gif"), (b"BM", ".bmp"),
                         (b"\x00\x00\x01\x00", ".ico"), (b"RIFF", ".webp")):
            if data[:len(magic)] == magic:
                ext = e
                break
        if ext is None:
            print("  FORMAT INCONNU %s (%s...)" % (r["path"], data[:4].hex()), flush=True)
            return False
        if ext == ".jpg":
            final = dest
        else:
            final = os.path.join(THUMBS, r["fileid"] + ext)
        with open(final, "wb") as fh:
            fh.write(data)
        return True

    # Validation progressive : la base est mise a jour fichier par fichier,
    # pour que le travail survive a une interruption.
    from concurrent.futures import ThreadPoolExecutor, as_completed

    done = 0
    ko = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(one, r): r for r in rows}
        for fut in as_completed(futs):
            r = futs[fut]
            try:
                fut.result()
            except Exception as e:
                print("  ERREUR %s : %s" % (r["path"], e), flush=True)
            dest = thumb_path(r["fileid"])
            if dest:
                c.execute("UPDATE media SET thumb=?, thumb_done=1 WHERE path=?",
                          (dest, r["path"]))
                done += 1
            else:
                ko += 1
            n = done + ko
            if n % 200 == 0:
                c.commit()
                dt = max(1e-9, time.time() - t0)
                rate = n / dt * 60.0
                reste = int((len(rows) - n) / max(1e-9, rate / 60.0))
                print("  %d/%d  (%.0f/min, reste ~%d min, echecs=%d)"
                      % (n, len(rows), rate, reste, ko), flush=True)
    c.commit()
    print("Miniatures: %d/%d (echecs %d)" % (done, len(rows), ko))


# ---------------------------------------------------------------- EXIF

def _ratio(val):
    try:
        return float(val)
    except Exception:
        return None


def _gps(tags):
    """Extrait latitude/longitude depuis les tags GPS d'exifread.

    Dans exifread 3.5.1, un tag est un objet IfdTag dont l'attribut
    `values` contient la liste reelle : pour un tag Ratio, une liste de
    Ratio (Fraction) ; pour un tag ASCII, une chaine. Il faut donc
    dereferencer `.values` avant toute conversion.
    """
    def raw(tag):
        """renvoie la valeur utile d'un tag : .values si present, sinon le tag."""
        if tag is None:
            return None
        vals = getattr(tag, "values", None)
        if vals is None:
            return tag
        if isinstance(vals, (str, bytes)):
            return vals
        if isinstance(vals, (list, tuple)):
            return list(vals)
        return vals

    def num(v):
        """convertit un element en float (Ratio, int, str...)."""
        if v is None:
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            pass
        except ZeroDivisionError:
            # Ratio 0/0 : coordonnee absente
            return None
        # Ratio de exifread : Fraction, donc float() marche deja.
        # certains tags utilisent .num/.den
        n = getattr(v, "num", None)
        d = getattr(v, "den", None)
        if n is not None and d:
            try:
                return float(n) / float(d)
            except (TypeError, ValueError, ZeroDivisionError):
                return None
        return None

    def dms(tag, ref):
        vals = raw(tag)
        if vals is None:
            return None
        if not isinstance(vals, (list, tuple)):
            vals = [vals]
        nums = [num(x) for x in vals[:3]]
        nums = [x for x in nums if x is not None]
        if len(nums) < 2:
            return None
        d = nums[0]
        m = nums[1]
        s = nums[2] if len(nums) > 2 else 0.0
        val = d + m / 60.0 + s / 3600.0
        r = raw(ref)
        if r is not None:
            r = str(r).strip()
            if r.upper().startswith(("S", "W")):
                val = -val
        return val

    lat = dms(tags.get("GPS GPSLatitude"), tags.get("GPS GPSLatitudeRef"))
    lon = dms(tags.get("GPS GPSLongitude"), tags.get("GPS GPSLongitudeRef"))
    bloque = any(k.startswith("GPS ") for k in tags)
    if lat is None or lon is None:
        return None, None, ("vide" if bloque else "absent")
    if not (-90 <= lat <= 90):
        lat = None
    if not (-180 <= lon <= 180):
        lon = None
    if lat is None or lon is None:
        return None, None, "vide"
    if abs(lat) < 1e-9 and abs(lon) < 1e-9:
        # bloc GPS present mais coordonnees masquees (0,0,0) : c'est une
        # propriete du fichier, pas une position reelle.
        return None, None, "vide"
    return lat, lon, "ok"


def cmd_exif(args):
    import exifread

    c = db()
    f = Fetcher(delay=0.0)
    q, params = media_select(
        "SELECT path,fileid FROM media WHERE exif_done=0 AND removed=0",
        path=args.path,
    )
    rows = c.execute(q, params).fetchall()
    if args.limit:
        rows = rows[: args.limit]
    print("EXIF a traiter: %d" % len(rows), flush=True)

    def one(r):
        try:
            data, st = f.get(dav_url(r["path"]),
                             headers={"Range": "bytes=0-131071"}, binary=True)
        except Exception as e:
            print("  ERREUR %s : %s" % (r["path"], e), flush=True)
            return None
        try:
            tags = exifread.process_file(io.BytesIO(data), details=False,
                                         extract_thumbnail=False)
        except Exception as e:
            print("  EXIF illisible %s : %s" % (r["path"], e), flush=True)
            return (r["path"], None, "illisible")

        def g(*names):
            for n in names:
                if n in tags:
                    return str(tags[n])
            return None

        taken = g("EXIF DateTimeOriginal", "Image DateTime")
        if taken:
            taken = taken.replace(":", "-", 2)
            # certains appareils écrivent 0000:00:00:00 : date inexistante
            if taken.startswith("0000-00-00") or taken.startswith("0000-00"):
                taken = None
        la, lo, etat = _gps(tags)
        cam = " ".join(x for x in (g("Image Make"), g("Image Model")) if x) or None
        vals = (r["path"], taken, la, lo, cam,
                g("EXIF LensModel"), g("EXIF ISOSpeedRatings"),
                g("EXIF ExposureTime"), g("EXIF FNumber"),
                g("EXIF FocalLength"))
        if not any(v is not None for v in vals[1:]):
            # aucune donnee exploitable (video, PNG, fichier sans EXIF)
            return (r["path"], None, etat)
        return (r["path"], vals, etat)

    # Idem : progression ecrite en base au fur et a mesure.
    from concurrent.futures import ThreadPoolExecutor, as_completed

    done = 0
    ko = 0
    vide = 0
    sans = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(one, r): r for r in rows}
        for fut in as_completed(futs):
            r = futs[fut]
            try:
                res = fut.result()
            except Exception as e:
                res = None
                print("  ERREUR %s : %s" % (r["path"], e), flush=True)
            if res is None:
                ko += 1
                continue
            path, payload, etat = res
            if etat == "vide":
                vide += 1
            if payload:
                c.execute(
                    """INSERT OR REPLACE INTO exif(path,taken_at,gps_lat,gps_lon,camera,
                        lens,iso,shutter,aperture,focal)
                       VALUES(?,?,?,?,?,?,?,?,?,?)""", payload)
            else:
                sans += 1
            c.execute("UPDATE media SET exif_done=1 WHERE path=?", (path,))
            done += 1
            n = done + ko
            if n % 200 == 0:
                c.commit()
                dt = max(1e-9, time.time() - t0)
                rate = n / dt * 60.0
                reste = int((len(rows) - n) / max(1e-9, rate / 60.0))
                print("  %d/%d  (%.0f/min, reste ~%d min, erreurs=%d)"
                      % (n, len(rows), rate, reste, ko), flush=True)
    c.commit()
    print("EXIF: %d/%d (erreurs %d, bloc GPS vide %d, sans aucune donnee %d)"
          % (done, len(rows), ko, vide, sans))


# ---------------------------------------------------------------- vision

def cmd_pending(args):
    c = db(readonly=True)
    q, params = media_select(
        "SELECT m.path,m.thumb FROM media m WHERE m.label_done=0 AND m.thumb_done=1 AND m.removed=0",
        path=args.path,
        column="m.path",
    )
    rows = c.execute(q, params).fetchall()
    if args.limit:
        rows = rows[: args.limit]
    out = [{"path": r["path"], "thumb": local_thumb(r["thumb"])} for r in rows]
    print(json.dumps(out, ensure_ascii=False, indent=1))
    print("--- %d fichiers en attente ---" % len(out), file=sys.stderr)


def cmd_label(args):
    with open(args.file, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        data = data.get("items", [data])
    c = db()
    now = datetime.now(timezone.utc).isoformat()
    for it in data:
        path = it.get("path")
        if not path:
            continue
        kw = it.get("keywords") or []
        if isinstance(kw, str):
            kw = [kw]
        kw = [k.strip().lower() for k in kw if k and k.strip()]
        desc = (it.get("description") or "").strip()
        people = it.get("people") or []
        if isinstance(people, str):
            people = [people]
        model = it.get("model") or ""
        c.execute(
            """INSERT OR REPLACE INTO labels(path,keywords,description,people,model,created_at)
               VALUES(?,?,?,?,?,?)""",
            (path, " ".join(kw), desc, " ".join(people), model, now))
        c.execute("DELETE FROM fts WHERE path=?", (path,))
        c.execute("INSERT INTO fts(keywords,description,path) VALUES(?,?,?)",
                  (" ".join(kw), desc, path))
        c.execute("UPDATE media SET label_done=1, label_model=? WHERE path=?",
                  (model, path))
    c.commit()
    print("%d descriptions enregistrees" % len(data))


# ---------------------------------------------------------------- recherche

def cmd_search(args):
    c = db(readonly=True)
    q = args.query.strip().lower()
    terms = [t for t in q.split() if len(t) > 1]
    if not terms:
        print("requete vide")
        return
    match = " OR ".join('"%s"' % t.replace('"', "") for t in terms)

    sql = """
    SELECT m.path, m.size, m.ext, e.taken_at, e.gps_lat, e.gps_lon, e.camera,
           l.keywords, l.description
    FROM fts f
    JOIN media m ON m.path = f.path
    LEFT JOIN exif e ON e.path = m.path
    LEFT JOIN labels l ON l.path = m.path
    WHERE f.fts MATCH ? AND m.removed=0
    """
    rows = c.execute(sql, (match,)).fetchall()

    if args.date:
        rows = [r for r in rows if r["taken_at"] and args.date in r["taken_at"]]
    if args.near:
        import math
        la0, lo0 = args.near
        out = []
        for r in rows:
            if r["gps_lat"] is None:
                continue
            dlat = (r["gps_lat"] - la0) * 111.0
            dlon = (r["gps_lon"] - lo0) * 111.0 * math.cos(math.radians(la0))
            if math.hypot(dlat, dlon) <= args.within:
                out.append(r)
        rows = out

    print("%d resultats" % len(rows))
    for r in rows[: args.limit]:
        print("- %s | %s | %s" % (r["path"], r["taken_at"] or "-", r["description"] or ""))


def cmd_status(args):
    c = db(readonly=True)
    for col in ("media", "exif", "labels"):
        n = c.execute("SELECT COUNT(*) FROM %s" % col).fetchone()[0]
        print("%-8s %d" % (col, n))
    row = c.execute("SELECT COUNT(*) n FROM media WHERE removed=1").fetchone()
    if row["n"]:
        print("supprimes %d" % row["n"])
    row = c.execute("""SELECT COUNT(*) n FROM media WHERE thumb_done=1""").fetchone()
    print("miniatures %d" % row["n"])
    row = c.execute("""SELECT COUNT(*) n FROM media WHERE exif_done=1""").fetchone()
    print("exif       %d" % row["n"])
    row = c.execute("""SELECT COUNT(*) n FROM media WHERE label_done=1""").fetchone()
    print("labels     %d" % row["n"])
    row = c.execute("""SELECT COUNT(*) n FROM exif
                       WHERE gps_lat IS NOT NULL AND gps_lon IS NOT NULL""").fetchone()
    print("gps        %d" % row["n"])
    row = c.execute("""SELECT COUNT(*) n FROM exif WHERE taken_at IS NOT NULL""").fetchone()
    print("dates      %d" % row["n"])


# ---------------------------------------------------------------- entretien

def cmd_sync(args):
    """Entretien : diff du drive contre la base.
    - un PROPFIND unique met la table media a jour (nouveaux + modifications)
    - les deplacements (meme fileid, autre chemin) sont reconnus : les etats
      miniatures/EXIF/etiquettes suivent le fichier, l'ancien chemin est marque
      supprime
    - les fichiers absents du drive sont marques removed=1 (jamais effaces de
      la base : une suppression accidentelle ne detruit pas l'index)
    - les nouveaux fichiers d'une annee deja entierement etiquetee sont mis en
      attente d'etiquetage vision (manifeste JSON en sortie)
    """
    c = db()
    # nettoyage : dossiers systeme jamais considers comme du contenu photo
    # - Photos/Index/        : sauvegarde de l'index sur le drive
    # - Photos/RECHERCHE -*  : copies temporaires des resultats de recherche
    c.execute("DELETE FROM fts WHERE path LIKE 'Photos/Index/%' "
              "OR path LIKE 'Photos/RECHERCHE -%'")
    c.execute("DELETE FROM media WHERE path LIKE 'Photos/Index/%' "
              "OR path LIKE 'Photos/RECHERCHE -%'")
    c.commit()  # libere le verrou d'ecriture avant le listing (connexion c2)
    # rattrapage : les fichiers listes mais jamais enrichis (interruption entre
    # listing et vignettes/EXIF) viennent d'une sync, pas du backlog nocturne
    # (la phase 1 avait enrichi 100 % des fichiers) ; on les marque comme tels.
    c.execute("UPDATE media SET source='sync' "
              "WHERE removed=0 AND source<>'sync' AND (thumb_done=0 OR exif_done=0)")
    c.commit()
    known = {r["path"]: dict(r) for r in c.execute(
        "SELECT path,fileid,thumb_done,exif_done,label_done,label_model,thumb "
        "FROM media WHERE removed=0").fetchall()}
    # fileids des lignes actuellement marquees supprimees, AVANT le listing :
    # apres, cmd_list aura ecrase le fileid par celui du drive
    removed_before = {r["path"]: r["fileid"] for r in c.execute(
        "SELECT path,fileid FROM media WHERE removed=1").fetchall()}

    # 1. listing complet (une requete) : met a jour + insere les nouveaux.
    #    now_tree = les chemins reellement listes sur le drive a cet instant
    #    (les lignes de base encore removed=0 mais absentes du drive sont
    #    des fichiers supprimes depuis la derniere sync : traites en step 3).
    c2, now_tree = cmd_list(argparse.Namespace(path="Photos/"))

    added = []
    for p in now_tree - set(known):
        added.append(p)

    # 2. deplacements : meme fileid present sur un autre chemin
    moved = 0
    still_new = []
    for p in added:
        r = c2.execute("SELECT fileid,thumb_done,exif_done,label_done,label_model,thumb "
                       "FROM media WHERE path=?", (p,)).fetchone()
        if not r or not r["fileid"]:
            still_new.append(p)
            continue
        old = c2.execute(
            "SELECT path FROM media WHERE fileid=? AND path<>? AND removed=0 "
            "AND (thumb_done=1 OR exif_done=1 OR label_done=1) LIMIT 1",
            (r["fileid"], p)).fetchone()
        if old:
            c2.execute(
                """UPDATE media SET thumb=?, thumb_done=?, exif_done=?,
                   label_done=?, label_model=? WHERE path=?""",
                (r["thumb"], r["thumb_done"], r["exif_done"],
                 r["label_done"], r["label_model"], p))
            c2.execute("UPDATE media SET removed=1, removed_at=? WHERE path=?",
                       (datetime.now(timezone.utc).isoformat(), old["path"]))
            moved += 1
        else:
            still_new.append(p)
    added = still_new

    # 3. suppressions : presents en base, absents du drive
    removed = 0
    for p in set(known) - now_tree:
        c2.execute("UPDATE media SET removed=1, removed_at=? WHERE path=?",
                   (datetime.now(timezone.utc).isoformat(), p))
        removed += 1

    # 4. retablis : marques supprimes mais de retour sur le drive
    #    (si le fileid a change, c'est un autre contenu sous le meme chemin :
    #    on reprend tout le cycle miniatures/EXIF/etiquettes)
    restored = 0
    for r in c2.execute("SELECT path,fileid FROM media WHERE removed=1").fetchall():
        if r["path"] in now_tree:
            same = removed_before.get(r["path"]) == r["fileid"]
            if same:
                c2.execute("UPDATE media SET removed=0, removed_at=NULL WHERE path=?",
                           (r["path"],))
            else:
                c2.execute(
                    """UPDATE media SET removed=0, removed_at=NULL,
                       thumb_done=0, exif_done=0, label_done=0 WHERE path=?""",
                       (r["path"],))
                c2.execute("DELETE FROM labels WHERE path=?", (r["path"],))
                c2.execute("DELETE FROM fts WHERE path=?", (r["path"],))
            restored += 1

    # 4bis. contenu remplace a chemin identique (fileid change, fichier toujours
    # present) : les anciennes vignette/EXIF/etiquettes ne decrivent plus le
    # bon contenu, on reprend le cycle complet.
    changed = 0
    changed_paths = []
    for p, row in known.items():
        if p not in now_tree:
            continue
        cur_row = c2.execute("SELECT fileid FROM media WHERE path=?", (p,)).fetchone()
        if cur_row and cur_row["fileid"] and cur_row["fileid"] != row["fileid"]:
            c2.execute(
                """UPDATE media SET thumb_done=0, exif_done=0, label_done=0,
                   source='sync' WHERE path=?""", (p,))
            c2.execute("DELETE FROM labels WHERE path=?", (p,))
            c2.execute("DELETE FROM fts WHERE path=?", (p,))
            changed += 1
            changed_paths.append(p)
    c2.commit()

    # 4ter. les ajouts du diff (et les remplacements) appartiennent a la sync :
    # ils sont exclus du test de couverture des annees (c'est precisement leur
    # file d'etiquetage) et jamais confondus avec le backlog nocturne.
    sync_paths = list(added) + changed_paths
    for i in range(0, len(sync_paths), 500):
        chunk = sync_paths[i:i + 500]
        c2.execute(
            "UPDATE media SET source='sync' WHERE source<>'sync' AND path IN (%s)"
            % ",".join("?" * len(chunk)), chunk)
    c2.commit()

    # 5. miniatures + EXIF de tout ce qui manque : les ajouts du diff, mais
    #    aussi le rattrapage apres une interruption entre le listing et
    #    l'enrichissement (reprise assuree par thumb_done/exif_done). Les
    #    commandes sont des no-ops quand rien n'est en attente.
    pending_meta = c2.execute(
        "SELECT COUNT(*) n FROM media WHERE removed=0 AND (thumb_done=0 OR exif_done=0)"
    ).fetchone()["n"]
    if pending_meta:
        cmd_fetch(argparse.Namespace(limit=None, path=None))
        cmd_exif(argparse.Namespace(limit=None, path=None))
    fetched = c2.execute(
        "SELECT COUNT(*) n FROM media WHERE removed=0 "
        "AND thumb_done=1 AND exif_done=1").fetchone()["n"]

    # 6. etiquettes vision : uniquement les annees deja couvertes par la
    #    phase 2 (regle validee par l'owner). Une annee est couverte quand
    #    tous ses fichiers sont etiquetes, hors les fichiers apportes par la
    #    sync (source='sync') qui constituent precisement sa file d'etiquetage.
    #    Une annee en cours de rattrapage nocturne (vieux fichiers du backlog
    #    non etiquetes) n'est jamais couverte : la sync ne fausse jamais la
    #    passe nocturne, meme quand elle la croise a 5h.
    covered = [r[0] for r in c2.execute(
        """SELECT substr(path, 8, 4) AS y FROM media
           WHERE removed=0 AND substr(path, 8, 4) GLOB '[0-9][0-9][0-9][0-9]'
           GROUP BY substr(path, 8, 4)
           HAVING COUNT(*) > 0
              AND SUM(CASE WHEN label_done=1 OR source='sync'
                           THEN 1 ELSE 0 END) = COUNT(*)
           ORDER BY y""").fetchall()]
    to_label = []
    for r in c2.execute(
            """SELECT m.path, m.thumb FROM media m
               WHERE m.removed=0 AND m.label_done=0 AND m.thumb_done=1
                 AND m.source='sync'
                 AND substr(m.path, 8, 4) GLOB '[0-9][0-9][0-9][0-9]'
               ORDER BY m.path""").fetchall():
        y = r["path"].split("/")[1]
        if y in covered:
            to_label.append({"path": r["path"], "thumb": r["thumb"]})

    summary = {
        "listed": len(now_tree), "added": len(added), "moved": moved,
        "removed": removed, "restored": restored, "changed": changed,
        "fetched": fetched, "meta_restante": pending_meta,
        "covered_years": covered,
        "to_label": to_label,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print("listes %d | nouveaux %d | deplaces %d | supprimes %d | retablis %d | remplaces %d"
              % (summary["listed"], summary["added"], moved, removed, restored, changed))
        print("a enrichir: %d | metadata completes: %d" % (pending_meta, fetched))
        print("annees couvertes: %s" % ", ".join(covered))
        print("a etiqueter: %d" % len(to_label))
        for it in to_label:
            print("  - %s" % it["path"])


# ---------------------------------------------------------------- rangement

from datetime import date as _date, datetime as _dt

MONTHS_FR = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet",
             "Août", "Septembre", "Octobre", "Novembre", "Décembre"]

# dossiers racine traites comme des collections continues : jamais dissous
KEEP_ROOTS = ("my face", "go keto", "crossfit", "wallpapers", "les animaux",
              "grogu", "safrounet", "vidéo marius", "video marius")

YEAR_MIN = 1990          # en deca : scan, pas une prise de vue
MAX_FUTURE_DAYS = 1      # tolerance de fuseau


def _strip_acc(s):
    import unicodedata
    s = unicodedata.normalize("NFD", s or "")
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()


def _month_number(name):
    """Numero de mois porte par un nom de dossier, ou None."""
    import re as _re
    m = _re.match(r"^\s*(\d{1,2})(?!\d)", name)
    if m:
        n = int(m.group(1))
        return n if 1 <= n <= 12 else None
    flat = _strip_acc(name)
    for i, mm in enumerate(MONTHS_FR, 1):
        if flat.startswith(_strip_acc(mm)):
            return i
    return None


def _month_dir_map(c):
    """(annee, mois) -> nom de dossier existant a reutiliser.

    Priorite : 'MM - Mois' canonique, puis 'MM - autre libelle', puis 'YYYY-MM',
    puis 'Mois YYYY'. On ne cree jamais un doublon de dossier de mois.
    """
    import re as _re
    best = {}
    for r in c.execute("SELECT DISTINCT dir FROM media").fetchall():
        d = r["dir"] or ""
        parts = d.split("/")
        if len(parts) != 3 or not parts[1].isdigit():
            continue
        try:
            year = int(parts[1])
        except ValueError:
            continue
        sub = parts[2]
        m = _month_number(sub)
        if not m:
            continue
        if _re.match(r"^\d{2} - ", sub):
            prio = 4 if _strip_acc(sub) == _strip_acc("%02d - %s" % (m, MONTHS_FR[m - 1])) else 3
        elif _re.match(r"^\d{4}-\d{2}$", sub):
            prio = 2
        else:
            prio = 1
        key = (year, m)
        if key not in best or prio > best[key][0]:
            best[key] = (prio, sub)
    return {k: v[1] for k, v in best.items()}


def _month_dir_for(mmap, year, month):
    return mmap.get((year, month)) or "%02d - %s" % (month, MONTHS_FR[month - 1])


RE_EPOCH13 = None
RE_DT14 = None


def parse_filename_date(path):
    """Date portee par le nom du fichier, ou None. Retourne (date, motif)."""
    import re as _re
    global RE_EPOCH13, RE_DT14
    if RE_EPOCH13 is None:
        RE_EPOCH13 = _re.compile(r"(?<!\d)(1[0-9]{12})(?!\d)")
        RE_DT14 = _re.compile(r"(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})(\d{6})(?!\d)")
    b = os.path.basename(path)
    for pat, kind in (
        # IMG_20211017_123456, PXL_20250817_181745029, VID-20140208-WA0001,
        # 2021-10-17 12.34.56, Screenshot_2021-10-17-12-34-56
        (r"(?<!\d)((?:19|20)\d{2})[-_]?(\d{2})[-_]?(\d{2})(?!\d)", "nom"),
    ):
        for m in _re.finditer(pat, b):
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if 1 <= mo <= 12 and 1 <= d <= 31:
                try:
                    return _date(y, mo, d), kind
                except ValueError:
                    pass
    m = RE_DT14.search(b)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return _date(y, mo, d), "nom"
        except ValueError:
            pass
    m = RE_EPOCH13.search(b)
    if m:
        try:
            dt = _dt.fromtimestamp(int(m.group(1)) / 1000.0,
                                                 tz=timezone.utc)
            if 2005 <= dt.year <= _date.today().year:
                return dt.date(), "nom"
        except (ValueError, OSError, OverflowError):
            pass
    return None


def _scope_of(path):
    """Classe un chemin. Retourne (genre, annee_du_chemin) ou (None, None)."""
    parts = path.split("/")
    if len(parts) < 3 or parts[0] != "Photos":
        return None, None
    head = parts[1]
    if head == "Index" or head.startswith("RECHERCHE -"):
        return None, None
    if head.isdigit() and len(head) == 4:
        year = int(head)
        if len(parts) >= 4 and (parts[2] == "Non classé" or parts[2].startswith("Photos from ")):
            return "annee_vrac", year
        if len(parts) == 3:
            return "annee_racine", year
        return None, None
    if any(k in head.lower() for k in KEEP_ROOTS):
        return None, None
    return "racine_theme", None


def _exif_date(c, path):
    r = c.execute("SELECT taken_at FROM exif WHERE path=?", (path,)).fetchone()
    if not r or not r["taken_at"]:
        return None
    try:
        return _date.fromisoformat(str(r["taken_at"])[:10])
    except ValueError:
        return None


def build_sort_plan(c, include_year_root=True):
    """Construit la table de propositions de rangement (aucune ecriture)."""
    mmap = _month_dir_map(c)
    rows = c.execute(
        """SELECT m.path, m.size, m.dir, m.ext, m.thumb
           FROM media m WHERE m.removed=0 AND m.path LIKE 'Photos/%'
           ORDER BY m.path""").fetchall()
    today = _date.today()
    plan = []
    for r in rows:
        kind, pyear = _scope_of(r["path"])
        if not kind:
            continue
        if kind == "annee_racine" and not include_year_root:
            continue
        ex = _exif_date(c, r["path"])
        fn = parse_filename_date(r["path"])
        fdate = fn[0] if fn else None
        status, reason, date, src = "ok", "", None, ""
        if ex and fdate:
            if abs((ex - fdate).days) <= 2:
                date, src = ex, "exif"
                if ex != fdate:
                    reason = "exif/nom a %d j (fuseau)" % abs((ex - fdate).days)
            else:
                status = "douteux"
                reason = "exif %s vs nom %s" % (ex, fdate)
        elif ex:
            date, src = ex, "exif"
        elif fdate:
            date, src = fdate, "nom"
        else:
            status = "sans_date"
            reason = "aucune date"
            # indice : un frere de meme racine porte une date (proposition only)
            stem = os.path.splitext(os.path.basename(r["path"]))[0]
            if stem:
                q, params = dated_sibling_query(r["dir"], stem, r["path"])
                sib = c.execute(q, params).fetchone()
                if sib and sib["taken_at"]:
                    reason = "aucune date ; frere date %s" % str(sib["taken_at"])[:10]
        if status == "ok":
            if date.year < YEAR_MIN or date > today + timedelta(days=MAX_FUTURE_DAYS):
                status, reason = "douteux", "date hors plage (%s)" % date
            elif pyear and date.year != pyear:
                status, reason = "douteux", "annee du chemin %d vs date %s" % (pyear, date)
        target = ""
        if status == "ok":
            target = "Photos/%04d/%s/%s" % (date.year,
                                            _month_dir_for(mmap, date.year, date.month),
                                            os.path.basename(r["path"]))
        plan.append({
            "path": r["path"], "size": r["size"], "kind": kind,
            "status": status, "reason": reason,
            "date": date.isoformat() if date else "",
            "date_src": src,
            "target": target, "target_dir": os.path.dirname(target) if target else "",
        })
    # ordre de priorite : on nettoie d'abord le vrac des annees, puis les
    # fichiers poses a la racine d'une annee, puis les dossiers thematiques.
    prio = {"annee_vrac": 0, "annee_racine": 1, "racine_theme": 2}
    plan.sort(key=lambda it: (prio.get(it["kind"], 9), it["path"]))
    # collisions : cible deja existante, ou deux sources vers la meme cible
    seen = {}
    existing = {r["path"] for r in c.execute("SELECT path FROM media WHERE removed=0")}
    for it in plan:
        if it["status"] != "ok":
            continue
        t = it["target"]
        if t in existing:
            it["status"], it["reason"] = "conflit", "cible existe deja"
        elif t in seen:
            it["status"], it["reason"] = "conflit", "cible aussi visee par %s" % seen[t]
        else:
            seen[t] = it["path"]
    return plan


def _plan_summary(plan):
    from collections import Counter
    c = Counter((it["kind"], it["status"]) for it in plan)
    return c


def cmd_sortplan(args):
    c = db(readonly=True)
    plan = build_sort_plan(c, include_year_root=not args.no_year_root)
    out = args.out or os.path.join(BASE, "sort_plan.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(plan, fh, ensure_ascii=False, indent=1)
    if args.md:
        by = {}
        for it in plan:
            by.setdefault(it["status"], []).append(it)
        with open(args.md, "w", encoding="utf-8") as fh:
            fh.write("# Table de rangement des photos\n\n")
            for k in ("ok", "douteux", "conflit", "sans_date"):
                v = by.get(k, [])
                fh.write("## %s (%d)\n\n" % (k, len(v)))
                if k == "ok":
                    fh.write("| source | date | origine | cible |\n|---|---|---|---|\n")
                    for it in v:
                        fh.write("| %s | %s | %s | %s |\n" % (
                            it["path"], it["date"], it["date_src"], it["target"]))
                else:
                    fh.write("| source | motif |\n|---|---|\n")
                    for it in v:
                        fh.write("| %s | %s |\n" % (it["path"], it["reason"]))
                fh.write("\n")
    cnt = _plan_summary(plan)
    for kind in ("racine_theme", "annee_vrac", "annee_racine"):
        tot = sum(n for (k, s), n in cnt.items() if k == kind)
        ok = cnt.get((kind, "ok"), 0)
        print("%-14s %4d fichiers : %4d deplacables, %3d douteux, %3d conflits, %3d sans date"
              % (kind, tot, ok, cnt.get((kind, "douteux"), 0),
                 cnt.get((kind, "conflit"), 0), cnt.get((kind, "sans_date"), 0)))
    print("total %d lignes -> %s" % (len(plan), out))


def _dav_request(method, path, headers=None, fetcher=None, retries=5):
    """Requete WebDAV brute (MOVE, MKCOL) avec cadence et reprise 429."""
    f = fetcher or Fetcher()
    h = {"User-Agent": "NodPhotosIndex/1.0", "Authorization": auth_header()}
    if headers:
        h.update(headers)
    for attempt in range(retries):
        f.wait()
        f.last = time.time()
        f.n += 1
        req = urllib.request.Request(dav_url(path), headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status
        except urllib.error.HTTPError as e:
            if e.code == 429:
                back = 120 * (attempt + 1)
                print("  429 -> pause %ds" % back, flush=True)
                time.sleep(back)
                continue
            return e.code
        except urllib.error.URLError:
            time.sleep(15)
    return 0


def _db_move(c, src, dst):
    d = os.path.dirname(dst)
    c.execute("UPDATE media SET path=?, dir=? WHERE path=?", (dst, d, src))
    c.execute("UPDATE exif SET path=? WHERE path=?", (dst, src))
    # fts : on remplace le chemin sans perdre le contenu
    c.execute("UPDATE fts SET path=? WHERE path=?", (dst, src))
    c.execute("UPDATE labels SET path=? WHERE path=?", (dst, src))


def cmd_applymoves(args):
    with open(args.file, encoding="utf-8") as fh:
        plan = json.load(fh)
    rows = [it for it in plan if it["status"] == "ok" and it.get("target")]
    if args.limit:
        rows = rows[: args.limit]
    if args.kinds:
        rows = [it for it in rows if it["kind"] in args.kinds.split(",")]
    c = db()
    fetcher = Fetcher(delay=args.delay)
    mkdir_done = set()
    logp = args.log or os.path.join(BASE, "sort_moves.jsonl")
    ok = conflict = failed = 0
    t0 = time.time()
    with open(logp, "a", encoding="utf-8") as log:
        for i, it in enumerate(rows, 1):
            src, dst = it["path"], it["target"]
            d = it["target_dir"]
            if d not in mkdir_done:
                code = _dav_request("MKCOL", d, fetcher=fetcher)
                if code == 409:
                    # parent manquant : on cree la hierarchie niveau par niveau
                    parts = d.split("/")
                    for i in range(2, len(parts) + 1):
                        sub = "/".join(parts[:i])
                        if sub not in mkdir_done:
                            c2 = _dav_request("MKCOL", sub, fetcher=fetcher)
                            if c2 not in (201, 405, 409):
                                print("  MKCOL %s -> %s" % (sub, c2), flush=True)
                            mkdir_done.add(sub)
                    code = 201
                if code not in (201, 405):
                    print("  MKCOL %s -> %s" % (d, code), flush=True)
                mkdir_done.add(d)
            code = _dav_request("MOVE", src, headers={
                "Destination": dav_url(dst), "Overwrite": "F"}, fetcher=fetcher)
            now = datetime.now(timezone.utc).isoformat()
            if code in (201, 204):
                _db_move(c, src, dst)
                if i % 20 == 0:
                    c.commit()
                ok += 1
                log.write(json.dumps({"t": now, "src": src, "dst": dst, "code": code},
                                     ensure_ascii=False) + "\n")
            elif code == 412:
                # Nextcloud peut renvoyer 412 apres avoir deplace : on verifie
                src_still = _dav_request("PROPFIND", src, fetcher=fetcher,
                                         headers={"Depth": "0"}) not in (404,)
                if not src_still:
                    _db_move(c, src, dst)
                    ok += 1
                    log.write(json.dumps({"t": now, "src": src, "dst": dst,
                                          "code": code, "note": "deplace malgre 412"},
                                         ensure_ascii=False) + "\n")
                    continue
                conflict += 1
                log.write(json.dumps({"t": now, "src": src, "dst": dst, "code": code,
                                      "error": "cible existante"}, ensure_ascii=False) + "\n")
            else:
                failed += 1
                log.write(json.dumps({"t": now, "src": src, "dst": dst, "code": code,
                                      "error": "echec"}, ensure_ascii=False) + "\n")
            if i % 25 == 0 or i == len(rows):
                el = time.time() - t0
                print("%d/%d  ok=%d conflit=%d echec=%d  %.0f s (%.1f s/item)" % (
                    i, len(rows), ok, conflict, failed, el, el / max(i, 1)), flush=True)
    c.commit()
    print("termine : %d deplaces, %d conflits, %d echecs" % (ok, conflict, failed))
    if failed or conflict:
        print("details dans %s" % logp)


def cmd_backup(args):
    """(conservé pour compat) : la sauvegarde se fait avec backup_to_drive.py,
    qui vérifie le verrou de base et chaque envoi par SHA-256."""
    raise SystemExit(
        "Use: python3 backup_to_drive.py (requires the database lock: "
        "db_lock.py acquire, then pull, before any change). Do not run a "
        "substitute that would write to Photos/Index/."
    )


def require_db_lock(cmd):
    """Refuse a database-modifying command unless this machine holds the lock."""
    if os.environ.get("PHOTOS_DB_LOCK_GUARD", "on").lower() == "off":
        print("ATTENTION : PHOTOS_DB_LOCK_GUARD=off, verrou de base non vérifié "
              "(réservé à une copie de test)", file=sys.stderr)
        return
    os.environ.setdefault("PHOTOS_INDEX_DIR", INDEX_DIR)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import db_lock
    except ImportError:
        raise SystemExit("db_lock.py introuvable à côté de photos_index.py : "
                         "commande %s refusée (elle modifie la base)." % cmd)
    if db_lock.local_held() is None:
        raise SystemExit(
            "REFUS : '%s' modifie photos.db et cette machine ne détient pas le "
            "verrou de base (ou il a expiré). Ordre : db_lock.py acquire --owner "
            "<qui> --task <tâche>, puis db_lock.py pull, puis la commande, puis "
            "backup_to_drive.py, puis db_lock.py release." % cmd)


def main():
    p = argparse.ArgumentParser(
        description="Index and search photos/videos on Shadow Drive (WebDAV)."
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init").set_defaults(fn=init_db)

    s = sub.add_parser("list"); s.add_argument("--path", default="Photos/")
    s.set_defaults(fn=cmd_list)

    s = sub.add_parser("fetch"); s.add_argument("--limit", type=int)
    s.add_argument("--path")
    s.set_defaults(fn=cmd_fetch)

    s = sub.add_parser("exif"); s.add_argument("--limit", type=int)
    s.add_argument("--path")
    s.set_defaults(fn=cmd_exif)

    s = sub.add_parser("pending"); s.add_argument("--limit", type=int)
    s.add_argument("--path")
    s.set_defaults(fn=cmd_pending)

    s = sub.add_parser("label"); s.add_argument("--file", required=True)
    s.set_defaults(fn=cmd_label)

    s = sub.add_parser("search"); s.add_argument("--query", required=True)
    s.add_argument("--limit", type=int, default=30)
    s.add_argument("--date")
    s.add_argument("--near", nargs=2, type=float, metavar=("LAT", "LON"))
    s.add_argument("--within", type=float, default=25.0)
    s.set_defaults(fn=cmd_search)

    sub.add_parser("status").set_defaults(fn=cmd_status)

    s = sub.add_parser("sync"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_sync)

    s = sub.add_parser("sortplan"); s.add_argument("--out")
    s.add_argument("--md"); s.add_argument("--no-year-root", action="store_true")
    s.set_defaults(fn=cmd_sortplan)

    s = sub.add_parser("applymoves"); s.add_argument("--file", required=True)
    s.add_argument("--limit", type=int); s.add_argument("--delay", type=float, default=3.0)
    s.add_argument("--kinds"); s.add_argument("--log")
    s.set_defaults(fn=cmd_applymoves)

    sub.add_parser("backup").set_defaults(fn=cmd_backup)

    args = p.parse_args()
    if args.cmd in WRITE_COMMANDS:
        require_db_lock(args.cmd)
    if args.cmd in NETWORK_COMMANDS:
        load_env()
    args.fn(args)


if __name__ == "__main__":
    main()
