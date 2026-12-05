# outils/photos — index de la photothèque du Shadow Drive

Outils qui indexent la photothèque personnelle stockée sur le Shadow Drive
(Nextcloud, WebDAV). **Le code est ici ; les données restent sur le Shadow
Drive et sur la machine** (base, miniatures, descriptions : jamais dans ce
dépôt).

| Fichier | Rôle |
|---|---|
| [`photos_index.py`](photos_index.py) | CLI : `init`, `list`, `fetch`, `exif`, `pending`, `label`, `search`, `status`, `sync`, `sortplan`, `applymoves`, `backup` |
| [`db_lock.py`](db_lock.py) | verrou partagé de la base (`agent/LOCKS/photos_db.lock`) : `acquire`, `pull`, `renew`, `release`, `status` |
| [`backup_to_drive.py`](backup_to_drive.py) | sauvegarde vers `Photos/Index/` (base envoyée seulement avec le verrou) |
| [`skill.md`](skill.md) | mode d'emploi pour un agent, dont la procédure du verrou |
| [`PROMPT_NIGHT.md`](PROMPT_NIGHT.md) | consigne de description des miniatures (passe vision) |

## Configuration

Variables lues dans l'environnement (voir [`../../config.example.env`](../../config.example.env)) :
`SHADOW_BASE_URL` (ou directement `SHADOW_WEBDAV_URL`), `PHOTOS_BASE_DIR`
(défaut `~/photo-indexing`), `PHOTOS_INDEX_DIR`, `NOD_PHOTOS_DIR`.
Identifiants : `SHADOW_WEBDAV_USER` / `SHADOW_WEBDAV_PASS`, ou le fichier
`PHOTOS_SECRETS` (chmod 600, hors dépôt). Ils ne sont jamais affichés.

## Règles

- Une requête WebDAV à la fois, jamais en parallèle (`flock` sur `DRIVE_LOCK_FILE`).
- Rien n'est jamais écrit dans `Photos/RECHERCHE - *` ; seul `backup_to_drive.py`
  écrit dans `Photos/Index/`, et seulement sur mission explicite.
- Aucune suppression automatique.

Différence avec les copies en service : seules les valeurs par défaut ont
changé (hôte → `SHADOW_BASE_URL`, chemins → variables) ; la logique est
identique.
