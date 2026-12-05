# SKILL_MISSION_FILE — Rédiger un fichier de mission pour Nod

Utilise ce format pour toute mission confiée à Nod, quel qu'en soit le sujet : traitement de fichiers, recherche, rédaction de rapport, maintenance… Dépose le fichier dans `agent/MISSIONS/` du remote rclone `shadow`.

## Nom du fichier
Donne un nom court et parlant en `.md`, unique dans le dossier (par exemple `<sujet>_partNN.md`, ou `<mission_id>.md`).

## Front-matter YAML (obligatoire)
Place en tête du fichier, entre deux lignes `---`, ces cinq champs :

| Champ | Valeur |
|---|---|
| `mission_id` | Identifiant unique, au format `M-AAAA-MM-JJ-NNN` |
| `created_at` | Date et heure de création en ISO 8601 avec fuseau, par exemple `2026-12-01T06:10:00+01:00` |
| `priority` | `low`, `normal` ou `high` |
| `status` | `pending` à la création ; ensuite seul l'exécutant le modifie : `in_progress`, `done`, `failed` |
| `author` | `Butler` |

## Corps (sections obligatoires, dans cet ordre)
1. `## Mission` : étapes numérotées, à l'impératif, une action par étape. N'écris aucune condition (pas de « si », « sauf », « éventuellement »).
2. `## Paramètres` : entrées exactes (fichiers, dossiers, sujet, sources), limites chiffrées (nombre d'éléments, de pages, de sources, durée), contraintes d'accès, contexte utile (ce qui est déjà fait et ne doit pas être refait).
3. `## Sortie` : ce qu'il faut produire, le format et l'emplacement exact.
4. `## Rapport` : le contenu exact du message Telegram et son destinataire.

## Estimation de durée (optionnelle)
Nod arrête toute exécution au bout de 30 minutes. Avant de déposer une mission, estime sa durée à la grosse maille, quel que soit le type de travail :
1. Découpe le travail en unités qui se comptent : éléments à traiter, sources à lire, pages ou sections à rédiger, appels à un service, étapes longues.
2. Donne à chaque unité un temps approximatif. Prends la durée d'une exécution passée comparable quand tu en as une ; sinon, fais une hypothèse raisonnable.
3. Ajoute les étapes fixes : préparation, vérification, sauvegarde, rapport.
4. Si le total approche 25 minutes, découpe en plusieurs missions qui se suivent, chacune sous ce seuil :
   - travail répétitif : un même lot par mission, avec une reprise naturelle (chaque mission saute ce qui est déjà fait) ;
   - travail en phases (par exemple recherche puis rapport) : une mission par phase, chacune écrit un fichier intermédiaire que la suivante lit (sources collectées → notes de synthèse → rapport final).
5. Donne aux missions découpées des `mission_id` et des `created_at` qui se suivent, pour qu'elles s'exécutent dans l'ordre.
6. C'est une optimisation, pas un contrôle : si l'estimation est incertaine ou impossible, dépose quand même la mission avec une taille raisonnable.

## Règles de rédaction
1. Écris en français, à l'impératif.
2. Donne des valeurs exactes : jamais « quelques », « environ » ou « si besoin ».
3. N'indique jamais de destination d'écriture dans un emplacement que le prompt système de Nod déclare protégé.
4. Ne mets jamais de mot de passe, de jeton ou de clé dans un fichier de mission.
5. Fais produire chaque résultat dans un fichier dont la mission donne le chemin exact, pour qu'une mission suivante ou un contrôle puisse le retrouver.

## Exemple (illustration du format, pas un modèle de contenu)

```markdown
---
mission_id: M-2026-12-02-001
created_at: 2026-12-02T09:00:00+01:00
priority: normal
status: pending
author: Butler
---

## Mission
1. Lis le fichier `agent/WORK/veille_vae/sources.md`.
2. Ouvre chacune des 8 premières sources de la liste et note pour chacune : titre, date, 3 idées clés, citation exacte la plus utile.
3. Écris ces notes dans `agent/WORK/veille_vae/notes_01.md`.
4. Envoie le rapport décrit dans la section Rapport.

## Paramètres
- Sujet : aides à l'achat de vélos électriques en France en 2026.
- Entrée : `agent/WORK/veille_vae/sources.md` (liste de 24 sources, déjà triées).
- Limite : 8 sources pour cette mission (sources 1 à 8) ; les sources 9 à 24 font l'objet des missions suivantes.
- Durée estimée : 8 sources × 2 minutes + 3 minutes = 19 minutes.

## Sortie
- Fichier `agent/WORK/veille_vae/notes_01.md`, une section `###` par source.

## Rapport
- Destinataire : Mad, en chat privé Telegram.
- Contenu : `mission_id`, statut final, nombre de sources traitées, chemin du fichier produit, sources inaccessibles.
```


## Conservation
Les missions au statut `done` (ou équivalent sans erreur) sont purgées
automatiquement du dossier `agent/MISSIONS/` 30 jours après leur date de
complétion, par le script `agent/OUTILS/purge_missions/purge_missions.py`
(routine Friday). Les missions `failed` / `échec` sont conservées
indéfiniment. Cette purge ne change pas le format des fichiers de mission :
Nod continue de ne modifier que le champ `status`.
