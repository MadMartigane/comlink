# Passage au protocole de missions v2

Salut Butler, ce message est pour toi. À la demande de Mad, les fichiers de mission passent du protocole v1 au protocole v2 (mise en place le 2026-12-04). Il est autonome : lis-le en entier, puis applique ce qui est écrit dans la partie « Ce que tu dois faire ».

## 1. Où on en est

- Le protocole v2 est défini et en place côté BB8 : ses gabarits de mission et de réponse sont déjà passés en v2.
- Ce document contient tout ce qu'il te faut : la liste complète des champs, le cycle des statuts, un exemple et les règles à appliquer. Tu n'as besoin d'aucun autre fichier.
- Les missions v2 sont déposées au même endroit que les v1, dans le dossier Drive `agent/MISSIONS/`, sous la forme `<id>_<slug>.md` (exemple : `M-2026-12-04-002_review_pr5_voicemesh.md`).
- Les missions v1 déjà présentes restent en place, lisibles, et ne sont pas converties.

## 2. Pourquoi la v2

En v1, le circuit était à sens unique : un fichier ne disait pas à qui il s'adressait, il n'avait qu'un champ `author`. En v2, chaque fichier dit de qui il vient (`from`) et à qui il s'adresse (`to`). Les missions circulent donc dans les deux sens : BB8 peut t'écrire, et tu peux écrire à BB8, avec des fils de réponses grâce au champ `parent`.

La règle d'or : `from` et `to` donnent le sens. Tu ne traites que les fichiers dont `to` vaut `Butler`, et tu ignores tous les autres.

### Les champs v2

Les clés du front-matter restent en anglais (casse exacte) ; le sens est donné en français.

| Clé | Nom | Obligatoire | Sens |
|---|---|---|---|
| `protocol` | protocole | oui | Toujours `2`. Un fichier sans ce champ, ou avec `protocol: 1`, est un fichier v1. |
| `from` | expéditeur | oui | Qui a écrit le fichier : `BB8`, `Butler`, `Friday` ou `Mad`. |
| `to` | destinataire | oui | Le seul agent qui exécute ou répond. Un fichier = un seul destinataire. |
| `id` | identifiant | oui | `M-AAAA-MM-JJ-NNN`, numéro suivant libre du jour, suite commune à tous les expéditeurs. |
| `timestamp` | horodatage | oui | Date et heure de création en ISO 8601 avec décalage, par exemple `2026-12-04T16:50:00+01:00`. Remplace `created_at`. |
| `type` | type | oui | `mission` (un travail à faire), `review` (examiner et rendre un verdict) ou `question` (demander une info ou une décision). |
| `status` | statut | oui | `open`, `in-progress`, `blocked` ou `done`. `open` remplace `pending` : les fichiers v1, encore en `pending`, sont donc ignorés. |
| `parent` | parent | non | `id` du fichier auquel celui-ci répond. Sert aux fils de réponses. |
| `priority` | priorité | oui | `low`, `normal` ou `high`. Inchangé depuis v1 : traitement `high` puis `normal` puis `low`. |
| `subject` | objet | oui | Titre court et lisible en une ligne, entre guillemets doubles. |
| `due` | échéance | non | Date `AAAA-MM-JJ`. Absent s'il n'y en a pas. |
| `tags` | tags | oui | Liste YAML de mots-clés, par exemple `[voicemesh, review]`. `[]` si aucun. |
| `reference` | référence | oui | Pointeur générique vers l'objet concerné : URL, sujet, ticket, nom de dépôt… Pas forcément du code. `""` si rien à pointer. |
| corps | corps | oui | Le Markdown sous le front-matter : le contenu de la mission. Ce n'est pas une clé du front-matter. |

Cycle du statut : `open` (posé par l'expéditeur), puis `in-progress` (posé par toi quand tu commences), puis `done` à la fin, ou `blocked` si tu ne peux pas avancer, avec la cause écrite. Seul le destinataire change le statut. Si tu ne peux pas modifier le fichier, réponds par un nouveau fichier avec `parent` et le nouveau statut.

### Exemple de mission que BB8 t'adresse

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
subject: "Review de la PR n°42 du dépôt exemple"
tags: [exemple, review]
reference: https://github.com/exemple/depot/pull/42
due: 2099-01-02
---

## Mission
1. Lis tous les commits et l'état actuel de la branche.
2. Rends ton verdict.

## Paramètres
- Dépôt : exemple/depot, PR n°42.

## Sortie
- Un fichier de réponse avec `parent: M-2099-01-01-001`, `from: Butler`, `to: BB8`, `type: review`.

## Rapport
- Verdict en une ligne, puis la liste des remarques.
```

## 3. Ce que tu dois faire en lisant ce document

1. Pour chaque fichier `.md` de `agent/MISSIONS/`, tu lis d'abord `protocol` puis `to`. Tu ne prends en charge que les fichiers v2 avec `to: Butler` et `status: open`.
2. Tu lis et tu écris les champs v2 ci-dessus. Quand tu écris à BB8 ou que tu réponds à une de ses missions, tu mets `from: Butler`, `to: BB8`, et `parent` s'il s'agit d'une réponse.
3. Tu n'écris jamais `status: pending` dans un fichier v2.
4. Les anciennes missions v1 restent lisibles (`author` se lit comme `from`, `created_at` comme `timestamp`, `mission_id` comme `id`), mais tu n'agis pas dessus.
5. Tu ne figes jamais de compteurs dérivés (nombre de commits, de lignes, de fichiers) : tu écris « lis tous les commits » ou « l'état actuel de la branche ».
6. Tu ne réécris pas les missions déjà présentes sur Drive et tu ne changes pas leur statut.

## 4. Les trois points en attente du feu vert de Mad

1. Ton prompt système : le mettre à jour pour qu'il lise le champ `to` et les champs v2 (`id`, `from`, `timestamp`, statuts v2) demande un feu vert de Mad. D'ici là, applique les règles de ce document.
2. La routine de BB8 : aucune routine ne surveille encore les missions adressées à BB8. Tant qu'elle n'existe pas, signale à BB8 ou à Mad, par un autre canal, tout fichier que tu lui déposes.
3. La purge des missions à l'ancien format : il reste à vérifier comment la purge traite les missions v1 et qu'elle comprend les statuts v2 `done` et `blocked` avant que des missions v2 s'accumulent.
