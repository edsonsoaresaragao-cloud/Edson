#!/usr/bin/env bash
# Enter existing provider credentials only in the owner's VPS terminal.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
die() { printf '%s\n' "$*" >&2; exit 1; }
case "${1:-}" in
  brave) variable=AUTOMOTIVE_BRAVE_API_KEY; label='Brave Search (web, imagens e páginas de produtos)' ;;
  serpapi) variable=PARTS_SERPAPI_KEY; label='SerpApi (ofertas de peças)' ;;
  youtube) variable=YOUTUBE_API_KEY; label='YouTube Data API (vídeos)' ;;
  openai) variable=OPENAI_API_KEY; label='OpenAI API (síntese das fontes encontradas)' ;;
  *) die 'Uso: bash scripts/configure-search.sh brave | serpapi | youtube | openai' ;;
esac
[ -f .env ] && [ ! -L .env ] || die 'O arquivo privado .env da instalação precisa existir.'
[ -r /dev/tty ] || die 'Execute em um terminal interativo da VPS.'
printf '%s\n' "Configuração: $label. Use uma chave de uma conta que você já possui."
printf '%s\n' 'O uso segue os preços, créditos e limites do provedor; este comando não contrata planos.'
IFS= read -r -s -p 'Cole a chave da API (não será exibida): ' api_token < /dev/tty
printf '\n' > /dev/tty
[[ ${#api_token} -ge 16 && ${#api_token} -le 512 && "$api_token" =~ ^[a-zA-Z0-9._-]+$ ]] || die 'Formato de chave inválido; nenhuma configuração foi alterada.'
mkdir -p .cache/hostinger
chmod 700 .cache/hostinger
backup=".cache/hostinger/env-before-search-$(date -u +%Y%m%dT%H%M%SZ)-$$"
cp -p .env "$backup"
chmod 600 "$backup"
temporary="$(mktemp "$PWD/.env.search-XXXXXX")"
trap 'rm -f -- "$temporary"' EXIT
found=false
while IFS= read -r line || [ -n "$line" ]; do
  if [[ "$line" == "$variable="* ]]; then
    if [ "$found" = false ]; then printf '%s=%s\n' "$variable" "$api_token"; fi
    found=true
  else
    printf '%s\n' "$line"
  fi
done < .env > "$temporary"
if [ "$found" = false ]; then printf '%s=%s\n' "$variable" "$api_token" >> "$temporary"; fi
unset api_token
chmod 600 "$temporary"
mv -f -- "$temporary" .env
printf '%s\n' "$variable configurada. A cópia anterior de .env foi guardada em diretório privado."
docker compose --env-file .env -f compose.prod.yaml -f compose.hostinger.yaml \
  up -d --no-deps --force-recreate web worker
printf '%s\n' 'Configuração aplicada. Faça uma nova pesquisa no site para validar a chave e as permissões.'
