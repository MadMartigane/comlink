---
protocol: 2
id: M-{{DATE}}-{{SEQ}}
from: {{FROM}}
to: {{TO}}
timestamp: {{ISO_TIMESTAMP}}
type: mission
status: open
priority: normal
model: {{MODEL}}  # strong (review de code, développement) ou light (indexation, scan, rapport)
subject: "{{SUBJECT}}"
tags: []
reference: "{{REFERENCE}}"
# parent: M-AAAA-MM-JJ-NNN
# due: AAAA-MM-JJ
---

<!--
Gabarit générique du protocole de missions v2. Voir 00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md.
- {{FROM}} et {{TO}} : BB8, Butler, Friday, Kobe ou Mad (casse exacte). Un seul destinataire.
- {{SEQ}} : prochain numéro libre du jour (NNN, 3 chiffres), après avoir listé agent/MISSIONS/.
- type : mission, review ou question (pour question, remplace les sections par Question / Contexte / Réponse attendue).
- priority : low, normal ou high (valeurs inchangées depuis v1). Obligatoire.
- Décommente parent seulement pour une nouvelle mission de travail distincte qui découle d'une autre ; jamais pour un retour, un rapport ou un changement de statut. Décommente due s'il y a une échéance. Supprime ce commentaire avant dépôt.
- Le retour de la mission part sur le canal par défaut de to (Telegram à Mad pour Butler ; le chat de l'agent pour BB8, Kobe et Friday), pas dans un nouveau fichier.
- N'écris jamais le statut pending, de mot de passe, de jeton ou de clé.
-->

## Mission
1. {{ÉTAPE_1}}
2. {{ÉTAPE_2}}

## Paramètres
- {{ENTRÉES_LIMITES_ACCÈS}}

## Sortie
- {{PRODUIT_FORMAT_EMPLACEMENT}}

## Rapport
- Canal par défaut de `to` : Telegram à Mad pour Butler ; le chat de l'agent pour BB8, Kobe et Friday.
- Contenu : `id`, statut final, {{CONTENU}}.
- Seulement s'il y a un résultat utile (sections 11 et 12 du document de référence). Ne dépose jamais de fichier de réponse dans `agent/MISSIONS/`.
