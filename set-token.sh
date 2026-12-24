#!/bin/sh
# Saves the bot token in .env. It isn't shown and doesn't end up in the shell's history.
cd "$(dirname "$0")" || exit 1
trap 'stty echo 2>/dev/null' EXIT INT
printf 'Incolla il token (non si vede) e premi Invio: '
stty -echo 2>/dev/null
IFS= read -r line
echo
token=$(printf %s "$line" | grep -oE '[0-9]{5,15}:[A-Za-z0-9_-]{30,60}' | head -n 1)
if [ -z "$token" ]; then
    echo "Non sembra un token: ho ricevuto ${#line} caratteri. Non ho cambiato niente, riprova."
    exit 1
fi
umask 077
grep -v '^BOT_TOKEN=' .env > .env.new
printf 'BOT_TOKEN=%s\n' "$token" >> .env.new
mv .env.new .env && echo "Token salvato."
