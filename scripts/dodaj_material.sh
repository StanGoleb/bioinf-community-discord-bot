#!/usr/bin/env bash
# Puts course materials (PDF or TXT) on a bot's volume in the cluster. The repo is public: never commit them.
# Usage: scripts/dodaj_material.sh <szymon|wanda> file.pdf [more files]
set -euo pipefail
bot=${1:?szymon albo wanda}; shift
[[ $bot =~ ^(szymon|wanda)$ && $# -gt 0 ]] || { echo "Użycie: $0 <szymon|wanda> plik.pdf [...]"; exit 1; }
tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT
for f in "$@"; do
  case ${f,,} in
    *.pdf) pdftotext -enc UTF-8 "$f" "$tmp" ;;
    *.txt) cp -- "$f" "$tmp" ;;
    *) echo "Pomijam $f (tylko PDF i TXT)"; continue ;;
  esac
  if (( $(tr -d '[:space:]' < "$tmp" | wc -c) < 200 )); then
    echo "Pomijam $f: prawie brak tekstu, to pewnie skan (najpierw OCR)"; continue
  fi
  name=$(basename "$f"); name=$(printf '%s' "${name%.*}" | tr -c '[:alnum:]ąćęłńóśźżĄĆĘŁŃÓŚŹŻ._-' ' ')
  ssh k3s1_vpn "sudo kubectl -n discord-bots exec -i deploy/$bot -- sh -c 'mkdir -p /data/materialy && cat > \"/data/materialy/$name.txt\"'" < "$tmp"
  echo "Dodane: $name ($(wc -m < "$tmp") znaków)"
done
