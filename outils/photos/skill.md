# Photos Index CLI — Shadow Drive

Index local photos and videos from Shadow Drive, extract EXIF/GPS metadata, generate thumbnails, and search descriptions with SQLite FTS5.

Ce document est le mode d'emploi du script, à l'usage d'un agent qui reprend le travail.

## Locations

Chemins sur cette machine (variable `PHOTOS_BASE_DIR`, défaut `${PHOTOS_BASE_DIR}`) :

- Script : `${PHOTOS_BASE_DIR}/Index/photos_index.py`
- Base SQLite : `${PHOTOS_BASE_DIR}/Index/photos.db` (le script active le mode WAL à l'écriture ; la copie actuelle est encore en mode `delete`)
- Miniatures : `${PHOTOS_BASE_DIR}/thumbs/<fileid>.jpg` — le dossier est vide pour l'instant (les 14 796 vignettes sont restées sur la machine Nod). Les chemins stockés dans la base pointent encore vers `${NOD_PHOTOS_DIR}/thumbs/` ; le script les réécrit à la lecture.
- Lots de descriptions : `${PHOTOS_BASE_DIR}/labels/<batch>.json`
- Revues : `${PHOTOS_BASE_DIR}/revue/`
- Identifiants : variables d'environnement `SHADOW_WEBDAV_USER` et `SHADOW_WEBDAV_PASS` (jeton Sync), éventuellement fichier `$PHOTOS_BASE_DIR/.secrets/shadow-drive.env`. Ne jamais afficher ni copier leur contenu.
- URL WebDAV : `${SHADOW_BASE_URL}/remote.php/webdav` (ne pas utiliser `/remote.php/dav/files/<user>`).
- Original Nod (référence) : `${NOD_PHOTOS_DIR}/`.

L'index est une donnée dérivée, reconstruisible depuis Shadow Drive, qui reste la source de vérité.

## Commands

```bash
cd ${PHOTOS_BASE_DIR}/Index
python3 photos_index.py init
python3 photos_index.py list --path "Photos/<folder>"
python3 photos_index.py fetch --path "Photos/<folder>"
python3 photos_index.py exif --path "Photos/<folder>"
python3 photos_index.py pending --path "Photos/<folder>"
python3 photos_index.py label --file labels/<batch>.json
python3 photos_index.py search --query "<query>"
python3 photos_index.py sync [--json]      # entretien : diff complet drive/base
python3 photos_index.py status
python3 photos_index.py backup             # obsolète : utiliser backup_to_drive.py
python3 db_lock.py acquire|pull|renew|release|status   # verrou de base (voir plus bas)
python3 backup_to_drive.py [--no-db]       # sauvegarde vers Photos/Index/ (verrou requis pour la base)
```

Options de recherche :

- `--date YYYY-MM` — filtre sur la date de prise de vue.
- `--near LAT LON --within KM` — filtre par coordonnées GPS.
- `--limit N` — nombre de résultats.

## Verrou de base (photos_db.lock)

Toute tâche qui **modifie** `photos.db` (sync/entretien, `label`, `applymoves`,
`list`/`fetch`/`exif`, `init`, sauvegarde de la base) prend d'abord le verrou de
base partagé entre Butler, Nod et BB8. Les lectures (`status`, `search`,
`pending`, `sortplan`) n'en ont pas besoin.

- Fichier sur le Drive : `agent/LOCKS/photos_db.lock` (texte `clé=valeur` :
  `state` libre|pris, `owner`, `task`, `token`, `acquired_at`, `expires_at`,
  `updated_at`, `last_owner`, `last_task`, `released_at`). On ne le supprime
  jamais : la libération écrit `state=libre`.
- Il est **distinct** de `agent/MISSIONS/.lock`, qui signale seulement qu'une
  mission Nod est en cours. Ne jamais confondre ni modifier l'un pour l'autre.
- Outil : `db_lock.py` (Python standard, WebDAV), à côté de `photos_index.py`.
  Il retient le jeton dans un état local `.photos_db.lock.state` (dans le
  dossier de la base). Durée de vie 45 min par défaut, prolongeable.
- Prise sans création atomique (WebDAV) : lire le verrou ; s'il est libre ou
  expiré, écrire le sien avec un jeton aléatoire, attendre 15 s, relire ; si le
  jeton relu n'est pas le sien, abandonner (code 4).

Procédure exacte (une commande à la fois ; sur la machine Butler, chaque
commande qui touche le Drive est encadrée par `flock ${PHOTOS_BASE_DIR}/.drive.lock`) :

```bash
python3 db_lock.py acquire --owner <butler|nod> --task <tâche> [--ttl 45]
#   code 0 : verrou pris -> continuer
#   code 3 (pris par un autre) ou 4 (course perdue) : NE RIEN MODIFIER,
#   s'arrêter proprement et réessayer au cycle suivant.
#   Ligne « ALERTE A SIGNALER A MAD » : un verrou expiré a été repris -> le signaler.
python3 db_lock.py pull      # copie temporaire, PRAGMA integrity_check, ancienne
                             # copie gardée en photos.db.prev-<date>, base de
                             # référence (SHA-256 du Drive) mémorisée
#   code != 0 : ne rien modifier, lancer release, signaler.
python3 photos_index.py <sync|label|applymoves|...>   # le travail lui-même
python3 db_lock.py renew [--ttl 45]   # avant expiration si la tâche est longue
python3 backup_to_drive.py   # refuse photos.db sans verrou valide, sans pull,
                             # ou si la base du Drive a changé depuis le pull
python3 db_lock.py release   # toujours, même après un échec (state=libre)
python3 db_lock.py status    # consultation, à tout moment
```

Garde-fous intégrés :

- `photos_index.py` refuse les commandes qui modifient la base si l'état local
  ne montre pas un verrou détenu et non expiré (vérification locale, sans
  réseau). `PHOTOS_DB_LOCK_GUARD=off` est réservé à une copie de test.
- `backup_to_drive.py` vérifie sur le Drive que le jeton est le nôtre et non
  expiré, puis que `Photos/Index/photos.db` a toujours le SHA-256 relevé au
  `pull` ; sinon il n'envoie rien (code 3). `--no-db` envoie seulement les
  docs et scripts, sans verrou.
- Codes `db_lock.py` : 0 ok, 2 configuration, 3 pris/non détenu, 4 course
  perdue, 5 réseau, 6 base du Drive invalide.

Variables (machine Nod notamment) : `PHOTOS_INDEX_DIR` (dossier de
`photos.db`, défaut : dossier du script), `PHOTOS_SECRETS` (fichier des
identifiants, sinon `~/.secrets/shadow-drive.env`), `PHOTOS_DB_LOCK_REMOTE`,
`PHOTOS_DB_LOCK_TTL`, `PHOTOS_DB_LOCK_SETTLE`, `PHOTOS_DELAY`.

## Indexing flow

0. Prendre le verrou de base puis `db_lock.py pull` (section « Verrou de
   base »). Fin du flux : `backup_to_drive.py`, puis `db_lock.py release`.
1. `init` pour créer ou mettre à jour le schéma.
2. `list --path "<dossier>"` pour énumérer les fichiers via PROPFIND et peupler `media`.
3. `fetch --path "<dossier>"` pour télécharger ou générer les vignettes.
4. `exif --path "<dossier>"` pour extraire EXIF et GPS.
5. `pending --path "<dossier>"` pour obtenir le lot JSON à décrire.
6. Pour chaque vignette, produire un objet exactement ainsi :
   ```json
   {"path":"<chemin exact de la source>","keywords":["<mot-clé>"],"description":"<description>"}
   ```
7. Enregistrer le lot en JSON et lancer `label --file labels/<batch>.json`.
8. `status` et vérifier les compteurs media, thumbnail, label et index.

Toujours recopier `path` caractère par caractère depuis la sortie de `pending`. Avant d'importer un lot, confirmer que chaque `path` existe dans la table `media`.

## Entretien (sync)

`sync` est la commande de maintenance quotidienne (tâche planifiée 5 h et 13 h,
et déclenchement manuel sur « j'ai mis à jour des photos ») :

0. `db_lock.py acquire --owner <qui> --task entretien-sync`, puis
   `db_lock.py pull` (section « Verrou de base (photos_db.lock) »). Verrou
   pris par un autre : ne rien faire, reprendre au passage suivant.
1. Un `PROPFIND` unique met `media` à jour : ajouts insérés, déplacements
   reconnus par `fileid` (les états vignette/EXIF/étiquettes suivent le
   fichier), absents marqués `removed=1` (jamais effacés de la base), retours
   rétablis, contenus remplacés (même chemin, autre `fileid`) repris de zéro.
2. Ajouts : miniatures + EXIF récupérés automatiquement (8 workers).
3. Étiquetage vision des ajouts : UNIQUEMENT les années déjà couvertes par la
   phase 2. La règle exacte utilise la colonne `source` : `sync` pour les
   fichiers apportés/repris par l'entretien, `phase1` pour le reste. Une
   année est couverte quand tous ses fichiers `phase1` sont étiquetés
   (`SUM(CASE WHEN label_done=1 OR source='sync' THEN 1 ELSE 0 END) = COUNT(*)`).
   Une année en rattrapage nocturne n'est jamais couverte, même si la sync de
   5 h croise la passe nocturne.
4. Les items `to_label` sont décrits par sous-agents (PROMPT_NIGHT.md, lots de
   9 à 13), vérifiés (paths identiques à la source) puis injectés avec `label`.
5. Relancer `sync` : attendu `nouveaux 0`, `à étiqueter 0` (idempotence).
6. `backup_to_drive.py` pour rafraîchir la sauvegarde sur le drive, puis
   `db_lock.py release` (toujours, même après un échec).

`Photos/Index/` (sauvegarde) et `Photos/RECHERCHE -*` (copies temporaires de
résultats de recherche, convention du 28/11/2026, nettoyées à la main par
l'owner) sont ignorés par le listing et la sync.

## API and implementation notes

- Endpoint vignette : `/index.php/core/preview?fileId=<oc:fileid>&x=512&y=512`.
- Les vignettes tolèrent le parallélisme (8 workers, aucun échec de rate-limit). PROPFIND et les autres routes WebDAV sont bien plus restrictifs — environ une requête toutes les 8 à 13 secondes — donc ne pas les paralléliser.
- `x=512` produit une image d'environ 1024×1024 ; `x=256` donne un fichier nettement plus léger (~14 Ko) mais perd du détail.
- Les vidéos obtiennent aussi une vignette extraite de la vidéo.
- L'extraction EXIF lit 128 Ko en mémoire et appelle `exifread.process_file(io.BytesIO(data), details=False, extract_thumbnail=False)`. Dans exifread 3.5.1, `exifread.process_bytes` n'existe pas.
- Le GPS vient des tags `GPS GPSLatitude` / `GPS GPSLongitude` plus leurs tags de référence.
- Les MP4 n'ont souvent pas d'EXIF exploitable, donc `taken_at` peut rester `NULL` : c'est normal.
- FTS5 doit utiliser une table classique `fts5(keywords, description, path)`. Ne pas utiliser `content=''` : une table contentless ne stocke pas `path`, le JOIN avec `media` ne renvoie alors aucune ligne.
- Chaque `label` doit supprimer la ligne FTS existante puis la réinsérer, sinon les résultats de recherche se dupliquent.
- Bug connu et corrigé : `fetch` et `exif` construisaient leur requête SQL en ajoutant le binding `path LIKE ?` même quand aucun `--path` n'était fourni. La clause et le binding doivent être ajoutés ensemble.

## Vision labelling guidance

Un lot d'étiquetage modifie la base : `db_lock.py acquire` + `pull` avant le
premier `label`, `renew` si le travail dépasse la durée du verrou,
`backup_to_drive.py` puis `release` à la fin (section « Verrou de base »).

Benchmark de plusieurs modèles de vision sur le même dossier de photos :

- **GLM-5.3-Flash en 512 px** — le plus cohérent : aucune identification grave erronée, étiquette d'espèce ou de race stable sur tout le lot.
- **GLM-5.3-Flash en 256 px** — moins de mots-clés par photo et une erreur grave occasionnelle.
- **MiniMax M3.1 Flash (via OpenCode Go) en 512 px** — cohérent mais race parfois fausse.
- **MiniMax M3.1 Flash en 256 px** — beaucoup d'erreurs graves (espèce lue comme un autre animal) et des étiquettes qui changent d'une photo à l'autre.

Mesures réelles sur 35 photos, 4 passes, effort `max` :

| Passe | Durée | Coût | Erreurs graves |
|---|---|---|---|
| GLM-5.3-Flash 512 | 2 min 10 s | 0,0382 $ | 0 / 33 |
| GLM-5.3-Flash 256 | 2 min 09 s | 0,0359 $ | 1 / 33 |
| MiniMax M3.1 Flash 512 | 2 min 48 s | 0,0691 $ | 1 / 33 |
| MiniMax M3.1 Flash 256 | 3 min 32 s | 0,0607 $ | 6 / 33 |

Règles qui en découlent :

1. **Modèle de vision : au choix de l'owner.** Benchmark initial (ci-dessous)
   en faveur de GLM-5.3-Flash, mais lors des tests d'usage (28/11/2026) GLM a
   montré une censure plus forte et une pertinence moindre sur certaines
   photos ; l'owner a retenu DeepSeek et règle les modèles à la main. Les
   mesures ci-dessous restent un historique, pas une consigne courante.
2. **Taille : 512 px.** Le gain du 256 est marginal en temps et en coût, mais il coûte 4 à 6 mots-clés par photo.
3. **Effort `max`** sur chat, checks et travail de fond. Les checks utilisent par défaut le raisonnement le plus léger que le modèle propose : l'effort doit être fixé explicitement.
4. **Le coût est dominé par la génération du texte, pas par la taille de l'image**, donc passer en 256 px ne change pas l'ordre de grandeur. Estimer le coût par image en extrapolant depuis une passe mesurée sur un nombre d'images connu avant de lancer un gros lot.
5. **Les sous-agents héritent du modèle du tour qui les lance** : un sous-agent ne voit les images que si le modèle du chat qui le lance les supporte.
6. **Les miniatures se purgent du contexte au-delà de 5 à 6 par lot.** Travailler par petits lots de 9 à 13, écrire les résultats immédiatement, ne pas chercher à garder toutes les images en mémoire.

## Verification

- Confirmer que `list` a bien peuplé les chemins et les fileId attendus.
- Confirmer que les vignettes existent pour les images et pour les vidéos.
- Confirmer que les dates EXIF et les coordonnées GPS n'apparaissent que lorsqu'elles sont présentes dans le fichier source.
- Confirmer que chaque chemin étiqueté correspond à une ligne de `media`.
- Lancer des recherches représentatives sur des mots-clés, descriptions, dates et lieux connus.
- Vérifier `status` et relancer uniquement l'étape manquante.
