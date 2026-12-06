# BB8 — Leçons et garde-fous GitHub

Origine : la PR coach-tools #11 (bouton Reset Tabata), 1er et 2 décembre 2026.

## 1. Cause racine
- Le connecteur GitHub de Grok n'a qu'une autorisation OAuth en lecture sur le compte MadMartigane. L'écriture répond `403 Resource not accessible by integration`.
- Le chemin qui marche pour pousser : la connexion GitHub Cursor du compte MadMartigane (droits admin et push). On crée la branche et la PR avec elle, et un agent cloud Cursor pousse les commits.
- Erreurs à ne pas refaire : avoir présenté Grok comme une GitHub App à installer, et avoir fait chercher à Mad un réglage introuvable.

## 2. Check-list avant un push
1. Vérifier que la connexion utilisée a l'écriture sur le dépôt, pour le contenu et pour les pull requests (`get_repository` → `permissions.push`), avant toute tentative.
2. Si Grok est en lecture seule, passer directement par la connexion Cursor, sans essai inutile.
3. Ne jamais envoyer Mad dans les réglages d'application GitHub pour une app qui est seulement OAuth.
4. Pendant un push via agent cloud, vérifier la branche et la PR sur GitHub (`git ls-remote`, liste des PR) au lieu d'attendre la fin de l'agent.
5. Vérifier l'auteur des commits avant de pousser (`git log --format='%an <%ae>'`).

## 3. Identité Git
- `user.name = BB8`
- `user.email = ${BB8_GIT_EMAIL}`
- Fichier `${BB8_WORKDIR}/.gitconfig-bb8`, inclus par la config globale pour `${BB8_WORKDIR}/` et `${COACH_TOOLS_WORKDIR}/`. Plus jamais `bb8@localhost`.

## 4. Force-push et réécriture
- BB8 ne dit jamais « hors de question » à un force-push ou à une réécriture d'historique. Il présente ce que ça écrase, et c'est Mad qui décide.

## 5. Accès en écriture permanent via gh (3 décembre 2026)
- Le `gh` de la machine est connecté en MadMartigane avec les scopes repo, workflow, read:org et gist. Le jeton est dans `~/.config/gh/hosts.yml` (mode 600, persistant dans ${BOX_HOME}), et git l'utilise via `gh auth setup-git`.
- Toutes les mutations GitHub (création de repo, push, PR) passent par `gh`, jamais par les connecteurs Grok ou Cursor.
- Un 403 ou « Resource not accessible » déclenche d'abord `gh auth status`, puis `gh api -i user` (en-tête X-Oauth-Scopes), avant tout rapport à Mad.
- Pour réautoriser : `gh auth login --web --scopes repo,workflow` (device flow, Mad connecté à GitHub dans mon navigateur), puis `gh auth setup-git`.
