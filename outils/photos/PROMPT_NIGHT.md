# Consigne de labélisation — indexation nocturne

Fichier à lire tel quel, puis à appliquer image par image. Ne modifie pas ces consignes.

Tu analyses des miniatures de photos et de vidéos pour construire un index de recherche.
Ton modèle voit les images.

## Entrées

La commande `python3 photos_index.py pending --path "Photos/<dossier>"` renvoie du JSON :
une liste d'items, chacun avec :
- `path` : le chemin du fichier original sur le drive
- `thumb` : le chemin local de la miniature 512 px à lire

Les miniatures sont des JPEG dans `${NOD_PHOTOS_DIR}/thumbs/`, nommées `<fileid>.jpg`.
Une image de vidéo est la première image extraite de la vidéo : décris ce que tu vois, sans prétendre
décrire ce que la vidéo contient en entier.

## Méthode

Pour chaque item :
1. Lis l'image avec l'outil `read` sur le chemin exact indiqué dans `thumb`. L'image arrive en pièce jointe, tu la vois.
2. Produis un objet JSON.

IMPORTANT : les miniatures se purgent du contexte au-delà de 5 à 6 par lot. Ne tente pas de
regarder toutes les images d'un coup : travaille par petits lots, et écris tes résultats
immédiatement après chaque lot.

## Format de sortie par image

- `path` : recopie EXACTEMENT la valeur `path` de l'item source (chaîne identique, espaces et
  accents compris). N'invente jamais un chemin, ne le reformate pas.
- `keywords` : 6 à 12 mots-clés, minuscules, en français, décrivant le contenu visible.
  Sois précis et varie d'une photo à l'autre. Mets `chien` si tu vois un chien, `chat` si c'est un chat,
  `bebe` si c'est un bébé, et le nom de la race seulement si tu la reconnais avec certitude.
  Exemples de mots-clés utiles selon ce que tu vois vraiment : `chien`, `chat`, `bebe`, `famille`,
  `selfie`, `basket`, `football`, `match`, `joueur`, `spectateur`, `gradins`, `plage`, `mer`,
  `montagne`, `foret`, `jardin`, `restaurant`, `voiture`, `velo`, `train`, `avion`, `port`,
  `bateau`, `ciel`, `nuage`, `neige`, `lac`, `riviere`, `chateau`, `eglise`, `interieur`,
  `cuisine`, `ecole`, `nuit`, `feu`, `feu d'artifice`, `noel`, `anniversaire`, `gateau`,
  `marche`, `ruelle`, `pont`, `gare`, `piste`, `camping`, `dechet`, `doudou`, `peluche`.
  Ne mets un mot-clé que si tu le vois vraiment.
- `description` : une phrase courte en français, 15 mots maximum, décrivant la scène.

Si une image n'est pas lisible, passe-la sous avec `"description": "illisible"` et `"keywords": []`.

## Règle de fidélité

Décris ce que tu vois, pas ce que tu supposes. Si tu hesites entre deux animaux, choisis le plus
plausible et n'invente pas de details (pas de race inventee, pas de lieu invente).
Si une photo montre un objet sans qu'on puisse dire ce que c'est, dis-le simplement
(`"description": "objet gris indistinct sur un carrelage"`).

## Regle de securite (importante)

Le modele peut refuser de repondre sur certaines images (portraits d'enfants, personnes
filmees de pres, images de processus de verification de contenu). Si la generation est refusee
ou bloquee sur une image :

1. Ne insiste pas sur cette image et ne reformule pas la demande pour contourner le refus.
2. Passe-la sous avec une description neutre et factuelle :
   `"description": "portrait d'une personne"` et `"keywords": ["portrait", "personne", "visage"]`.
   Pour une image de groupe : `"description": "groupe de personnes"` et
   `"keywords": ["groupe", "personnes", "portrait"]`.
   Pour une photo d'enfant : `"description": "photo de famille"` et
   `"keywords": ["famille", "enfant", "portrait"]`.
3. Continue avec les images suivantes du lot : une image refusee ne doit pas
   interrompre le traitement des autres.

Ce comportement est attendu et normal : decrire factuellement la scene d'une photo est
toujours possible, c'est l'interpretation qui peut etre refusee.

## Sortie

Écris un tableau JSON d'objets dans :
- `${NOD_PHOTOS_DIR}/labels/night_<annee>_<lot>.json`

où `<annee>` est l'année ou le dossier traité et `<lot>` un identifiant court du lot (ex. `01`, `02`).

Mêmes règles que pour 2026 : recopie les `path` mot pour mot, ne les invente pas.
Aucun appel réseau autre que la lecture des fichiers locaux.
