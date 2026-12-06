# Copies Drive à remplacer par un renvoi

À faire **seulement après le merge par Mad** des PR concernées. Chaque copie
est remplacée par un court fichier qui pointe vers le fichier du dépôt sur
`main`. Les ids Drive réels restent dans la configuration locale.

Modèle de renvoi :

```markdown
# <nom du fichier> — déplacé

Ce document vit désormais dans le dépôt comlink (source de vérité) :
<lien vers le fichier sur main>

Ne modifie pas cette copie : propose un changement par pull request.
```

## Google Drive

| Fichier | Dossier | Cible dans le dépôt |
|---|---|---|
| `00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md` | `agent/MISSIONS/` | `protocole/00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md` |

## Shadow Drive (`agent/OUTILS/`)

| Fichier | Cible dans le dépôt | Remarque |
|---|---|---|
| `purge_missions/README.md` | `outils/missions-purge/README.md` | |
| `purge_missions/SKILL_MISSION_FILE.md` | `protocole/SKILL_MISSION_FILE.md` | la copie Shadow est la v1 |
| `purge_missions/SYSTEM_PROMPT_NOD.md` | `agents/nod/SYSTEM_PROMPT_NOD.md` | à confirmer : Nod lit-il son prompt depuis cette copie ? |
| `purge_missions/purge_missions.py` | `outils/missions-purge/purge_missions.py` | script : à remplacer seulement si aucun agent ne l'exécute depuis le Shadow |
| `purge_missions/tests/test_purge_missions.py` | `outils/missions-purge/tests/test_purge_missions.py` | idem |
| `verrou_base/skill.md` | `outils/photos/skill.md` | |
| `verrou_base/db_lock.py` | `outils/photos/db_lock.py` | script : idem |
| `verrou_base/backup_to_drive.py` | `outils/photos/backup_to_drive.py` | script : idem |

Le Shadow Drive ne s'écrit qu'avec les règles habituelles (une requête à la
fois, flock, jamais dans `Photos/Index/` ni `Photos/RECHERCHE - *`).
`Photos/Index/` contient aussi des copies (`skill.md`, `photos_index.py`) :
elles ne sont **pas** remplacées, zone interdite.
