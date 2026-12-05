# protocole/gabarits — modèles de fiches de mission (protocole v2)

Les missions vivantes sont sur Google Drive, `agent/MISSIONS/` (id `${GDRIVE_MISSIONS_FOLDER_ID}`). Référence complète : [`../00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md`](../00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md).

Un retour de mission (résultat, rapport, réponse, changement de statut) ne crée jamais de nouveau fichier dans `agent/MISSIONS/`. L'exécutant clôt la fiche d'origine et envoie le retour sur son canal par défaut (Telegram à Mad pour Butler ; le chat de l'agent pour BB8, Kobe et Friday). Le champ `parent` ne sert qu'à une nouvelle mission de travail distincte qui découle d'une autre.

## Gabarits v2 (à utiliser)
| Fichier | Usage |
|---|---|
| `TEMPLATE_mission_generique_v2.md` | mission, review ou question quelconque |
| `TEMPLATE_review_config_proxy_voicemesh.md` | review de PR, de BB8 à Butler (règle « pas de compteurs dérivés » : écrire « lis tous les commits / l'état actuel de la branche ») |

Le gabarit de « réponse » en fichier (`TEMPLATE_reponse_v2`) a été retiré le 5 décembre 2026 (décision de Mad) et n'est pas repris ici.

## Anciennes fiches v1
Lecture d'un fichier v1 : `author` = `from` ; `mission_id` = `id` ; `created_at` = `timestamp` ; `to` implicite (Butler pour une review ou un travail) ; statut `pending` = `open`, `in_progress` = `in-progress`, `done` = `done`, `failed` = `blocked`. Format v1 complet : [`../archive/SKILL_MISSION_FILE.v1.md`](../archive/SKILL_MISSION_FILE.v1.md).

Ne change jamais le statut d'un fichier v1 resté sur un Drive : l'agent Telegram qui lit encore `SYSTEM_PROMPT_NOD.md` le reprendrait.
