# Routine d'ingestion Import_RAG (Google Drive → RAG U13)

Dossier Drive : `U13/Import_RAG`, id `${GDRIVE_RAG_IMPORT_FOLDER_ID}`. Lecture seule côté Drive.
Rien ne tourne tout seul : une routine (agent) enchaîne les appels ci-dessous. Fréquence conseillée : 1×/jour,
**pas autour de 8 h** (réindexation = `chunks.jsonl` puis `index/` réécrits à quelques secondes d'écart ; la pastille
de 8 h pourrait lire un état intermédiaire). Ex. 7 h 00 ou 12 h 00.

Connecteur Drive : `user-Google-drive` (OAuth actif, outils `list_folder`, `get_file_metadata`) ; `user-Google Drive-xai`
peut aussi lister (`list_folder`, champs `items[]`), les deux formats sont lus par le script. Téléchargement :
outil intégré `DownloadFile` (connexion `user-Google-drive`), seule voie fiable pour un PDF.

## Étapes

1. Lister : `user-Google-drive` → `list_folder` `{"folderId": "${GDRIVE_RAG_IMPORT_FOLDER_ID}"}`
   (si `nextPageToken` : rappeler avec `pageToken`, fusionner les `files`). Écrire le JSON complet dans
   `${RAG_U13_STAGING_DIR}/_listing.json` (via Shell, heredoc ; `write_to_file` tronque au-delà de ~6 Ko et
   le script le détecte).
2. Planifier : `python3 ${RAG_U13_DIR}/ingest_import.py plan --listing ${RAG_U13_STAGING_DIR}/_listing.json`
   → JSON `to_download` (id, `local_name`), `skipped`, `ignored`, `conflicts`, `up_to_date`. Si `to_download` est vide :
   fin, ne rien dire (sauf `conflicts` / `skipped.changed_since` : à signaler à Mad).
3. Pour chaque entrée de `to_download` : `DownloadFile` `{"connection": "user-Google-drive", "source": {"fileId": "<id>"},
   "destination": {"path": "${RAG_U13_STAGING_DIR}/<local_name>"}}`.
4. Ingérer : `python3 ${RAG_U13_DIR}/ingest_import.py run --listing ${RAG_U13_STAGING_DIR}/_listing.json`
   (sortie JSON ; code 0 = ok, 3 = partiel (erreurs ou conflits listés), 1/2 = échec, état précédent restauré).
   Option d'essai : `--dry-run`. Durée ≈ 10 s.
5. Vérifier : `python3 ${RAG_U13_DIR}/rag_u13.py info` (n_passages, `source_files`) et un `ask` sur le nouveau
   contenu. Rapporter à Mad/Kobe : fichiers ingérés, nombre de passages, erreurs, fichiers ignorés ou écartés.

Le script copie dans `pdfs/`, lance `reindex.sh --no-sync`, vérifie (index synchronisé, aucune source perdue, au moins un
passage par nouveau fichier, `rag_u13.py info`), met à jour `state/import_manifest.json`, range les fichiers traités dans
`<staging>/_done/`, puis déclenche la synchro Shadow Drive seulement si `state/SYNC_ENABLED` existe.

## À savoir
- Un fichier est ré-ingéré si son `modifiedTime` change (l'ancienne version est sauvegardée dans `import/backup/…/replaced/`).
- Fichiers « skipped » du manifeste (versions périmées déjà examinées) : jamais ré-ingérés automatiquement.
- Formats : `.pdf` et `.md` ; Google Docs/Sheets natifs ignorés (les exporter en .md ou .pdf).
- Un PDF qui n'est pas un règlement DMU13/DFU13 est découpé par paragraphes (~400 mots) sous le titre = nom du fichier :
  vérifier `chunks.jsonl` et lancer `tests/calibrate.py` après chaque ajout (les seuils peuvent bouger).
- La routine ne doit jamais écrire sur Drive ni toucher `Photos/Index/`, `Photos/RECHERCHE - *`.

## Écarter un fichier (ne pas l'ingérer automatiquement)

Un id Drive en statut `skipped` dans `state/import_manifest.json` (et, pour que ça survive un reset, dans
`import/manifest.seed.json`, commité) n'apparaît jamais dans `to_download`. Commande :

```bash
python3 ${RAG_U13_DIR}/ingest_import.py exclude \
  --id ${GDRIVE_RAG_EXCLUDED_FILE_ID} \
  --name regles-temps-morts-FFBB.pdf \
  --note "en attente de décision de Mad" --seed
python3 ${RAG_U13_DIR}/ingest_import.py plan --listing ${RAG_U13_STAGING_DIR}/_listing.json
# le fichier doit figurer dans skipped, pas dans to_download
```

`--seed` (défaut) met aussi à jour `import/manifest.seed.json` : committer ce fichier. `--no-seed` ne touche que le
manifeste de travail. Un fichier déjà ingéré est refusé sans `--force`.
