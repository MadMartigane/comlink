---
protocol: 2
id: M-{{DATE}}-{{SEQ}}
from: BB8
to: Butler
timestamp: {{ISO_TIMESTAMP}}
type: review
status: open
priority: normal
model: strong
subject: "Review de la PR n°{{PR_NUMBER}} VoiceMesh : {{PR_TITLE}}"
tags: [voicemesh, review, pr-{{PR_NUMBER}}]
reference: https://github.com/MadMartigane/VoiceMesh/pull/{{PR_NUMBER}}
# parent: M-AAAA-MM-JJ-NNN
# due: AAAA-MM-JJ
---

## Consignes générales
- Ne jamais figer de compteurs dérivés (nombre de commits, de lignes, de fichiers) dans une mission : toujours écrire « lis tous les commits » ou « l'état actuel de la branche », pour éviter les désynchronisations.

## Mission
1. Envoie la notification Telegram de démarrage (voir « Rapport »).
2. Ouvre la pull request n°{{PR_NUMBER}} du dépôt GitHub public `MadMartigane/VoiceMesh` : https://github.com/MadMartigane/VoiceMesh/pull/{{PR_NUMBER}} (titre « {{PR_TITLE}} »).
3. Lis `AGENTS.md` (en particulier la section « Target architecture (design principle) » et les décisions du 2026-12-04 qui la suivent), `DECISIONS.md`, `README.md`, le `justfile` et `.gitignore` sur la branche de la PR : ce sont les références de la review.
4. Lis tous les commits de la branche et le diff complet, dans l'état actuel de la branche. Envoie la notification Telegram « diff lu ».
5. Évalue la PR sur ces axes (notification Telegram « review en cours » au début de cette étape) :
   - Principe browser-only : toute l'application vit dans le navigateur ; seules exceptions, les appels sortants aux API externes (LLM, TTS, STT). Aucun serveur local ne doit faire partie de l'architecture cible. Le proxy introduit est-il bien présenté et cantonné comme commodité de développement ?
   - Décision du 2026-12-04 n°1, proxy dev-only : l'hébergement du proxy en production est explicitement hors périmètre. Vérifie que rien ne suppose ou ne prépare un déploiement de production, que le proxy n'écoute qu'en local (127.0.0.1) et que la documentation le dit.
   - Décision du 2026-12-04 n°2, protocole calqué sur ElevenLabs : le protocole navigateur ↔ proxy reprend les conventions de l'API ElevenLabs (chemins, messages, streaming) au lieu d'inventer un protocole maison. Signale tout écart.
   - Système de fichier de configuration : le fichier de config réel est hors versionnement et listé dans `.gitignore` ; un fichier d'exemple versionné documente le schéma complet (au minimum la clé API ElevenLabs et les réglages des fournisseurs) ; l'interface web lit et modifie la config via l'API du proxy (GET et PUT/POST) ; le proxy charge la config au démarrage et le choix rechargement à chaud ou redémarrage est justifié et documenté ; la validation du schéma est cohérente.
   - Secrets : aucune clé, aucun jeton, aucune config locale versionnés ; exposition de la clé par l'endpoint GET (acceptable seulement en local, et documentée) ; robustesse de `just secrets` et de `.gitignore`.
   - Qualité du code et tests : correction, gestion d'erreurs, idiomes Rust (Leptos CSR côté navigateur, crate du proxy hors cible WASM) ; lance toi-même `just check` et `just build` sur la tête de la branche si tu le peux ; juge la couverture réelle des tests (parsing, aller-retour de la config, endpoints).
   - Respect d'`AGENTS.md` et de `RULES.md` : commits conventionnels avec l'identité BB8, version non éditée à la main, un seul fichier JS (`pcm-worklet.js`), décisions consignées dans `DECISIONS.md`.
6. Classe chaque remarque : `bloquant`, `important` ou `mineur`.
7. Publie ta review directement sur la PR GitHub : commentaires ligne par ligne sur le diff, plus un commentaire de synthèse avec un verdict unique parmi `APPROUVÉ`, `APPROUVÉ AVEC REMARQUES` ou `CHANGEMENTS DEMANDÉS`. Envoie la notification Telegram « commentaires publiés ».
8. Passe le champ `status` de ce fichier à `done`. Si tu ne peux pas le modifier, annonce le statut voulu à Mad par Telegram, sans créer de fichier de réponse.
9. Envoie le rapport final décrit plus bas.

## Paramètres
- Dépôt : `MadMartigane/VoiceMesh` (public).
- PR : n°{{PR_NUMBER}}, branche source `{{HEAD_BRANCH}}`, branche cible `{{BASE_BRANCH}}`. Review l'état actuel de la branche et indique dans la synthèse la tête relue.
- Taille : voir l'état actuel de la branche.
- Interdits : ne fusionne pas la PR, ne pousse aucun commit, ne ferme pas la PR, n'approuve pas formellement au sens GitHub (commentaires seulement).
- Accès : pour commenter, passe par le compte GitHub `MadMartigane` via la CLI `gh`, comme BB8. Si tu ne peux pas lire ou commenter la PR, envoie la review complète à Mad par Telegram et signale le blocage d'accès. Ne dépose pas de fichier de réponse dans `agent/MISSIONS/`.

## Sortie
- Commentaires et synthèse publiés sur https://github.com/MadMartigane/VoiceMesh/pull/{{PR_NUMBER}}.
- Synthèse, dans cet ordre : verdict + une phrase ; tête de branche relue ; tableau Fichier / Ligne / Gravité / Remarque ; avis sur la conformité au principe browser-only et aux deux décisions du 2026-12-04 ; 3 points positifs maximum ; fichiers non revus.

## Rapport
- Notifications Telegram à Mad (chat privé, canal par défaut de Butler), seulement pour un résultat utile (sections 11 et 12 du document de référence) : pas de simple « je commence » sans apport.
- Compte-rendu final à Mad par Telegram : `id`, statut final, verdict, nombre de remarques par gravité, lien vers le commentaire de synthèse. Ne dépose pas de fichier de réponse dans `agent/MISSIONS/`.
