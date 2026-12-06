# Purge des missions Nod — Shadow Drive

Script : `purge_missions.py`

Supprime automatiquement, dans `shadow:agent/MISSIONS/`, les fichiers de
mission dont le statut est `done` / `accompli` / `terminé` (ou équivalent
sans erreur), **30 jours ou plus** après leur date de complétion.

Règle demandée par Mad le 1er décembre 2026. Elle lève l'interdiction des
suppressions automatiques **uniquement** pour ce périmètre.

## Ce qui n'est jamais supprimé

- Missions `failed` / `échec` : conservées indéfiniment (relecture).
- Tout autre statut (`pending`, `in_progress`, etc.).
- Fichier dont le statut ou la date de complétion ne peut pas être lu de façon fiable (journalisé en `skipped`).
- `agent/MISSIONS/.lock` : lecture seule, jamais écrit ni supprimé.
- Fichiers qui ne sont pas des missions (ex. `TEST-….out`).
- Tout autre dossier du Drive : `Photos/Index/`, `Photos/RECHERCHE - *`, `agent/LOCKS/`, etc.

## Statut et date de complétion

Constat sur les missions réelles (1er décembre 2026) : Nod ne modifie que
le champ `status` du front-matter YAML (`pending` → `in_progress` → `done`
ou `failed`). Il n'ajoute ni `completed_at`, ni section de rapport, ni
historique.

Le script détermine donc :

1. **Statut** : champ `status` du front-matter. Équivalents reconnus sans erreur : `done`, `accompli`, `accomplished`, `completed`, `terminé`. Échecs : `failed`, `échec`, `error`. Tout autre mot inconnu → fichier ignoré.
2. **Date de complétion**, dans cet ordre :
   1. un champ explicite du front-matter (`completed_at`, `finished_at`, `done_at`, `ended_at`, …) s'il est présent et lisible ;
   2. sinon la même clé trouvée dans le corps du fichier ;
   3. sinon la date de modification distante (`ModTime` de `rclone lsjson`), qui correspond en pratique au moment où Nod a passé le statut à `done` ou `failed`.

Si aucune de ces dates n'est fiable, le fichier est ignoré.

## Verrou `agent/MISSIONS/.lock`

Format constaté (43 octets) :

```
lock
mission_id=libre
timestamp=1796152483
```

- `mission_id=libre` : personne ne travaille sur une mission (verrou libre).
- `mission_id=<identifiant>` : Nod (ou un autre agent) tient le verrou ; le script **interrompt le run** sans rien supprimer.

Le script ne lit ce fichier que pour décider s'il doit s'arrêter. Il ne
le crée, ne le modifie et ne le supprime jamais.

Filet supplémentaire : si le verrou est libre mais qu'une mission est
quand même `in_progress` (cas observé le 1er décembre 2026 avec FSD-001),
`--apply` ne supprime rien.

## Usage

Défaut = simulation (`--dry-run`). La routine planifiée doit passer `--apply`.

```bash
# Les identifiants SHADOW_WEBDAV_USER et SHADOW_WEBDAV_PASS doivent être
# définis dans l'environnement (jamais affichés). Le remote rclone
# `shadow` doit être configuré.

# Simulation (aucune suppression)
python3 ${PURGE_MISSIONS_BASE}/purge_missions.py --dry-run

# Exécution réelle, pour la routine
python3 ${PURGE_MISSIONS_BASE}/purge_missions.py --apply --done-days 30
```

Chaque commande rclone passe par
`flock ${DRIVE_LOCK_FILE}`, une à la fois, avec
`--transfers 1 --checkers 1 --tpslimit 0.1`, et une pause d'environ
10 secondes entre deux processus rclone.

Avant chaque suppression réelle, une copie locale est rangée dans
`${PURGE_MISSIONS_BASE}/archive/`.
Le journal détaillé est append dans
`${PURGE_MISSIONS_BASE}/purge.log`.
Un résumé JSON est écrit sur stdout (compteurs `scanned`, `deleted`,
`would_delete`, `kept_failed`, `kept`, `skipped` avec motifs, `errors`).
Code de sortie : 0 si tout va bien (y compris un run ignoré parce que le
verrou est tenu) ; 1 en cas d'erreur pendant le traitement ; 2 si la
configuration manque.

## Commande recommandée pour la routine planifiée

```bash
python3 ${PURGE_MISSIONS_BASE}/purge_missions.py --apply --done-days 30
```

Ne pas créer de cron sur cette machine : la routine est déposée côté Friday.

Ce script n'est pas exécuté par Nod. Nod continue de ne jamais supprimer
un fichier de mission.
## Configuration (comlink)

Variables lues dans l'environnement (voir `config.example.env` à la racine) :
`PURGE_MISSIONS_REMOTE` (défaut `shadow:agent/MISSIONS`), `DRIVE_LOCK_FILE`
(défaut `~/photo-indexing/.drive.lock`), `PURGE_MISSIONS_BASE` (défaut
`~/photo-indexing/missions_purge`). Tests hors ligne :
`python3 -m unittest discover -s tests`.
