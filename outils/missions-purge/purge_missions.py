#!/usr/bin/env python3
"""Purge automatique des missions Nod terminées sur le Shadow Drive.

Supprime les fichiers de mission dans shadow:agent/MISSIONS/ dont le statut
est done/accompli (sans erreur), 30 jours ou plus après la date de
complétion. Les missions failed/échec sont conservées indéfiniment.
Les autres statuts, et tout fichier dont le statut ou la date de
complétion ne peuvent pas être déterminés de façon fiable, sont ignorés.

Ce script ne touche qu'aux fichiers de mission directement dans
agent/MISSIONS/. Il ne supprime jamais agent/MISSIONS/.lock (lecture
seule), ni aucun autre dossier du Drive (Photos/Index/, Photos/RECHERCHE - *,
agent/LOCKS, etc.).

Usage :
  python3 purge_missions.py --dry-run          # défaut, aucune suppression
  python3 purge_missions.py --apply            # à utiliser par la routine
  python3 purge_missions.py --apply --done-days 30

Toutes les commandes rclone passent par flock sur
$DRIVE_LOCK_FILE (défaut ~/photo-indexing/.drive.lock), une à la fois, avec
--transfers 1 --checkers 1 --tpslimit 0.1.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
REMOTE = os.environ.get("PURGE_MISSIONS_REMOTE", "shadow:agent/MISSIONS")
DRIVE_LOCK = Path(os.environ.get("DRIVE_LOCK_FILE", os.path.expanduser("~/photo-indexing/.drive.lock")))
DEFAULT_BASE = Path(os.environ.get("PURGE_MISSIONS_BASE", os.path.expanduser("~/photo-indexing/missions_purge")))
RCLONE_FLAGS = ["--transfers", "1", "--checkers", "1", "--tpslimit", "0.1"]
MIN_RCLONE_GAP = 10.0  # secondes entre deux processus rclone (règle WebDAV)

# Statuts normalisés (accents retirés, minuscule, espaces -> _).
DONE_STATUSES = {
    "done",
    "accompli",
    "accomplie",
    "accomplished",
    "completed",
    "complete",
    "termine",
    "terminee",
    "success",
    "successful",
}
FAILED_STATUSES = {
    "failed",
    "fail",
    "failure",
    "echec",
    "error",
    "erreur",
    "ko",
}
# Connus, à conserver (ni done, ni failed).
OTHER_STATUSES = {
    "pending",
    "in_progress",
    "inprogress",
    "en_cours",
    "running",
    "started",
    "todo",
    "queued",
    "blocked",
    "paused",
    "hold",
    "waiting",
}

# Champs de date de complétion, par ordre de préférence.
COMPLETION_KEYS = (
    "completed_at",
    "finished_at",
    "done_at",
    "ended_at",
    "completed_on",
    "finished_on",
    "date_completion",
    "date_fin",
)

PROTECTED_NAMES = {".lock"}
_last_rclone_mono = 0.0


class ConfigError(Exception):
    """Configuration manquante ou invalide (code de sortie 2)."""


# ---------------------------------------------------------------------------
# Normalisation / parsing (fonctions pures, testables sans réseau)
# ---------------------------------------------------------------------------

def normalize_status(value: str) -> str:
    text = unicodedata.normalize("NFKD", value or "")
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.strip().lower()
    text = text.replace("-", "_").replace(" ", "_")
    text = re.sub(r"_+", "_", text)
    return text


def classify_status(value: str | None) -> str:
    """Retourne 'done', 'failed', 'other' ou 'unknown'."""
    if value is None or not str(value).strip():
        return "unknown"
    norm = normalize_status(str(value))
    if norm in DONE_STATUSES:
        return "done"
    if norm in FAILED_STATUSES:
        return "failed"
    if norm in OTHER_STATUSES:
        return "other"
    return "unknown"


def parse_datetime(value: str) -> datetime | None:
    """Interprète une date ISO (avec ou sans T, fuseau +0100 ou Z)."""
    if value is None:
        return None
    text = str(value).strip().strip("\"'")
    if not text:
        return None
    # "2026-12-01 23:46:00+01:00" -> T
    if re.match(r"^\d{4}-\d{2}-\d{2} ", text):
        text = text.replace(" ", "T", 1)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    # +0100 / -0100 sans deux-points
    text = re.sub(r"([+-])(\d{2})(\d{2})$", r"\1\2:\3", text)
    # Espace avant le fuseau : 2026-12-01T09:08:16 +01:00
    text = re.sub(r"T(\d{2}:\d{2}:\d{2}) ([+-]\d{2}:\d{2})$", r"T\1\2", text)
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=PARIS)
    return dt


def parse_front_matter(text: str) -> dict[str, str]:
    """Lit le premier bloc YAML simple (clé: valeur) en tête du fichier."""
    if not text.startswith("---"):
        return {}
    # Accepte --- ou ---\\n au début, ferme sur la prochaine ligne ---
    rest = text[3:]
    if rest.startswith("\r\n"):
        rest = rest[2:]
    elif rest.startswith("\n"):
        rest = rest[1:]
    end = re.search(r"^---\s*$", rest, re.MULTILINE)
    if not end:
        return {}
    block = rest[: end.start()]
    fields: dict[str, str] = {}
    for raw_line in block.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line == "---":
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in fields:
            fields[key] = value
    return fields


def extract_completion_from_text(text: str) -> tuple[datetime | None, str | None]:
    """Cherche une date de complétion explicite (front-matter, puis corps).

    Retourne (datetime, source) où source décrit le champ trouvé.
    """
    fields = parse_front_matter(text)
    for key in COMPLETION_KEYS:
        if key in fields:
            dt = parse_datetime(fields[key])
            if dt is not None:
                return dt, f"front-matter:{key}"
            return None, f"front-matter:{key}:unparseable"

    # Dans le corps : "completed_at: 2026-..." (ou synonymes), une ligne.
    body = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            body = parts[2]
    key_alt = "|".join(re.escape(k) for k in COMPLETION_KEYS)
    pattern = re.compile(
        rf"(?im)^(?:\*\*)?(?:{key_alt})(?:\*\*)?\s*[:=]\s*(.+?)\s*$"
    )
    match = pattern.search(body)
    if match:
        raw = match.group(1).strip().strip("`\"'")
        # quelle clé a matché
        line = match.group(0)
        found_key = None
        for key in COMPLETION_KEYS:
            if re.search(rf"^{re.escape(key)}\b", line.strip().lstrip("*"), re.I):
                found_key = key
                break
        dt = parse_datetime(raw)
        if dt is not None:
            return dt, f"body:{found_key or 'completed'}"
        return None, f"body:{found_key or 'completed'}:unparseable"
    return None, None


def parse_lock_text(text: str) -> dict[str, Any]:
    """Interprète le fichier agent/MISSIONS/.lock.

    Format constaté le 1er décembre 2026 (43 octets) :
        lock
        mission_id=libre
        timestamp=1796152483

    Un verrou est considéré comme tenu (held) si mission_id est présent
    et différent de 'libre' / 'free' / 'unlocked' / vide.
    """
    result: dict[str, Any] = {
        "held": False,
        "parseable": False,
        "mission_id": None,
        "timestamp": None,
        "timestamp_iso": None,
        "raw_preview": (text or "")[:200],
    }
    if text is None:
        return result
    lines = [ln.strip() for ln in text.replace("\r\n", "\n").split("\n") if ln.strip()]
    fields: dict[str, str] = {}
    for line in lines:
        if "=" in line:
            k, _, v = line.partition("=")
            fields[k.strip().lower()] = v.strip()
        elif ":" in line and not line.lower().startswith("lock"):
            k, _, v = line.partition(":")
            fields[k.strip().lower()] = v.strip()

    mid = fields.get("mission_id") or fields.get("mission") or fields.get("id")
    ts_raw = fields.get("timestamp") or fields.get("ts") or fields.get("time")
    # Première ligne "lock" optionnelle ; on considère parseable si mission_id
    # est présent, ou si le fichier dit clairement "libre" tout seul.
    if mid is not None:
        result["parseable"] = True
        result["mission_id"] = mid
    elif len(lines) == 1 and normalize_status(lines[0]) in {"libre", "free", "unlocked"}:
        result["parseable"] = True
        result["mission_id"] = lines[0].strip()
        mid = result["mission_id"]
    elif fields.get("state"):
        result["parseable"] = True
        state = fields["state"]
        result["mission_id"] = fields.get("mission_id") or state

    if ts_raw:
        if re.fullmatch(r"\d{9,12}", ts_raw):
            try:
                ts = int(ts_raw)
                result["timestamp"] = ts
                result["timestamp_iso"] = datetime.fromtimestamp(
                    ts, tz=timezone.utc
                ).astimezone(PARIS).isoformat()
            except (ValueError, OverflowError, OSError):
                pass
        else:
            dt = parse_datetime(ts_raw)
            if dt is not None:
                result["timestamp"] = int(dt.timestamp())
                result["timestamp_iso"] = dt.astimezone(PARIS).isoformat()

    mid_norm = normalize_status(result["mission_id"] or "")
    free_values = {"", "libre", "free", "unlocked", "none", "null", "released"}
    state_norm = normalize_status(fields.get("state") or "")
    if state_norm in {"pris", "held", "locked", "busy", "in_progress"}:
        result["held"] = True
        result["parseable"] = True
    elif result["parseable"]:
        result["held"] = mid_norm not in free_values
    return result


def is_mission_filename(name: str) -> bool:
    """Fichier de mission : .md à la racine de MISSIONS, pas .lock, pas de slash."""
    if not name or name in PROTECTED_NAMES:
        return False
    base = Path(name).name
    if base != name or name in {".", ".."} or "/" in name or "\\" in name:
        return False
    if name.startswith("."):
        return False
    return name.lower().endswith(".md")


def safe_remote_name(name: str) -> str:
    """Valide un nom avant rclone deletefile. Lève ValueError sinon."""
    if not is_mission_filename(name):
        raise ValueError("nom de fichier de mission refuse : %r" % name)
    return name


def decide_for_file(
    *,
    name: str,
    text: str | None,
    modtime: datetime | None,
    now: datetime,
    done_days: int,
) -> dict[str, Any]:
    """Décide de l'action pour un fichier déjà lu. Sans effet de bord."""
    decision: dict[str, Any] = {
        "file": name,
        "action": "skip",
        "reason": "",
        "mission_id": None,
        "status": None,
        "status_class": None,
        "completed_at": None,
        "completion_source": None,
        "age_days": None,
    }
    if name in PROTECTED_NAMES or name == ".lock":
        decision["reason"] = "protected_lock"
        return decision
    if not is_mission_filename(name):
        decision["reason"] = "not_a_mission_file"
        return decision
    if text is None:
        decision["reason"] = "unreadable"
        return decision

    fields = parse_front_matter(text)
    if not fields or "status" not in fields:
        decision["reason"] = "no_reliable_status"
        return decision

    decision["mission_id"] = fields.get("mission_id") or None
    decision["status"] = fields["status"]
    status_class = classify_status(fields["status"])
    decision["status_class"] = status_class

    if status_class == "unknown":
        decision["reason"] = "unknown_status"
        return decision
    if status_class == "failed":
        decision["action"] = "keep_failed"
        decision["reason"] = "failed_kept_indefinitely"
        return decision
    if status_class == "other":
        decision["action"] = "keep"
        decision["reason"] = "status_not_done"
        return decision

    # status_class == done
    completed, source = extract_completion_from_text(text)
    if source and source.endswith(":unparseable"):
        decision["completion_source"] = source
        decision["reason"] = "unparseable_completion_date"
        return decision
    if completed is None:
        if modtime is None:
            decision["reason"] = "no_reliable_completion_date"
            return decision
        completed = modtime
        source = "rclone_modtime"
    decision["completed_at"] = completed.astimezone(PARIS).isoformat()
    decision["completion_source"] = source
    age = now - completed
    decision["age_days"] = round(age.total_seconds() / 86400.0, 3)
    if age >= timedelta(days=done_days):
        decision["action"] = "delete"
        decision["reason"] = "done_older_than_%d_days" % done_days
    else:
        decision["action"] = "keep"
        decision["reason"] = "done_too_recent"
    return decision


# ---------------------------------------------------------------------------
# rclone / identifiants
# ---------------------------------------------------------------------------

def require_credentials() -> None:
    user = os.environ.get("SHADOW_WEBDAV_USER") or ""
    password = os.environ.get("SHADOW_WEBDAV_PASS") or ""
    if not user or not password:
        raise ConfigError(
            "identifiants absents (SHADOW_WEBDAV_USER / SHADOW_WEBDAV_PASS)"
        )


def rclone(args: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    """Lance rclone via flock, une commande à la fois, avec pause de 10 s."""
    global _last_rclone_mono
    now = time.monotonic()
    if _last_rclone_mono:
        wait = MIN_RCLONE_GAP - (now - _last_rclone_mono)
        if wait > 0:
            time.sleep(wait)
    DRIVE_LOCK.parent.mkdir(parents=True, exist_ok=True)
    DRIVE_LOCK.touch(exist_ok=True)
    cmd = ["flock", str(DRIVE_LOCK), "rclone", *args, *RCLONE_FLAGS]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=os.environ.copy(),
        )
    finally:
        _last_rclone_mono = time.monotonic()
    return proc


def rclone_checked(args: list[str], timeout: int = 900) -> str:
    proc = rclone(args, timeout=timeout)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        # Ne jamais journaliser d'identifiants : rclone n'en met pas dans argv ici.
        raise RuntimeError(
            "rclone %s a echoue (code %s) : %s"
            % (" ".join(args[:4]), proc.returncode, err[:500])
        )
    return proc.stdout


def parse_rclone_modtime(value: str | None) -> datetime | None:
    if not value:
        return None
    return parse_datetime(value)


# ---------------------------------------------------------------------------
# Journal et résumé
# ---------------------------------------------------------------------------

def log_line(log_path: Path | None, message: str) -> None:
    stamp = datetime.now(PARIS).isoformat(timespec="seconds")
    line = "%s %s" % (stamp, message)
    print(line, file=sys.stderr)
    if log_path is None:
        return
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def new_summary(mode: str, now: datetime, done_days: int) -> dict[str, Any]:
    return {
        "ok": True,
        "mode": mode,
        "run_at": now.isoformat(timespec="seconds"),
        "done_days": done_days,
        "skipped_run": None,
        "lock": None,
        "scanned": 0,
        "deleted": [],
        "would_delete": [],
        "kept_failed": [],
        "kept": [],
        "skipped": [],
        "errors": [],
        "in_progress_seen": [],
    }


def compact(decision: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "file",
        "mission_id",
        "status",
        "reason",
        "completed_at",
        "completion_source",
        "age_days",
    )
    return {k: decision[k] for k in keys if decision.get(k) is not None}


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------

def read_lock_remote() -> tuple[str, dict[str, Any]]:
    proc = rclone(["cat", "%s/.lock" % REMOTE], timeout=120)
    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        # Fichier absent : pas tenu.
        if "not found" in err.lower() or "404" in err:
            return "", {
                "held": False,
                "parseable": True,
                "mission_id": None,
                "missing": True,
                "timestamp": None,
                "timestamp_iso": None,
            }
        raise RuntimeError("lecture de .lock impossible : %s" % err[:500])
    text = proc.stdout
    info = parse_lock_text(text)
    return text, info


def read_lock_local(path: Path) -> tuple[str, dict[str, Any]]:
    if not path.is_file():
        return "", {
            "held": False,
            "parseable": True,
            "mission_id": None,
            "missing": True,
            "timestamp": None,
            "timestamp_iso": None,
        }
    text = path.read_text(encoding="utf-8", errors="replace")
    return text, parse_lock_text(text)


def list_remote() -> list[dict[str, Any]]:
    raw = rclone_checked(["lsjson", REMOTE + "/"], timeout=300)
    entries = json.loads(raw or "[]")
    if not isinstance(entries, list):
        raise RuntimeError("lsjson n'a pas renvoyé une liste")
    return entries


def copy_remote_to_cache(cache_dir: Path) -> None:
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    # Un seul processus rclone, fichiers un par un (--transfers 1).
    rclone_checked(
        ["copy", REMOTE + "/", str(cache_dir)],
        timeout=3600,
    )


def archive_local_copy(archive_dir: Path, name: str, src: Path) -> Path:
    archive_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(PARIS).strftime("%Y%m%dT%H%M%S")
    dest = archive_dir / ("%s__%s" % (name, stamp))
    shutil.copy2(src, dest)
    return dest


def delete_remote_file(name: str) -> None:
    safe = safe_remote_name(name)
    # Chemin exact, un seul fichier. Jamais de joker, jamais .lock.
    rclone_checked(["deletefile", "%s/%s" % (REMOTE, safe)], timeout=180)


def run(args: argparse.Namespace) -> int:
    now = args.now or datetime.now(PARIS)
    mode = "apply" if args.apply else "dry-run"
    base = Path(args.base_dir)
    log_path = Path(args.log) if args.log else (base / "purge.log")
    summary = new_summary(mode, now, args.done_days)
    exit_code = 0

    try:
        if not args.local_dir:
            require_credentials()
    except ConfigError as exc:
        summary["ok"] = False
        summary["errors"].append(str(exc))
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 2

    log_line(log_path, "debut mode=%s done_days=%s local=%s" % (
        mode, args.done_days, bool(args.local_dir)))

    # 1. Verrou missions (lecture seule).
    try:
        if args.local_dir:
            _, lock_info = read_lock_local(Path(args.local_dir) / ".lock")
        else:
            _, lock_info = read_lock_remote()
    except Exception as exc:
        summary["ok"] = False
        summary["skipped_run"] = "lock_unreadable"
        summary["errors"].append("lock_unreadable: %s" % exc)
        log_line(log_path, "ERREUR lecture .lock : %s — run ignore" % exc)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 1

    # Ne pas recopier le contenu brut du verrou (inutile et verbeux).
    summary["lock"] = {
        "held": lock_info.get("held"),
        "parseable": lock_info.get("parseable"),
        "mission_id": lock_info.get("mission_id"),
        "timestamp_iso": lock_info.get("timestamp_iso"),
        "missing": lock_info.get("missing", False),
    }
    log_line(log_path, "lock held=%s mission_id=%s parseable=%s ts=%s" % (
        lock_info.get("held"), lock_info.get("mission_id"),
        lock_info.get("parseable"), lock_info.get("timestamp_iso")))

    if not lock_info.get("parseable"):
        summary["ok"] = False
        summary["skipped_run"] = "lock_unparseable"
        summary["errors"].append("format de .lock non reconnu : run ignore (aucune suppression)")
        log_line(log_path, "ERREUR .lock illisible — run ignore")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 1

    if lock_info.get("held"):
        summary["skipped_run"] = "lock_held"
        log_line(log_path, "verrou tenu par %s — run ignore, aucune suppression" % (
            lock_info.get("mission_id"),))
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    # 2. Liste + lecture des fichiers.
    cache_dir: Path
    entries: list[dict[str, Any]]
    try:
        if args.local_dir:
            local = Path(args.local_dir)
            cache_dir = local
            entries = []
            for path in sorted(local.iterdir()):
                if not path.is_file():
                    continue
                st = path.stat()
                # sidecar optionnel name.modtime pour les tests
                meta = local / (path.name + ".modtime")
                if meta.is_file():
                    mt = parse_datetime(meta.read_text(encoding="utf-8").strip())
                else:
                    mt = datetime.fromtimestamp(st.st_mtime, tz=PARIS)
                entries.append({
                    "Name": path.name,
                    "Size": st.st_size,
                    "IsDir": False,
                    "ModTime": mt.isoformat() if mt else None,
                    "_modtime": mt,
                })
        else:
            entries_raw = list_remote()
            cache_dir = Path(args.cache_dir) if args.cache_dir else (
                base / "work" / now.strftime("scan-%Y%m%dT%H%M%S")
            )
            log_line(log_path, "lsjson : %d entrees, copie vers %s" % (
                len(entries_raw), cache_dir))
            copy_remote_to_cache(cache_dir)
            entries = []
            for item in entries_raw:
                if item.get("IsDir"):
                    continue
                name = item.get("Name") or Path(item.get("Path") or "").name
                if not name:
                    continue
                mt = parse_rclone_modtime(item.get("ModTime"))
                entries.append({
                    "Name": name,
                    "Size": item.get("Size"),
                    "IsDir": False,
                    "ModTime": item.get("ModTime"),
                    "_modtime": mt,
                })
    except Exception as exc:
        summary["ok"] = False
        summary["errors"].append("scan: %s" % exc)
        log_line(log_path, "ERREUR scan : %s" % exc)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 1

    # 3. Décisions.
    decisions: list[dict[str, Any]] = []
    in_progress: list[str] = []
    for item in entries:
        name = item["Name"]
        summary["scanned"] += 1
        src = cache_dir / name
        text = None
        if src.is_file():
            try:
                text = src.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                decision = {
                    "file": name,
                    "action": "skip",
                    "reason": "unreadable",
                    "mission_id": None,
                    "status": None,
                    "status_class": None,
                    "completed_at": None,
                    "completion_source": None,
                    "age_days": None,
                }
                summary["skipped"].append({"file": name, "reason": "unreadable:%s" % exc})
                summary["errors"].append("%s: unreadable: %s" % (name, exc))
                exit_code = 1
                log_line(log_path, "SKIP %s unreadable" % name)
                continue
        else:
            # Listé au lsjson mais absent de la copie locale.
            if name == ".lock":
                decision = decide_for_file(
                    name=name, text="", modtime=item.get("_modtime"),
                    now=now, done_days=args.done_days,
                )
            else:
                decision = decide_for_file(
                    name=name, text=None, modtime=item.get("_modtime"),
                    now=now, done_days=args.done_days,
                )
                summary["errors"].append("%s: absent de la copie locale" % name)
                exit_code = 1
            decisions.append(decision)
            continue

        decision = decide_for_file(
            name=name,
            text=text,
            modtime=item.get("_modtime"),
            now=now,
            done_days=args.done_days,
        )
        decisions.append(decision)
        fields = parse_front_matter(text) if text else {}
        if normalize_status(fields.get("status") or "") in {
            "in_progress", "inprogress", "en_cours", "running",
        }:
            in_progress.append(name)

    summary["in_progress_seen"] = in_progress

    # Si une mission est en cours, on ne supprime rien : le .lock missions
    # a déjà été vu à 'libre' alors qu'une mission était in_progress
    # (1er décembre 2026, FSD-001). Mesure conservatrice, uniquement en --apply.
    apply_blocked = bool(args.apply and in_progress)
    if apply_blocked:
        log_line(
            log_path,
            "mission(s) in_progress detectee(s) alors que .lock est libre "
            "(%s) : aucune suppression" % ", ".join(in_progress),
        )

    archive_dir = Path(args.archive_dir) if args.archive_dir else (base / "archive")

    for decision in decisions:
        name = decision["file"]
        action = decision["action"]
        log_line(
            log_path,
            "DECISION %s action=%s status=%s mid=%s reason=%s completed_at=%s source=%s age=%s"
            % (
                name,
                action,
                decision.get("status"),
                decision.get("mission_id"),
                decision.get("reason"),
                decision.get("completed_at"),
                decision.get("completion_source"),
                decision.get("age_days"),
            ),
        )
        if action == "delete":
            if args.apply and not apply_blocked:
                src = cache_dir / name
                try:
                    if src.is_file():
                        archived = archive_local_copy(archive_dir, name, src)
                        log_line(log_path, "ARCHIVE %s -> %s" % (name, archived))
                    delete_remote_file(name)
                    summary["deleted"].append(compact(decision))
                    log_line(log_path, "DELETED %s" % name)
                except Exception as exc:
                    exit_code = 1
                    summary["ok"] = False
                    summary["errors"].append("%s: delete failed: %s" % (name, exc))
                    log_line(log_path, "ERREUR suppression %s : %s" % (name, exc))
            else:
                if apply_blocked:
                    decision = dict(decision)
                    decision["reason"] = decision["reason"] + "+apply_blocked_in_progress"
                summary["would_delete"].append(compact(decision))
        elif action == "keep_failed":
            summary["kept_failed"].append(compact(decision))
        elif action == "keep":
            summary["kept"].append(compact(decision))
        else:
            summary["skipped"].append({
                "file": name,
                "reason": decision.get("reason"),
                "status": decision.get("status"),
                "mission_id": decision.get("mission_id"),
            })

    if apply_blocked:
        summary["skipped_run"] = "in_progress_present"
        # Ce n'est pas une erreur : simple report, rien n'a été modifié.

    if summary["errors"]:
        summary["ok"] = False
        if exit_code == 0:
            exit_code = 1

    log_line(
        log_path,
        "fin ok=%s scanned=%s deleted=%s would_delete=%s kept_failed=%s kept=%s skipped=%s errors=%s"
        % (
            summary["ok"],
            summary["scanned"],
            len(summary["deleted"]),
            len(summary["would_delete"]),
            len(summary["kept_failed"]),
            len(summary["kept"]),
            len(summary["skipped"]),
            len(summary["errors"]),
        ),
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return exit_code


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Purge des missions Nod done depuis --done-days jours "
        "dans shadow:agent/MISSIONS/."
    )
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="ne supprime rien (defaut)",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="supprime réellement les fichiers eligibles (routine planifiee)",
    )
    ap.add_argument("--done-days", type=int, default=30, metavar="N",
                    help="age minimal en jours depuis la completion (defaut 30)")
    ap.add_argument("--base-dir", default=str(DEFAULT_BASE),
                    help="dossier du script (logs, archive, cache)")
    ap.add_argument("--log", default="",
                    help="fichier journal (defaut : <base-dir>/purge.log)")
    ap.add_argument("--archive-dir", default="",
                    help="copies locales avant suppression (defaut : <base-dir>/archive)")
    ap.add_argument("--cache-dir", default="",
                    help="dossier de travail pour la copie distante")
    ap.add_argument(
        "--local-dir",
        default="",
        help="mode test : lire ce dossier local au lieu du Drive (pas de rclone)",
    )
    ap.add_argument(
        "--now",
        default="",
        help="date ISO figee (tests), ex. 2026-12-31T12:00:00+01:00",
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.done_days < 0:
        print("ERREUR : --done-days doit etre >= 0", file=sys.stderr)
        return 2
    if args.now:
        frozen = parse_datetime(args.now)
        if frozen is None:
            print("ERREUR : --now invalide : %s" % args.now, file=sys.stderr)
            return 2
        args.now = frozen
    else:
        args.now = None
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
