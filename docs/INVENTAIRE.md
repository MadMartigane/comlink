# Inventaire de la migration vers comlink

Inventaire dressé par BB8 le 6 décembre 2026 (mission `M-2026-12-05-025`).
Chaque élément trouvé est soit **migré** (chemin cible dans ce dépôt, PR du
domaine), soit **exclu** avec sa raison. Les emplacements utilisent les
variables de [`config.example.env`](../config.example.env) : aucune valeur
réelle (id Drive, hôte, chemin de machine) n'apparaît ici.

Les fichiers migrés sont des **copies assainies** : ids Drive, hôtes,
e-mails et chemins de machine remplacés par `${VARIABLE}` ; aucune autre
modification de fond. Les originaux n'ont pas été touchés.

Domaines (une PR chacun) : `socle`, `protocole-missions`, `agents`,
`outils-photos`, `outils-missions-purge`, `rag-u13`.

## 1. Machine des agents (box)

### `${BOX_MISSIONS_DIR}` — protocole de missions

| Élément | Décision | Cible / raison |
|---|---|---|
| `00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md` | migré | `protocole/00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md` |
| `SKILL_MISSION_FILE.md` (v2) | migré | `protocole/SKILL_MISSION_FILE.md` |
| `SKILL_MISSION_FILE.v1.md` | migré | `protocole/archive/SKILL_MISSION_FILE.v1.md` (lecture des anciennes fiches) |
| `PASSAGE_PROTOCOLE_V2_BUTLER.md` | migré | `protocole/PASSAGE_PROTOCOLE_V2_BUTLER.md` |
| `SYSTEM_PROMPT_NOD.md` | migré | `agents/nod/SYSTEM_PROMPT_NOD.md` |
| `*.bak-*` (sauvegardes du protocole, du skill et du prompt de Nod) | exclu | sauvegardes manuelles ; l'historique git les remplace |
| `_remote_listing.txt`, `_upload_log.txt` | exclu | journaux d'opérations ponctuelles, avec listings réels du Drive |
| `nod-scan-outils/` | exclu | instantané d'un scan du Shadow Drive (listings, copies) ; les contenus utiles sont migrés depuis leur source |
| `out/` | exclu | copies et brouillons de fiches de mission : ce sont des échanges, ils restent sur Google Drive |

### `${BB8_WORKDIR}` — BB8

| Élément | Décision | Cible / raison |
|---|---|---|
| `WORKFLOW_BB8.md` | migré | `agents/bb8/WORKFLOW_BB8.md` |
| `LECONS_BB8.md` | migré | `agents/bb8/LECONS_BB8.md` |
| `missions/TEMPLATE_mission_generique_v2.md` | migré | `protocole/gabarits/TEMPLATE_mission_generique_v2.md` |
| `missions/TEMPLATE_review_config_proxy_voicemesh.md` | migré | `protocole/gabarits/TEMPLATE_review_config_proxy_voicemesh.md` |
| `missions/README.md` | migré | `protocole/gabarits/README.md` (chemins adaptés au dépôt) |
| `missions/TEMPLATE_reponse_v2.md.obsolete` | exclu | gabarit retiré le 5 décembre 2026 (décision de Mad) |
| `missions/*.bak-*`, `missions/TEMPLATE_review_config_proxy_voicemesh.v1.md` | exclu | sauvegardes ; l'historique git les remplace |
| `missions/M-2026-12-03-002_*.md`, `missions/M-2026-12-04-001_*.md`, `missions/new.md`, `old.md`, `prev.md` | exclu | fiches de mission et brouillons : échanges, pas des process |
| `missions-inbox/`, `missions-out/` | exclu | état de la routine de veille et fiches de réponse (échanges) |
| `missions-plan/` | exclu | plan de migration Shadow → Google Drive du 2 décembre, remplacé par le protocole v2 ; contient des listings et ids réels |
| `.gitconfig-bb8` | exclu | configuration de machine ; l'identité git est documentée dans `agents/bb8/LECONS_BB8.md` |
| `gh_login.log` | exclu | journal d'authentification |
| `voicemesh/` (`BRIEF.md`, `JALON_1.md`) | exclu | documentation du projet VoiceMesh, qui vit dans son propre dépôt |
| `VoiceMesh*/`, `VoiceMesh.bundle` | exclu | clones et bundle du dépôt VoiceMesh (hors périmètre) |
| `coach-tools-spec/` | exclu | artefacts de build, captures et patchs de coach-tools (son propre dépôt) |
| `j2-research/`, `photos-fix*/`, `rag-u13-md/`, `rag-u13-staging/` | exclu | travaux ponctuels, données et zone de transit |
| `tools/` (binaire gitleaks) | exclu | outil tiers téléchargé |
| `comlink-work/` | exclu | table d'assainissement et liste locale de termes interdits (valeurs réelles) |

### `${PHOTOS_BASE_DIR}` — outils photos et purge des missions

| Élément | Décision | Cible / raison |
|---|---|---|
| `Index/photos_index.py` | migré | `outils/photos/photos_index.py` (hôte par défaut → `SHADOW_BASE_URL`) |
| `Index/db_lock.py` | migré | `outils/photos/db_lock.py` |
| `Index/backup_to_drive.py` | migré | `outils/photos/backup_to_drive.py` (copie du code ; ne se lance que sur mission explicite) |
| `Index/skill.md` | migré | `outils/photos/skill.md` |
| `Index/PROMPT_NIGHT.md` | migré | `outils/photos/PROMPT_NIGHT.md` |
| `Index/INDEX.md` | exclu | état et statistiques de la photothèque personnelle, noms de dossiers privés ; la structure utile est dans `skill.md` et `outils/photos/README.md` |
| `Index/HANDOFF_PHOTOS_AGENT.md` | exclu | domaine personnel, services privés, dossiers personnels, historique ; les procédures sont reprises par `skill.md` |
| `Index/*.bak*`, `Index/*.orig`, `Index/__pycache__/` | exclu | sauvegardes et cache |
| `Index/photos.db*`, `Index/.photos_db.lock.state` | exclu | données personnelles et état de verrou |
| `thumbs/`, `labels/`, `revue/`, `work/`, `logs/`, `vision-test/` | exclu | données personnelles (miniatures, descriptions, plans de rangement) |
| `missions_purge/purge_missions.py` | migré | `outils/missions-purge/purge_missions.py` (chemins et remote → variables) |
| `missions_purge/tests/test_purge_missions.py` | migré | `outils/missions-purge/tests/test_purge_missions.py` |
| `missions_purge/README.md` | migré | `outils/missions-purge/README.md` (version Shadow du 5 décembre, plus récente) |
| `missions_purge/SKILL_MISSION_FILE.md`, `missions_purge/SYSTEM_PROMPT_NOD.md` | exclu | doublons (v1 du skill et prompt de Nod, migrés depuis leur source) |
| `missions_purge/SHA256SUMS` | exclu | empreintes de déploiement ; git les remplace |
| `missions_purge/purge.log`, `missions_purge/work/` | exclu | journaux et listings réels |

### Autres dossiers de la box

| Élément | Décision | Cible / raison |
|---|---|---|
| `${RAG_U13_DIR}/docs/import-rag-routine.md` | migré | `rag-u13/docs/import-rag-routine.md` |
| `${RAG_U13_DIR}/docs/specs/2026-12-01-rag-u13-finalisation-brief.md` | migré | `rag-u13/docs/specs/2026-12-01-rag-u13-finalisation-brief.md` |
| `${RAG_U13_DIR}/skill/SKILL.md` | migré | `rag-u13/skill/SKILL.md` |
| `${RAG_U13_DIR}` : code (`*.py`, `reindex.sh`, `sync_drive.sh`, `tests/`), `README.md`, `MODE_EMPLOI.md`, `DECISIONS.md`, `CALIBRATION.md`, `JSON_SCHEMA.md`, `requirements*.txt` | exclu (pour l'instant) | projet autonome avec son propre dépôt git local ; sa migration (sous-dossier ou dépôt dédié) est une décision à prendre par Mad |
| `${RAG_U13_DIR}` : `pdfs/`, `text/`, `chunks.jsonl`, `index/`, `models/`, `bundle/`, `import/`, `state/`, `logs/`, `tests/calibration_*.json`, `*.bak*` | exclu | données du corpus (responsabilité de Kobe), artefacts et sauvegardes |
| Kobe : `signes.py` | migré | `agents/kobe/outils/signes.py` |
| Kobe : `signes.png` | exclu | image générée (aucune image dans le dépôt) |
| Kobe : `types-licences-FFBB.md`, `regles-temps-morts-FFBB.{md,html,pdf}` | exclu | contenu documentaire du corpus RAG (données de Kobe), pas un process |
| Kobe : `venv/` | exclu | environnement Python |
| Bac à sable du verrou de base : `kit/` | exclu | doublons de `Index/` (mêmes SHA-256) |
| Bac à sable du verrou de base : `race_test.py`, `T.sh`, journaux, `state_*.json`, copies de base | exclu | banc d'essai ponctuel du 1er décembre, dépend d'une copie de la base photos |
| `references/handoff-photos-shadow-drive.md` | exclu | version antérieure de `HANDOFF_PHOTOS_AGENT.md` (mêmes raisons) |
| Dossiers de recherche ponctuelle (CORS, factures, essais divers), PDF d'import RAG, journaux de purge à blanc avec échantillons de missions | exclu | travaux ponctuels, données personnelles ou contenus de missions |
| Données des agents (profils, bases de conversation, pièces jointes, appels vocaux) | exclu | données privées des agents |
| Dossier des workflows de la plateforme | exclu | vide |
| Skills de la plateforme (gérés, plugins) | exclu | fournis par la plateforme, pas propres aux agents de Mad |

## 2. Google Drive — dossier `agent/`

| Élément | Décision | Cible / raison |
|---|---|---|
| `agent/MISSIONS/00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md` | migré | `protocole/00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md` (contenu identique à la copie box, vérifié) ; renvoi à poser, voir `RENVOIS_DRIVE.md` |
| `agent/MISSIONS/M-*.md` | exclu | échanges de missions : restent sur Google Drive (règle de stockage) |
| `agent/LOCKS/`, `agent/LOCKS/missions/` | exclu | verrous (état vivant), pas des process |

Aucun autre dossier ne se trouve sous `agent/`.

## 3. Shadow Drive — `agent/OUTILS/`

Lu depuis l'instantané du scan du 5 décembre 2026 (aucun accès direct au
Shadow Drive pendant cette migration).

| Élément | Décision | Cible / raison |
|---|---|---|
| `purge_missions/purge_missions.py`, `purge_missions/tests/test_purge_missions.py` | migré | `outils/missions-purge/` (SHA-256 identiques à la box) |
| `purge_missions/README.md` | migré | `outils/missions-purge/README.md` |
| `purge_missions/SKILL_MISSION_FILE.md` (v1) | migré | `protocole/archive/SKILL_MISSION_FILE.v1.md` (même contenu, mise en forme différente) |
| `purge_missions/SYSTEM_PROMPT_NOD.md` | migré | `agents/nod/SYSTEM_PROMPT_NOD.md` (identique à la box) |
| `verrou_base/db_lock.py`, `verrou_base/backup_to_drive.py` | migré | `outils/photos/` (SHA-256 identiques à la box) |
| `verrou_base/skill.md` | migré | `outils/photos/skill.md`, depuis la copie box : la copie Shadow (taille différente) n'a pas pu être lue lors du scan ; écart à vérifier |
| `*/SHA256SUMS` | exclu | empreintes de déploiement |

`Photos/Index/` (sauvegarde de l'index photos) et `Photos/RECHERCHE - *` :
exclus et **jamais modifiés** (zones interdites en écriture).

## 4. Non trouvés

- Prompt système et skills de **Butler**, de **Friday** et de **Kobe** : aucun
  fichier sur la box ni sur Google Drive. Ils vivent dans la configuration de
  chaque agent ; `agents/<agent>/README.md` les attend.
- Les routines (veille des missions de BB8, import RAG de Kobe…) sont des
  réglages de la plateforme, pas des fichiers ; leurs règles sont documentées
  dans les process migrés.
