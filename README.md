# comlink

Process, skills, scripts, gabarits et documents de protocole des agents de Mad :
**BB8** (développement), **Butler** (exécution, reviews), **Nod** (exécutant
Telegram du Shadow Drive), **Friday** (coordination), **Kobe** (basket, RAG U13).

Ce dépôt est **public** : il ne contient aucun secret, aucune donnée personnelle,
aucune photo, aucun identifiant Drive réel ni aucun nom de joueur.

## Règle de stockage (fixée par Mad le 5 décembre 2026)

| Quoi | Où |
|---|---|
| Données personnelles (photos, index, bases, documents privés) | Shadow Drive |
| Échanges de missions (fiches `M-AAAA-MM-JJ-NNN`) | Google Drive, `agent/MISSIONS/` |
| Process, skills, scripts, gabarits, documentation | **ce dépôt** |

Le dépôt est la **source de vérité**. Une copie d'un de ces fichiers sur un
Drive est remplacée par un court fichier de renvoi qui pointe vers le fichier
du dépôt (liste dans [`docs/RENVOIS_DRIVE.md`](docs/RENVOIS_DRIVE.md)). On
modifie le dépôt par pull request, puis on recopie si un agent a besoin d'une
copie locale.

## Arborescence

```
comlink/
├── README.md                 ce fichier
├── config.example.env        variables de configuration, valeurs factices
├── .gitleaks.toml            règles de scan propres au dépôt
├── scripts/
│   └── scan-secrets.sh       scan obligatoire avant chaque push
├── docs/
│   ├── INVENTAIRE.md         chaque fichier recensé : migré ou exclu (raison)
│   └── RENVOIS_DRIVE.md      copies Drive à remplacer par un renvoi
├── protocole/                protocole de missions v2 (tous les agents)
│   ├── 00_PROTOCOLE_MISSIONS_v2_LISEZMOI.md
│   ├── SKILL_MISSION_FILE.md
│   ├── PASSAGE_PROTOCOLE_V2_BUTLER.md
│   ├── gabarits/             modèles de fiches (mission, review)
│   └── archive/              protocole v1 (lecture des anciennes fiches)
├── agents/                   process propres à chaque agent
│   ├── bb8/  butler/  friday/  kobe/  nod/
├── outils/
│   ├── photos/               CLI d'index photos, verrou de base, sauvegarde
│   └── missions-purge/       purge des missions terminées (Shadow Drive)
└── rag-u13/                  documentation et skill du RAG U13 (le code reste
                              dans son dépôt local, voir docs/INVENTAIRE.md)
```

Chaque domaine arrive par sa propre pull request vers `develop`.

## Configuration

Toute valeur propre à une installation (id Drive, hôte, chemin, compte) est
une variable. Dans les documents, elle s'écrit `${NOM}` ; dans les scripts,
elle est lue dans l'environnement.

```bash
cp config.example.env config.local.env   # ignoré par git
$EDITOR config.local.env                 # vraies valeurs
set -a; . ./config.local.env; set +a     # avant d'utiliser un script
```

`config.local.env` ne contient **aucun secret**. Les identifiants WebDAV et
les jetons restent dans le fichier de secrets de chaque machine (chmod 600),
jamais dans le dépôt ni dans un message.

## Contribuer

- Branches : `main` (stable) ← `develop` (intégration) ← `feat/<domaine>`.
  Aucun push direct sur `main` ; Mad est seul à merger.
- Commits conventionnels (`feat:`, `fix:`, `docs:`, `chore:`…).
- Avant chaque push : `scripts/scan-secrets.sh <branche>` doit afficher
  `PROPRE`. Il lance gitleaks (règles par défaut puis `.gitleaks.toml`) et
  cherche, dans tout l'historique de la branche : ids Drive, e-mails, hôtes,
  jetons, chemins de machine, binaires et images, ainsi que les termes de la
  liste locale `scan-denylist.local.txt` (noms, domaines personnels ; jamais
  versionnée).
- Si une donnée réelle entre dans un commit poussé : ne pas réécrire
  l'historique soi-même, prévenir Mad.

## Licence

MIT, voir [LICENSE](LICENSE).
