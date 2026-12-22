#!/usr/bin/env bash
# Asks for the secrets without echoing them and saves bots/myxococcus/.env (gitignored, 600).
set -euo pipefail
cd "$(dirname "$0")/.."
read -rsp "Token bota z Discorda (zakładka Bot): " dt; echo
[[ $dt =~ ^[^.[:space:]]+\.[^.[:space:]]+\.[^.[:space:]]+$ ]] || { echo "To nie wygląda na token bota (powinien mieć 2 kropki)."; exit 1; }
read -rsp "Klucz API z Crafty: " ct; echo
[[ -n $ct && ! $ct =~ [[:space:]] ]] || { echo "Pusty klucz albo spacja w środku."; exit 1; }
umask 077
printf 'DISCORD_TOKEN=%s\nCRAFTY_TOKEN=%s\n' "$dt" "$ct" > bots/myxococcus/.env
chmod 600 bots/myxococcus/.env
echo "Zapisane w bots/myxococcus/.env"
