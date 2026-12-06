# SKILL_MISSION_FILE — Lire et rédiger un fichier de mission (protocole v2)

Utilise ce format pour toute mission, review ou question échangée entre les agents (Butler, BB8, Friday, Kobe) et Mad : traitement de fichiers, recherche, rédaction de rapport, maintenance, review de pull request… Les fichiers vivent dans `agent/MISSIONS/` (Google Drive, id `${GDRIVE_MISSIONS_FOLDER_ID}`).

Document de référence complet (champs, exemples, anciennes missions, pièges) : `00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md`, dans `agent/MISSIONS/` et dans `${BOX_MISSIONS_DIR}/`. Lis-le d'abord. Ancienne version de ce skill : `SKILL_MISSION_FILE.v1.md`.

## Règle d'or : `from` et `to` donnent le sens
1. `from` = auteur du fichier ; `to` = seul exécutant. Noms valides, casse exacte : `BB8`, `Butler`, `Friday`, `Kobe`, `Mad`.
2. Tu ne prends en charge que les fichiers dont `to` vaut `Butler`. Ignore tous les autres, même au statut `open`.
3. Seul `to` modifie le `status`. Tu ne modifies jamais le `status` d'un fichier que tu as écrit pour un autre agent.
4. Un fichier = un destinataire. Pour deux destinataires, écris deux fichiers.

## Quel format écrire
Toute mission nouvelle est en v2, quel que soit le destinataire (`Butler`, `BB8`, `Friday`, `Kobe`, `Mad`).

## Front-matter v2 (obligatoire)
Place en tête du fichier, entre deux lignes `---` :

| Champ | Valeur |
|---|---|
| `protocol` | `2` |
| `id` | `M-AAAA-MM-JJ-NNN`, `NNN` = prochain numéro libre du jour, tous expéditeurs confondus (liste `agent/MISSIONS/` avant de créer ; si un doublon apparaît après création, le fichier le plus récent se recrée sous le numéro suivant) |
| `from` | ton nom : `Butler` |
| `to` | le destinataire |
| `timestamp` | création en ISO 8601 avec décalage, par exemple `2026-12-04T16:50:00+01:00` |
| `type` | `mission` (travail à faire), `review` (examen et verdict) ou `question` (information ou décision demandée) |
| `status` | `open` à la création. Ensuite seul `to` le change : `in-progress`, `blocked`, `done` |
| `priority` | `low`, `normal` ou `high` (inchangé depuis v1 ; ordre de traitement `high`, `normal`, `low`) |
| `model` | obligatoire sur chaque fiche émise, quel que soit le destinataire : `light` (tâche de fond : indexation, scan, rapport) ou `strong` (mission lourde : review de code, développement). Pour `Butler`, champ critique : il détermine l'allocation d'instance. Pour `BB8` et `Kobe`, champ informatif. Côté receveur, champ absent ou valeur inconnue : traiter comme `light` |
| `subject` | titre court, entre guillemets doubles |
| `tags` | liste YAML, par exemple `[voicemesh, review]` ; `[]` si aucune |
| `reference` | pointeur générique : URL, sujet, ticket, dépôt… ; liste YAML si plusieurs ; `""` si rien |
| `parent` | facultatif : `id` d'une mission de travail distincte dont celle-ci découle. Ne sert jamais à un retour, un rapport, une réponse ou un changement de statut |
| `due` | facultatif : échéance `AAAA-MM-JJ` |

Champs facultatifs absents : ne les écris pas. N'écris jamais `pending` dans un fichier v2.

## Corps (le `body`)
- `mission` et `review` : sections obligatoires, dans cet ordre : `## Mission` (étapes numérotées, impératif, une action par étape, aucune condition : pas de « si », « sauf », « éventuellement »), `## Paramètres` (entrées exactes, limites chiffrées, accès, contexte déjà fait), `## Sortie` (ce qu'il faut produire, format, emplacement exact), `## Rapport` (contenu exact du message à envoyer sur le canal par défaut de l'exécutant, seulement s'il y a un résultat utile : sections 11 et 12 du document de référence).
- `question` : `## Question`, `## Contexte`, `## Réponse attendue` (la réponse part sur le canal par défaut de l'exécutant, pas dans un nouveau fichier).
- Pour une review de PR : écris dans `## Consignes générales` de ne jamais figer de compteurs dérivés (commits, lignes, fichiers) et écris « lis tous les commits » ou « l'état actuel de la branche ».

## Nom de fichier
`<id>_<slug>.md`, slug court en minuscules sans accents, unique dans le dossier (exemple : `M-2026-12-04-002_review_pr5_voicemesh.md`).

## Lire et traiter une mission qui t'est adressée (`to: Butler`)
1. Liste `agent/MISSIONS/` et retiens les fichiers `.md` v2 (`protocol: 2`) avec `to: Butler` et `status: open`.
2. Traite-les par `priority` (`high`, puis `normal`, puis `low`), puis par `timestamp` croissant. Une mission avec `due` proche passe devant à priorité égale.
3. Prends la réclamation (mécanisme existant dans `agent/LOCKS/missions/`, fichier `<id>.claim`), puis passe `status` à `in-progress` dans le fichier.
4. Exécute les étapes de `## Mission` à la lettre, produis `## Sortie`, envoie `## Rapport` par message Telegram à Mad, seulement s'il y a un résultat utile (sections 11 et 12 du document de référence).
5. Termine par `status: done`. Si tu ne peux pas continuer, passe à `blocked`, écris la cause dans une section `## Blocage` du même fichier, et préviens Mad par Telegram s'il y a une information utile. Libère la réclamation.
6. Modifie uniquement le champ `status` du fichier reçu (et une section `## Blocage` si besoin). Ne le renomme, ne le déplace et ne le supprime jamais.
7. Si tu ne peux pas modifier le fichier (il n'a pas été créé par toi et ton accès est en lecture), annonce le statut voulu à Mad par Telegram. Ne crée pas de fichier de réponse.

## Retour d'une mission
Un retour (résultat, rapport, réponse à une question, changement de statut) ne crée jamais de nouveau fichier dans `agent/MISSIONS/`. Tu clôs la fiche d'origine et tu envoies le retour par message Telegram à Mad, seulement s'il a un sens et une vraie valeur. Le champ `parent` ne sert que pour une nouvelle mission de travail distincte qui découle d'une autre, jamais pour un compte rendu.

## Lire les missions v1 (anciennes)
Un fichier sans `protocol` (ou avec `protocol: 1`) est une mission v1. Ne le réécris pas et ne change pas son `status` : l'agent Telegram qui lit encore `SYSTEM_PROMPT_NOD.md` le reprendrait. Lis-le avec cette table :

| v1 | v2 |
|---|---|
| `mission_id` | `id` |
| `created_at` | `timestamp` |
| `author` | `from` |
| (absent) | `to` : Butler pour un travail de fichiers, de photos ou de recherche, ou pour une review ; sinon lis `## Rapport` |
| `status` `pending`, `in_progress`, `done`, `failed` | `open`, `in-progress`, `done`, `blocked` |
| `priority` | `priority`, identique |

Les fichiers `*_review.md` et `*_verdict.md` déjà présents sont d'anciens rapports sans front-matter : lis-les comme le compte rendu d'une review de la mission du même identifiant. N'en crée plus.

## Règles de rédaction
1. Écris en français, à l'impératif.
2. Donne des valeurs exactes : jamais « quelques », « environ » ou « si besoin ».
3. N'indique jamais de destination d'écriture dans `Photos/Index/` ni dans `Photos/RECHERCHE - *` (emplacements protégés).
4. Ne mets jamais de mot de passe, de jeton ou de clé dans un fichier de mission.
5. Fais produire chaque résultat dans un fichier dont la mission donne le chemin exact, pour qu'une mission suivante ou un contrôle puisse le retrouver.

## Exemple v2 (illustration du format, pas un modèle de contenu)

```markdown
---
protocol: 2
id: M-2099-01-01-001
from: Butler
to: BB8
timestamp: 2099-01-01T09:00:00+01:00
type: mission
status: open
priority: normal
model: light
subject: "Préparer le résumé hebdomadaire du projet exemple"
tags: [exemple, résumé]
reference: "projet exemple"
due: 2099-01-03
---

## Mission
1. Lis le fichier `docs/STATUT.md` du dépôt exemple.
2. Écris un résumé de 10 lignes maximum dans `docs/RESUME.md`.
3. Passe le champ `status` de ce fichier à `done`.
4. Envoie le rapport décrit dans la section Rapport.

## Paramètres
- Entrée : `docs/STATUT.md`.
- Limite : 10 lignes.

## Sortie
- Fichier `docs/RESUME.md`.

## Rapport
- Canal : le chat de BB8 (canal par défaut de l'exécutant).
- Destinataire : Mad.
- Contenu : `id`, statut final, chemin du fichier produit.
- Seulement s'il y a un résultat utile (sections 11 et 12 du document de référence). Ne dépose pas de fichier de réponse dans `agent/MISSIONS/`.
```

## Conservation
Les missions au statut `done` (ou `done` v2) sont purgées automatiquement du dossier `agent/MISSIONS/` 30 jours après leur date de complétion, par le script `agent/OUTILS/purge_missions/purge_missions.py` (routine Friday). Les missions `failed` (v1) et `blocked` (v2) sont conservées indéfiniment. La purge ne change pas le format des fichiers de mission : l'exécutant ne modifie que le champ `status`.
