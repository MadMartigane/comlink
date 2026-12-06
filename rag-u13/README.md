# rag-u13 — RAG des règlements U13 basket

Moteur local de recherche dans les règlements sportifs particuliers U13
(DMU13 / DFU13) : il renvoie des passages sourcés, l'agent rédige la réponse.

| Fichier | Rôle |
|---|---|
| [`skill/SKILL.md`](skill/SKILL.md) | skill de requête : réponse sourcée, « hors corpus », pastille du matin |
| [`docs/import-rag-routine.md`](docs/import-rag-routine.md) | routine d'ingestion depuis le dossier Drive `U13/Import_RAG` |
| [`docs/specs/2026-12-01-rag-u13-finalisation-brief.md`](docs/specs/2026-12-01-rag-u13-finalisation-brief.md) | brief de finalisation du 1er décembre 2026 |

Responsabilités (décision de Mad du 5 décembre 2026) : **Kobe** gère les
données (contenu, ingestion, dédoublonnage) et sa routine d'import ; **BB8**
gère la partie technique (code, scripts, évolutions).

Le **code** (`rag_u13.py`, `ingest_import.py`, `build_*.py`, `reindex.sh`,
`sync_drive.sh`, tests) reste pour l'instant dans son dépôt local
(`${RAG_U13_DIR}`), et le **corpus** (PDF, textes, index) n'entre jamais ici.
Variables : `RAG_U13_DIR`, `RAG_U13_STAGING_DIR`, `GDRIVE_RAG_IMPORT_FOLDER_ID`,
`GDRIVE_RAG_EXCLUDED_FILE_ID` (voir `config.example.env`).

Aucune donnée personnelle : pas de nom de joueur, pas de photo.
