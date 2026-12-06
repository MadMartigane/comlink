---
name: rag-u13-reglements
description: Répondre aux questions sur les règlements sportifs particuliers U13 basket du Comité du Nord (DMU13 garçons, DFU13 filles, saison 2026-27) avec citation fichier/page/article, dire clairement quand le corpus ne couvre pas la question, et tirer la « pastille culturelle du matin » (court extrait de règle sans répétition récente).
---

# RAG U13 – règlements sportifs particuliers (Comité du Nord, 2026-27)

Moteur local, hors ligne : `${RAG_U13_DIR}/rag_u13.py` (se relance seul dans `venv/`). Il **ne rédige pas** :
il renvoie des passages d'origine avec leur source. C'est toi qui formules la réponse, uniquement à partir d'eux.
Schéma complet : `${RAG_U13_DIR}/JSON_SCHEMA.md`.

## 1. Répondre à une question

```bash
python3 ${RAG_U13_DIR}/rag_u13.py ask "Combien de joueurs maximum sur la feuille de match ?" -k 3
python3 ${RAG_U13_DIR}/rag_u13.py ask "Dates des demi-finales ?" --cat DMU13   # garçons ; DFU13 = filles
```

Lis le JSON (stdout) :
- `status` = `"covered"` (`covered: true`) : réponds avec les `passages` (le 1er en priorité, vérifie les suivants).
- `status` = `"uncertain"` : correspondance faible. Lis `passages[].text`. S'ils contiennent la réponse, réponds
  en citant ; sinon, traite comme `not_in_corpus`.
- `status` = `"not_in_corpus"` : `passages` est vide. Ne cite rien de `nearest` (diagnostic seulement).

Quand le règlement diffère entre garçons et filles (nombre de poules, montées, phase finale…), précise la catégorie
(`category` : DMU13 = U13 masculin, DFU13 = U13 féminin) ou relance avec `--cat`. Si la question ne précise pas,
donne les deux ou demande laquelle.

### Comment citer
Chaque passage a `citation` = `"<fichier>, p. <pages>, <article>"`. Mets la citation après l'information :

> Les rencontres se jouent en 4 × 7 min avec arrêts, mi-temps de 5 min.
> Source : Reglement-sportif-particulier-DMU13.pdf, p. 4, Annexe – Temps de jeu et horaire officiel

Cite un chiffre ou une date exactement comme dans `text`. N'ajoute rien qui n'y figure pas.

### Quand le corpus ne couvre pas
Dis-le explicitement, sans deviner, par exemple :

> Les règlements U13 du Comité du Nord que j'ai (règlements sportifs particuliers DMU13/DFU13 2026-27) ne
> traitent pas de ce point. Il relève probablement des règles FFBB / mini-basket ou des règlements généraux du CDNBB,
> que je n'ai pas.

Le champ `scope` liste ce qui est couvert (formule de compétition, brassage, phases, montées/descentes, phases
finales, qualification, participation : mixité, nombre de joueurs, licences ; horaire et temps de jeu) et ce qui ne
l'est pas (ballon, panier, terrain, défense de zone, lancers, arbitrage/OTM, forfaits et pénalités, règlements généraux).

## 2. Pastille culturelle du matin

```bash
python3 ${RAG_U13_DIR}/rag_u13.py pill               # pastille du jour, enregistrée dans l'historique
python3 ${RAG_U13_DIR}/rag_u13.py pill --dry-run     # aperçu sans rien enregistrer
```

Champs utiles : `excerpt` (≤ 320 caractères, texte d'origine), `citation`, `category_label`, `article`.
Présente-la courte, par exemple :

> 🏀 Pastille U13 – Annexe, temps de jeu (garçons) : « Temps de jeu : 4 x 7 min avec arrêts… »
> Source : Reglement-sportif-particulier-DMU13.pdf, p. 4, Annexe – Temps de jeu et horaire officiel

- Un 2e appel le même jour renvoie la même pastille (`reused_today: true`) : relancer une routine ne crée pas de doublon.
- `--force` tire une autre pastille le même jour (et l'enregistre).
- Aucune répétition avant que les 20 passages soient sortis ; jamais le même article deux jours de suite
  (y compris la version garçons/filles). Historique : `${RAG_U13_DIR}/state/pill_history.jsonl`.

## 3. Erreurs et maintenance
- Code retour 2 + `{"mode":"error","error":...}` : signale l'erreur, ne réponds pas de mémoire.
- `python3 ${RAG_U13_DIR}/rag_u13.py info` : modèle, nombre de passages, seuils.
- Ajouter un règlement : déposer le PDF (ou un `.md`) dans `pdfs/`, puis suivre `MODE_EMPLOI.md` (extraction, découpage, `build_index.py`). Les passages d'un `.md` n'ont pas de page : `citation` = « fichier, article ».
  La synchro Shadow Drive part en arrière-plan après l'indexation si `state/SYNC_ENABLED` existe.
- Ne modifie pas les fichiers du corpus ni l'historique à la main.
