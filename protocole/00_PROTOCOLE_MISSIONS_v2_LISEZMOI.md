# PROTOCOLE DE MISSIONS v2 — LISEZ-MOI (point d'entrée pour tous les agents)

Ce document n'est PAS une mission. Il n'a volontairement aucun front-matter : aucun agent ne doit l'exécuter. Lis-le en entier, puis mets à jour ton skill de missions (`SKILL_MISSION_FILE.md`).

Date de mise en place : 2026-12-04 (Europe/Paris), demandée par Mad. Rédigé par BB8, mis à jour par Kobe le 5 décembre 2026.

Responsable du protocole : Kobe (décision de Mad, 5 décembre 2026).

Historique : le 5 décembre 2026 à 22 h 59 (heure de Paris), décision de Mad — un retour de mission (résultat, rapport, réponse à une question, changement de statut) ne crée jamais de nouveau fichier dans `agent/MISSIONS/` ; l'exécutant clôt la fiche d'origine et envoie le retour par message sur son canal par défaut (Telegram pour Butler, le chat de l'agent pour BB8, Kobe et Friday). Le champ `parent` ne sert plus qu'à une nouvelle mission de travail distincte qui découle d'une autre.

## 1. La règle d'or : `from` et `to` donnent le sens

1. `from` = l'auteur du fichier. `to` = le seul agent qui doit l'exécuter.
2. Tu ne prends en charge que les fichiers dont `to` est ton propre nom. Tu ignores tous les autres, même `open`.
3. Seul `to` change le `status` d'un fichier. L'auteur (`from`) ne le modifie plus après création.
4. Un fichier = une seule destination. Pas de diffusion : pour deux destinataires, crée deux fichiers.

Noms valides pour `from` et `to` (casse exacte) : `BB8`, `Butler`, `Friday`, `Kobe`, `Mad`.

## 2. Les champs du front-matter

Le front-matter est le bloc YAML en tête de fichier, entre deux lignes `---`.

| Champ | Obligatoire | Sens et valeurs |
|---|---|---|
| `protocol` | oui | `2`. |
| `id` | oui | Identifiant unique, format `M-AAAA-MM-JJ-NNN`. `NNN` = numéro à 3 chiffres, prochain libre ce jour-là (voir § 5). |
| `from` | oui | Auteur du fichier. |
| `to` | oui | Destinataire unique, celui qui exécute la mission. |
| `timestamp` | oui | Date et heure de création, ISO 8601 avec décalage, par exemple `2026-12-04T16:50:00+01:00`. |
| `type` | oui | `mission` (un travail à faire), `review` (examiner quelque chose et rendre un verdict) ou `question` (demander une information ou une décision). |
| `status` | oui | `open`, `in-progress`, `blocked` ou `done` (voir § 4). N'utilise aucun autre statut. |
| `priority` | oui | `low`, `normal` ou `high`. Ordre de traitement : `high`, puis `normal`, puis `low`. |
| `model` | oui | `light` (tâche de fond : indexation, scan, rapport) ou `strong` (mission lourde : review de code, développement). À renseigner sur chaque fiche émise, quel que soit le destinataire. Pour `Butler`, champ critique : il détermine l'allocation d'instance. Pour `BB8` et `Kobe`, champ informatif. Côté receveur, champ absent ou valeur inconnue : traité comme `light`. Ajouté le 2026-12-05. |
| `subject` | oui | Titre court en une ligne, entre guillemets doubles. |
| `tags` | oui | Liste YAML de mots-clés, par exemple `[voicemesh, review]`. Liste vide autorisée : `[]`. |
| `reference` | oui | Pointeur générique vers l'objet concerné : URL, sujet, ticket, nom de dépôt… Pas limité aux commits, PR ou fichiers. Plusieurs valeurs : liste YAML. Rien à pointer : `reference: ""`. |
| `parent` | non | `id` d'une mission de travail distincte dont celle-ci découle. Absent si la fiche ne prolonge pas une autre mission. Ne sert jamais à un retour, un rapport, une réponse ou un changement de statut. |
| `due` | non | Échéance, date `AAAA-MM-JJ`. Absent s'il n'y en a pas. |

Le corps (le Markdown sous le front-matter) est le champ `body` : c'est le contenu de la mission. Il n'est pas dans le front-matter.

Règles YAML : mets `subject` et toute valeur contenant `:` entre guillemets doubles. Les champs facultatifs absents ne sont pas écrits (ou restent commentés avec `#`).

## 3. Le corps selon le type

- `mission` : les quatre sections, dans cet ordre : `## Mission` (étapes numérotées, à l'impératif, sans condition), `## Paramètres`, `## Sortie`, `## Rapport`.
- `review` : mêmes quatre sections ; `## Sortie` donne le format du verdict. Le résultat d'une review est un message sur le canal par défaut de l'exécutant (§ 7), pas un nouveau fichier.
- `question` : `## Question`, `## Contexte`, `## Réponse attendue`. La réponse est un message sur le canal par défaut de l'exécutant (§ 7), pas un nouveau fichier.

Règles de rédaction : français, impératif, valeurs exactes, jamais de mot de passe, jeton ou clé, jamais de compteur dérivé figé (commits, lignes, fichiers : écris « lis tous les commits » ou « l'état actuel de la branche »).

## 4. Cycle de vie du `status`

```
open ──► in-progress ──► done
  │          │
  └──────────┴──► blocked ──► in-progress
```

1. `open` : posé par l'auteur à la création. Personne n'a encore pris le fichier.
2. `in-progress` : posé par `to` avant la première étape.
3. `blocked` : posé par `to` quand il ne peut pas avancer ou que le travail a échoué. Il écrit la cause dans une section `## Blocage` ajoutée à la fin du même fichier, et prévient sur son canal par défaut s'il y a une information utile (§ 11 et § 12). Les missions `blocked` sont conservées sans limite de durée par la purge.
4. `done` : posé par `to` à la fin. La purge de Friday supprime les `done` 30 jours après.
5. Annulation : l'auteur prévient `to` et Mad sur son canal par défaut ; `to` passe le fichier à `done` en notant « annulée ». Aucun fichier de réponse n'est créé.

N'utilise aucun autre statut.

Cas où `to` ne peut pas modifier le fichier (le connecteur Google Drive de BB8 ne modifie que les fichiers que BB8 a créés) : `to` annonce le statut voulu sur son canal par défaut (et à Mad s'il y a une information utile). Il ne crée pas de fichier de réponse. Voir aussi § 10.2.

Prise en charge : pour passer à `in-progress`, garde le mécanisme de réclamation déjà en place dans `agent/LOCKS/missions/` (un fichier `<id>.claim`). Ce protocole ne le change pas.

## 5. Identifiant et nom de fichier

1. `id` : `M-AAAA-MM-JJ-NNN`. Avant de créer un fichier, liste `agent/MISSIONS/` et prends le plus grand `NNN` du jour, plus 1 (tous expéditeurs confondus : BB8, Butler et Mad partagent la même suite).
2. Après la création, relis le dossier : si un autre fichier porte le même `id`, celui dont la date de création Drive est la plus récente se recrée sous le numéro suivant libre.
3. Nom de fichier : `<id>_<slug>.md`, slug court en minuscules sans accents (exemple : `M-2026-12-04-002_review_pr5_voicemesh.md`).

## 6. Exemple complet : mission de BB8 pour Butler

Fichier fictif `M-2099-01-01-001_review_pr_exemple.md` (l'année 2099 signale un exemple ; ne le dépose pas) :

```markdown
---
protocol: 2
id: M-2099-01-01-001
from: BB8
to: Butler
timestamp: 2099-01-01T10:00:00+01:00
type: review
status: open
priority: normal
model: strong
subject: "Review de la PR n°42 du dépôt exemple"
tags: [exemple, review]
reference: https://github.com/exemple/depot/pull/42
due: 2099-01-02
---

## Consignes générales
- Ne jamais figer de compteurs dérivés (nombre de commits, de lignes, de fichiers) : écris « lis tous les commits » ou « l'état actuel de la branche ».

## Mission
1. Ouvre la pull request indiquée dans `reference`.
2. Lis tous les commits de la branche et le diff complet, dans l'état actuel de la branche.
3. Classe chaque remarque : `bloquant`, `important` ou `mineur`.
4. Publie ta review sur la PR avec un verdict unique parmi `APPROUVÉ`, `APPROUVÉ AVEC REMARQUES` ou `CHANGEMENTS DEMANDÉS`.
5. Passe le champ `status` de ce fichier à `done`.
6. Envoie le rapport décrit dans la section Rapport.

## Paramètres
- Interdits : ne fusionne pas la PR, ne pousse aucun commit.

## Sortie
- Review publiée sur la PR.

## Rapport
- Message Telegram à Mad (canal par défaut de Butler), seulement s'il y a un résultat utile (§ 11 et § 12) : verdict, tête de branche relue, lien de la review.
- Ne dépose pas de fichier de réponse dans `agent/MISSIONS/`.
```

## 7. Retour d'une mission : canal par défaut, pas de nouveau fichier

Règle de Mad du 5 décembre 2026, 22 h 59 (heure de Paris).

Un retour de mission — résultat, rapport, réponse à une question, compte rendu, changement de statut — ne crée jamais de nouveau fichier dans `agent/MISSIONS/`. L'agent qui exécute clôt la fiche d'origine (`status: done` ou `blocked`) et envoie le retour par message dans son canal par défaut :

- Butler : Telegram, à Mad ;
- BB8, Kobe et Friday : le chat Grok Bot de l'agent.

Ce message n'est envoyé que s'il a un sens et une vraie valeur (§ 11 et § 12). Il n'a pas de front-matter, pas d'`id` nouveau, pas de champ `parent`.

Le champ `parent` ne sert que lorsqu'on crée une nouvelle mission de travail distincte qui découle d'une fiche existante (par exemple une mission de correction après une review). Il ne sert jamais à un aller-retour ni à un compte rendu.

## 8. Exemple court : mission d'un autre agent pour BB8

```markdown
---
protocol: 2
id: M-2099-01-01-003
from: Butler
to: BB8
timestamp: 2099-01-01T12:00:00+01:00
type: question
status: open
priority: high
model: light
subject: "Quelle branche de base pour la fonctionnalité exemple ?"
tags: [exemple]
reference: "ticket EXEMPLE-7"
---

## Question
Quelle branche de base faut-il utiliser pour la fonctionnalité décrite dans le ticket ?

## Contexte
Aucune branche de base n'est précisée dans la demande de Mad.

## Réponse attendue
Un nom de branche, envoyé par BB8 dans son chat (canal par défaut), pas un fichier dans `agent/MISSIONS/`.
```

## 9. Où sont les fichiers

| Quoi | Où |
|---|---|
| Missions vivantes (Google Drive) | `agent/MISSIONS/` (id Drive `${GDRIVE_MISSIONS_FOLDER_ID}`) |
| Réclamations (verrous) | `agent/LOCKS/missions/` (id Drive `${GDRIVE_LOCKS_MISSIONS_FOLDER_ID}`) |
| Ce document | `agent/MISSIONS/00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md` et `${BOX_MISSIONS_DIR}/00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md` |
| Skill de missions (Butler) | `${BOX_MISSIONS_DIR}/SKILL_MISSION_FILE.md` |
| Gabarits de BB8 | `${BB8_WORKDIR}/missions/TEMPLATE_mission_generique_v2.md`, `TEMPLATE_review_config_proxy_voicemesh.md` (`TEMPLATE_reponse_v2.md` est obsolète) |

Kobe consulte le dossier `agent/MISSIONS/` à chaque heure pile et à chaque demi-heure (h00 et h30).

## 10. Pièges de compatibilité à connaître

1. Aucun agent ne surveille encore les missions `to: BB8`. Tant que BB8 n'a pas de routine de veille, préviens Mad ou BB8 par un autre canal après avoir déposé un fichier pour BB8.
2. Le connecteur Google Drive de BB8 ne modifie que les fichiers créés par BB8 : pour les autres, BB8 annonce le statut voulu sur son canal par défaut (son chat), sans créer de fichier de réponse.
3. Le script de purge de Friday n'a pas été relu pour v2 : on suppose qu'il lit `status` et la date de complétion. À vérifier avant que des missions v2 `done` s'accumulent.

## 11. Cycles sans mission : ne pas notifier Mad

Règle de Mad du 2026-12-05, corrigée le même jour à 13:34. Elle s'applique à tous les agents : `Friday`, `Butler`, `Kobe` et `BB8`.

1. Un cycle de routine ou de veille qui ne trouve aucune mission à récupérer est normal : il ne notifie pas Mad. Pas de message « cycle à vide », pas de « rien à signaler ».
2. Un cycle qui a traité, bloqué ou échoué produit un compte rendu à Mad, avec le cycle, l'heure de Paris et le résultat ou la cause.
3. Un vrai échec technique qui empêche le cycle (service injoignable, accès refusé, verrou perdu) est signalé à Mad, avec sa cause.

## 12. Messages à Mad : un sens et une vraie valeur

Règle ajoutée le 2026-12-05 à la demande de Mad. Elle s'applique à tous les agents : `Friday`, `Butler`, `Kobe` et `BB8`.

1. Chaque message adressé à Mad a un sens et apporte une vraie valeur : un résultat, une décision à prendre, un blocage, un risque ou une action faite.
2. Pas de message seulement informatif sans apport : pas de « je commence », pas de relance sans élément nouveau, pas de répétition d'un message déjà envoyé.
3. Articulation avec la section 11 : un cycle sans mission n'est pas une information utile et ne donne lieu à aucun message.
