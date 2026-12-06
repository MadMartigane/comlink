# Brief – finalisation RAG U13 (2026-12-01)

Source : mission de Mad transmise par Butler (appel vocal), cadrée par l'agent parent de BB8.

- A. Lire le dossier et le README.
- B. Seuil « hors corpus » calibré (questions du corpus vs hors sujet), signal `not_in_corpus`, sortie JSON stable documentée.
- C. Skill de requête : mode réponse sourcé (fichier, page, article, couvert/non couvert) et mode « pastille du matin »
  sans répétition récente avec historique persistant ; `skill/SKILL.md` ; tests hors ligne. Pas de skill ni de routine dans l'app.
- D. Bundle autonome (code, modèle, skill, métadonnées, manifeste SHA-256, PDF, requirements.txt verrouillé, MODE_EMPLOI.md),
  test de réinstallation dans un dossier temporaire.
- E. Script de synchro Shadow Drive + hook en arrière-plan après build_index.py, protégé par un drapeau.
  Règles : rclone copy seulement, --transfers 1 --checkers 1 --tpslimit 0.1, flock sur ${PHOTOS_BASE_DIR}/.drive.lock,
  jamais en parallèle, reprise progressive sur 429, vérification des empreintes, rien dans Photos/Index/ ni Photos/RECHERCHE - *,
  aucun identifiant dans le bundle ni les journaux. Premier envoi : approuvé par Mad (relayé par l'agent parent) après tests verts.
- Hors périmètre : règlements généraux du Comité (ajoutés à la main par Mad).
