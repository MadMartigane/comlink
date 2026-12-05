#!/usr/bin/env bash
# Scan de secrets et de données personnelles sur l'historique complet d'une branche.
# Usage : scripts/scan-secrets.sh [branche]   (défaut : HEAD)
# Codes : 0 = propre, 1 = trouvaille, 2 = outil manquant.
# Liste de termes interdits supplémentaire (noms, domaines perso…) :
#   $COMLINK_DENYLIST (défaut : ./scan-denylist.local.txt), un motif par ligne,
#   jamais versionnée (voir .gitignore).
set -uo pipefail
REF="${1:-HEAD}"
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
GITLEAKS="${GITLEAKS:-gitleaks}"
command -v "$GITLEAKS" >/dev/null 2>&1 || { echo "gitleaks introuvable (variable GITLEAKS)"; exit 2; }
rc=0

# Passe 1 : règles par défaut seules (sans -c, gitleaks lirait .gitleaks.toml).
DEFCFG="$(mktemp)"; printf '[extend]\nuseDefault = true\n' > "$DEFCFG"
echo "== gitleaks (règles par défaut) : historique de $REF"
if ! "$GITLEAKS" git --no-banner --redact --log-opts="$REF" -c "$DEFCFG" . ; then rc=1; fi
rm -f "$DEFCFG"
echo "== gitleaks (règles comlink) : historique de $REF"
if ! "$GITLEAKS" git --no-banner --redact --log-opts="$REF" -c "${COMLINK_GITLEAKS_CONFIG:-$ROOT/.gitleaks.toml}" . ; then rc=1; fi

# Contenu de tous les commits de la branche (diffs uniquement, sans en-têtes d'auteur)
HIST="$(git log -p --format= --no-color "$REF")"
check() { # $1 = libellé, $2 = regex étendue, $3 = filtre d'exclusion optionnel
  local hits
  hits="$(printf '%s\n' "$HIST" | grep -E '^\+' | grep -oE "$2" | sort -u)"
  if [ -n "${3:-}" ] && [ -n "$hits" ]; then hits="$(printf '%s\n' "$hits" | grep -vE "$3")"; fi
  if [ -n "$hits" ]; then echo "!! $1 :"; printf '   %s\n' $hits | head -20; rc=1; else echo "ok $1"; fi
}
check "ids Google Drive"        '(^|[^A-Za-z0-9_-])1[A-Za-z0-9_-]{24,43}($|[^A-Za-z0-9_-])'
check "adresses e-mail"         '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' '@(example\.(com|org|invalid))$'
check "hôtes réels"             'https?://[A-Za-z0-9.-]+' '//(([a-z0-9-]+\.)?example\.(com|org|invalid)|github\.com|www\.ffbb\.com|owncloud\.org|localhost|127\.0\.0\.1)$'
check "jetons"                  '(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)'
check "chemins de la box"       '(/home/(box|node)|/workspace/|/mnt/)[A-Za-z0-9._-][A-Za-z0-9._/-]*'

DENY="${COMLINK_DENYLIST:-$ROOT/scan-denylist.local.txt}"
if [ -f "$DENY" ]; then
  n=0
  while IFS= read -r term; do
    [ -z "$term" ] && continue
    case "$term" in \#*) continue;; esac
    if printf '%s\n' "$HIST" | grep -E '^\+' | grep -qiF -- "$term"; then n=$((n+1)); fi
  done < "$DENY"
  if [ "$n" -gt 0 ]; then echo "!! liste locale de termes interdits : $n terme(s) trouvé(s) (non affichés)"; rc=1; else echo "ok liste locale de termes interdits"; fi
else
  echo "-- pas de liste locale de termes interdits ($DENY)"
fi

# Fichiers binaires ou images : interdits (aucune photo dans ce dépôt)
BIN="$(git log --format= --name-only "$REF" | grep -iE '\.(jpe?g|png|gif|webp|heic|mp4|mov|pdf|db|sqlite)$' | sort -u)"
if [ -n "$BIN" ]; then echo "!! fichiers binaires ou images :"; printf '   %s\n' $BIN; rc=1; else echo "ok aucun binaire ni image"; fi

[ $rc -eq 0 ] && echo "== PROPRE ($REF)" || echo "== À CORRIGER ($REF)"
exit $rc
