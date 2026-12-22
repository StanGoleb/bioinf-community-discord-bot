#!/usr/bin/env bash
# Replaces only CRAFTY_TOKEN in bots/myxococcus/.env; the input is not echoed, other lines stay.
set -euo pipefail
cd "$(dirname "$0")/.."
env=${ENV_FILE:-bots/myxococcus/.env}
[[ -f $env ]] || { echo "Brak $env, uruchom najpierw scripts/set_secrets_myxococcus.sh"; exit 1; }
read -rsp "Klucz API z Crafty: " ct; echo
[[ $ct =~ ^[^.[:space:]]+\.[^.[:space:]]+\.[^.[:space:]]+$ ]] || { echo "To nie wygląda na token z Get A Token (powinien mieć 2 kropki). Nic nie zmieniono."; exit 1; }
umask 077
tmp=$(mktemp "$env.XXXX")
trap 'rm -f "$tmp"' EXIT
{ grep -v '^CRAFTY_TOKEN=' "$env" || true; printf 'CRAFTY_TOKEN=%s\n' "$ct"; } > "$tmp"
mv "$tmp" "$env"
echo "Zapisane. Token Discorda bez zmian."
