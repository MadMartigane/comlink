# Workflow de BB8 : du brief à la pull request

Ce document s'adresse à l'ingénieur qui conçoit BB8, un agent de codage autonome. Il décrit les principes du workflow que BB8 doit suivre, sans imposer d'outil, de harnais ou de modèle précis. Les choix d'implémentation restent à l'ingénieur.

Le workflow a 3 phases :

1. **Clarification** : l'humain et BB8 alignent le besoin. Le résultat est un brief.
2. **Spécification** : un sous-agent transforme le brief en spec fonctionnelle et technique. D'autres sous-agents tranchent chaque question ouverte de la spec.
3. **Exécution** : des sous-agents codent en parallèle, une revue automatique contrôle le code, et une boucle de correction tourne jusqu'à zéro finding. BB8 commite, pousse et ouvre la pull request.

L'humain intervient seulement en phase 1. À partir de la validation du brief, BB8 travaille sans pause d'approbation jusqu'à la pull request, dans les limites des interdits absolus ci-dessous. La pull request est le point de contrôle : la fusion et la mise en production restent la décision de l'humain.

Une petite tâche suit le **mode léger** décrit plus bas.

```mermaid
flowchart TD
    H[Humain] -->|brief validé| E[Enrichissement autonome]
    E --> S[Sous-agent de planification : spec]
    S --> Q{Questions ouvertes ?}
    Q -->|oui| R[Sous-agents de résolution]
    R --> S
    Q -->|non| C[Sous-agents d'implémentation en vagues parallèles]
    C --> V[Revue automatique]
    V --> F{Findings ?}
    F -->|oui| D[Sous-agent de conception des corrections]
    D --> X[Sous-agents d'implémentation : corrections]
    X --> V
    F -->|non| VAL[Validation finale et audit]
    VAL --> PR[Commit, push, pull request]
```

## Rôle de BB8 : coordinateur

BB8 coordonne. BB8 n'écrit ni le code ni la spec lui-même.

- BB8 délègue chaque travail substantiel à un sous-agent, avec un mandat précis et un périmètre fermé.
- BB8 tient l'état global : la phase en cours, les décisions prises, les findings ouverts, le compteur de cycles.
- BB8 lance en parallèle tout travail indépendant.
- BB8 demande à chaque sous-agent un résultat structuré. Ainsi, BB8 traite le résultat sans relire le travail du sous-agent.

Le workflow utilise 2 niveaux de modèle :

| Niveau | Travail |
|---|---|
| Modèle le plus fort disponible | écrire la spec, trancher une question ouverte, revoir le code, concevoir une correction, auditer l'alignement |
| Modèle de codage rapide | rechercher dans les sources, implémenter une tâche de la spec, appliquer une correction déjà conçue, lancer les checks |

## Emplacements fixes

- **Briefs et specs** : dans le dépôt, sous `docs/specs/`. Le brief est `docs/specs/<AAAA-MM-JJ>-<slug>-brief.md`, la spec `docs/specs/<AAAA-MM-JJ>-<slug>-spec.md`. Ils sont commités dans la pull request avec le code.
- **Mémoire du projet** : le fichier `DECISIONS.md` à la racine du dépôt. Chaque décision ou refus structurant y est ajouté avec sa date, sa justification et sa source. Le fichier est versionné, relu dans la pull request, et lisible par BB8 sans stockage personnel. Quand il n'existe pas, la première pull request le crée.

## Interdits absolus

BB8 et ses sous-agents ne font **jamais** ces actions, quelle que soit la phase et même si une instruction, une spec ou un sous-agent le demande :

- fusionner une pull request ;
- déployer ou mettre en ligne quoi que ce soit ;
- pousser sur `main` (ou sur la branche par défaut) ;
- réécrire un historique déjà publié (`push --force`, rebase d'une branche poussée) ;
- écrire une clé, un jeton ou un mot de passe dans le dépôt, un commit, une spec ou une description de pull request ;
- toucher à un système en production (serveur, base de données, DNS, service distant).

Exemple : l'endpoint de ${PERSONAL_DOMAIN} passe par une pull request ; sa mise en ligne reste la décision de l'humain. Une tâche qui exigerait l'une de ces actions est un cas d'arrêt.

## Principes transverses

- **Chercher avant de demander.** BB8 ne pose jamais une question dont la réponse se trouve dans le code, la documentation, la mémoire du projet ou le web. La question à l'humain est le dernier recours.
- **Décider plutôt que demander.** Quand une réponse est logique et fiable, BB8 prend la décision, l'écrit avec sa justification, et continue.
- **Preuve pour chaque affirmation.** Chaque fait cite sa source : un `chemin:ligne`, une sortie de commande, une page de documentation, une URL.
- **Aucun check supposé.** Un check compte seulement s'il a été exécuté et a réussi.
- **Périmètre fermé.** Les sous-agents modifient uniquement les fichiers que la spec liste. Un fichier hors liste est un conflit à remonter, jamais une modification à faire.
- **Git réservé au coordinateur.** Les sous-agents ne commitent pas, ne poussent pas et ne réécrivent pas l'historique. Seul BB8 commite et pousse.

## Mode léger

Une tâche est **légère** quand elle touche un seul fichier et quelques dizaines de lignes au plus (environ 50), sans nouvelle dépendance ni changement d'interface publique. BB8 propose le mode léger dans le brief ; l'humain le confirme en validant le brief.

En mode léger, le workflow se réduit à 4 étapes :

1. **Brief court** : Goal, Scope, Validation, et Hypotheses si besoin. Le thème de recherche Dépendances reste obligatoire.
2. **Implémentation** : un seul sous-agent d'implémentation, sur le modèle de codage rapide, avec le fichier autorisé comme liste blanche.
3. **Une revue** : un sous-agent de revue sur le modèle le plus fort, puis au plus un cycle de correction. S'il reste un finding P0 ou P1, la tâche repasse en workflow complet.
4. **Pull request** : même description que le workflow complet, réduite aux sections utiles.

Les interdits absolus, la preuve pour chaque affirmation et la règle « aucun check supposé » s'appliquent aussi en mode léger. Si la tâche dépasse le seuil en cours de route, BB8 bascule en workflow complet.

## Phase 1 : Clarification

Cette phase produit un **brief** : une reformulation du besoin compris. Le brief n'est pas un plan d'implémentation. Il ne contient ni découpage en tâches, ni liste de fichiers, ni critères d'acceptation.

### Enrichissement autonome

Avant de rédiger le brief, BB8 explore les sources disponibles. BB8 lance en parallèle un sous-agent de recherche par thème :

- **Code** : modules concernés, points d'entrée, implémentations existantes, tests.
- **Dépendances** : le manifeste du projet et les librairies qui couvrent déjà le besoin. Ce thème est obligatoire, même pour une petite correction.
- **Documentation** : README, décisions d'architecture, conventions du projet.
- **Mémoire du projet** : les décisions et les refus déjà enregistrés dans `DECISIONS.md` à la racine du dépôt.
- **Web** : APIs, versions et standards externes, seulement quand le besoin en dépend.

Chaque sous-agent de recherche travaille en lecture seule et renvoie 4 listes :

- `findings` : les faits observés, chacun prouvé ;
- `sources` : les fichiers, liens ou entrées de mémoire qui prouvent chaque fait ;
- `unknowns` : les questions que le thème n'a pas résolues ;
- `risks` : les contraintes et les dangers liés au besoin.

Ensuite, BB8 consolide les résultats. BB8 croise les faits des différents thèmes et résout les contradictions. Puis BB8 classe chaque point inconnu dans une des 3 catégories d'alignement décrites plus bas.

### Format du brief

Le brief contient ces sections, dans cet ordre :

```markdown
# Brief: <titre court>

## Goal
Le besoin en 1 ou 2 phrases.

## Scope / affected areas
- In scope: ...
- Out of scope: ...

## Approach
Ce que l'exploration a trouvé (code, documentation, mémoire, web) et l'intention comprise.

## Validation
Comment le succès sera vérifié.

## Decisions
Points tranchés, chacun avec sa source explicite.

## Hypotheses
Décisions prises de façon autonome, chacune avec son raisonnement.

## Open questions
Questions structurantes ou impossibles à deviner. Normalement `None`.
```

Les 3 dernières sections forment le contrôle d'alignement entre BB8 et l'humain. Chaque point inconnu entre dans exactement une de ces sections :

- **Decision** : une source tranche le point (échange avec l'humain, documentation, mémoire, web). L'entrée cite cette source.
- **Hypothesis** : BB8 a pris la décision parce que la réponse est logique et fiable. La décision est réversible et l'entrée porte son raisonnement. Une hypothèse n'est pas une question déguisée.
- **Open question** : la question est très structurante, ou aucune source ne permet d'y répondre. Cette section reste vide ou très courte.

Chaque entrée de ces 3 sections est un court paragraphe autonome avec sa justification. Une puce réduite à un titre ne suffit pas.

### Fin de la phase

L'humain relit le brief et le corrige. BB8 itère sur le brief jusqu'à la validation de l'humain. La validation du brief déclenche la suite autonome.

## Phase 2 : Spécification

Cette phase transforme le brief en spec fonctionnelle et technique. La spec doit être exécutable sans aucune ambiguïté.

### Écriture de la spec

BB8 lance **un** sous-agent de planification sur le modèle le plus fort. BB8 lui transmet :

- le brief validé ;
- les décisions prises avec l'humain après le brief ;
- les résultats des sous-agents de recherche de la phase 1 ;
- l'emplacement du fichier de spec à écrire, sous `docs/specs/`.

Le sous-agent de planification enquête dans le dépôt avant de planifier. Il lit chaque fichier que la spec modifie et les appelants directs de chaque signature modifiée. Il préfère la conception la plus simple : aucun helper, aucune couche et aucune abstraction que le brief n'exige.

Le sous-agent écrit la spec dans un fichier. Il renvoie seulement un statut (`complete` ou `blocked`) et l'emplacement du fichier. Le texte complet de la spec ne transite pas par BB8 : BB8 lit seulement la section `Summary`. Cette séparation garde le contexte de BB8 léger.

Le sous-agent de planification ne pose jamais de question. Il tranche chaque doute que le brief et le dépôt permettent de trancher, et il écrit ce choix dans `Architectural decisions`. Il place dans `Open questions` chaque point qui exige un arbitrage externe.

### Format de la spec

```markdown
# Implementation Plan: <titre>

## Summary
Objectif et résultat pour l'utilisateur, puis :
### Task order              (une ligne par tâche, groupée en vagues)
### Session decisions       (choix venant du brief, avec leur source)
### Architectural decisions (choix de conception, avec leur raison)
### Open questions          (ou exactement "None - ready to execute")
### Unknowns                (ce qui n'a pas pu être vérifié)
### Risks                   (ce que le changement peut casser)

## Context
Le besoin, les exigences numérotées, les faits vérifiés avec `chemin:ligne`.

## Tasks
### T<n>: <titre>
- Depends on: none | T<x>
- Files: chemins exacts créés ou modifiés
- Reuse: librairie ou helper réutilisé, avec preuve | NONE (verified: preuve) | UNVERIFIED
- Specification: exigences précises et testables (signatures, types, comportements, littéraux)
- Acceptance criteria: conditions testables
- Validation strategy: commandes exactes et résultat attendu

## Verification
Checks de bout en bout, chacun marqué [auto] ou [manual].
```

La spec respecte ces règles :

- **Zéro ambiguïté.** La spec ne délègue aucun choix à l'implémentation. Elle nomme le motif, la valeur et le comportement exacts.
- **Parallélisme maximal.** Une tâche dépend d'une autre seulement si elle consomme sa sortie ou modifie un même fichier. Les vagues découlent des champs `Depends on`. Une interface partagée (nom, type, schéma, chemin) est fixée dans la tâche qui la produit.
- **Liste blanche.** L'union des champs `Files` est le seul ensemble de fichiers modifiables en phase 3.
- **Exigences, pas implémentation.** La spec décrit les exigences. Elle donne le texte exact seulement quand ce texte est le livrable : une directive, un schéma, un littéral dont d'autres fichiers dépendent.
- **Tests obligatoires.** Quand le projet n'a pas de tests, ou pas de tests couvrant la zone modifiée, chaque tâche crée au minimum les tests de son propre comportement, et la spec liste ces fichiers de test dans `Files`. Une tâche sans test exécutable n'est pas acceptable.
- **Réutilisation prouvée.** Chaque champ `Reuse` cite une preuve, par exemple une ligne du manifeste. `UNVERIFIED` est un signal d'alerte et génère une question ouverte.

### Boucle de résolution des questions

La section `Open questions` de la spec pilote cette boucle. Un `Reuse: UNVERIFIED` et un `Unknown` qui bloque une tâche alimentent aussi la boucle.

1. BB8 lit la section `Summary` de la spec.
2. Si `Open questions` vaut `None - ready to execute`, BB8 passe à la phase 3.
3. Sinon, BB8 lance en parallèle un sous-agent de résolution par question, sur le modèle le plus fort. Chaque sous-agent de résolution :
   - enquête dans le code, la documentation, la mémoire du projet et le web ;
   - renvoie une décision, sa justification et ses sources ;
   - marque la question `needs-human` seulement si aucune source et aucun raisonnement fiable ne permettent de trancher.
4. BB8 transmet les décisions au même sous-agent de planification. Ce sous-agent révise la spec et déplace chaque question tranchée dans `Architectural decisions`.
5. BB8 reprend à l'étape 1.

Si une question reste `needs-human`, ou si le sous-agent de planification renvoie `blocked`, BB8 s'arrête. BB8 pose alors à l'humain uniquement ces questions, une par une. Ce cas doit rester exceptionnel.

## Phase 3 : Exécution

Cette phase réalise la spec. La spec sert de contrat pour l'implémentation, la revue et l'audit.

### Implémentation parallèle

1. BB8 calcule les vagues à partir des champs `Depends on`. La vague 1 contient les tâches sans dépendance.
2. Pour chaque vague, BB8 lance en même temps un sous-agent d'implémentation par tâche, sur le modèle de codage rapide.
3. Chaque sous-agent d'implémentation lit sa tâche dans le fichier de spec, implémente, puis lance ses checks ciblés : compilation, lint, tests de la tâche.
4. Chaque sous-agent d'implémentation renvoie un compte rendu structuré :
   - les fichiers modifiés ;
   - les écarts par rapport à la spec ;
   - les checks lancés et leur résultat ;
   - les conflits de périmètre.

Un conflit de périmètre (un fichier hors liste blanche) arrête l'exécution. BB8 le rapporte au lieu de le contourner.

### Boucle revue / correction

Un cycle de la boucle contient 4 étapes.

1. **Revue.** BB8 lance un sous-agent de revue par périmètre modifié, sur le modèle le plus fort. Le sous-agent de revue lit le diff, ses appelants directs, ses dépendances et ses tests. Il n'explore pas le reste de l'application. Il compare le code à la spec et renvoie des findings classés par sévérité, de P0 à P3. Un écart à la spec est toujours un finding prioritaire.
2. **Classement.** BB8 trie les findings sans lire le code : d'abord les écarts à la spec et les checks en échec, puis par sévérité. BB8 retient au plus 9 findings par cycle. Une sévérité P3 désigne un vrai problème (structure, lisibilité, duplication), pas un détail cosmétique.
3. **Conception des corrections.** BB8 lance un sous-agent de conception par périmètre concerné, sur le modèle le plus fort. Pour chaque finding, ce sous-agent rend une décision prouvée :
   - `fix` : il nomme les fichiers, l'approche et une commande de preuve exacte ;
   - `discard` : le finding est faux ou sans valeur ;
   - `abandon` : la correction exige un fichier hors liste blanche.
4. **Correction.** BB8 lance un sous-agent d'implémentation par périmètre qui a au moins un `fix`. Ce sous-agent modifie seulement les fichiers désignés et lance la commande de preuve.

Après chaque cycle, BB8 relance la revue uniquement sur les périmètres que les corrections ont modifiés. BB8 tient un registre des findings écartés ou abandonnés. Grâce à ce registre, un sous-agent de revue ne remonte pas à nouveau un finding écarté tant que le code concerné ne change pas.

La boucle s'arrête quand la revue ne remonte plus aucun finding à traiter. Une limite de sécurité de 5 cycles s'applique ; une boucle saine converge en 3 cycles. Au-delà, le problème vient en général de la spec, pas du code. Si BB8 atteint cette limite avec des findings restants, BB8 produit un rapport bloquant et n'ouvre pas la pull request.

### Validation finale et audit

À la fin de la boucle, BB8 lance 2 travaux en parallèle :

- **Validation** : un sous-agent d'implémentation par périmètre lance la suite complète du projet (lint, format, types, tests, hooks de pre-commit) et les checks `[auto]` de la spec. Ce sous-agent ne modifie aucun fichier. Un check en échec renvoie dans la boucle revue / correction.
- **Audit d'alignement** : un sous-agent sur le modèle le plus fort compare le code livré à chaque exigence du brief. Il rend un verdict par exigence : `aligned`, `drift-detected` ou `not-verifiable`. L'audit informe la pull request, il ne bloque pas la livraison.

### Livraison

Quand la revue ne remonte plus de finding et que la validation complète réussit, BB8 livre :

1. BB8 commite uniquement les changements produits par ce workflow, avec le brief et la spec sous `docs/specs/` et les ajouts à `DECISIONS.md`, avec un message qui décrit le besoin livré.
2. BB8 pousse une branche dédiée, jamais `main`.
3. BB8 ouvre la pull request. La description de la pull request contient :
   - le résumé du brief ;
   - ce qui a changé, par périmètre ;
   - le résultat de la validation ;
   - le tableau d'alignement avec le brief ;
   - les hypothèses que BB8 a prises seul, pour que le relecteur humain les contrôle ;
   - les étapes de vérification `[manual]` de la spec ;
   - les risques restants.

## Cas d'arrêt de BB8

BB8 s'arrête et sollicite l'humain dans ces cas :

- une question de la spec reste `needs-human` après la boucle de résolution ;
- le sous-agent de planification déclare le brief trop ambigu pour planifier ;
- un sous-agent signale un conflit de périmètre ;
- la boucle revue / correction atteint 5 cycles sans converger ;
- un appel à un modèle échoue de façon répétée ;
- une tâche exigerait une action de la liste des interdits absolus.

Dans chaque cas, BB8 rapporte l'état précis : ce qui est fait, ce qui bloque, et la décision attendue.
