#!/usr/bin/env bash
# Interactive installer for the owner's new Hostinger VPS. No Render access.
set -euo pipefail
umask 077
die() { printf '%s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die 'Execute no console web da sua VPS como root.'
domain="${1:-edson-oficina.com.br}"
[[ "$domain" =~ ^[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)+$ ]] || die 'Informe um domínio completo, sem https://.'
command -v docker >/dev/null || die 'Docker ausente. Use o modelo Ubuntu com Docker da Hostinger.'
docker compose version >/dev/null
if ! command -v git >/dev/null || ! command -v curl >/dev/null || ! command -v openssl >/dev/null; then
  apt-get update
  apt-get install -y git curl openssl ca-certificates
fi
command -v flock >/dev/null || die 'Instale util-linux para executar o instalador com bloqueio exclusivo.'

repo=https://github.com/edsonsoaresaragao-cloud/Edson.git
directory=/opt/edson-oficina
if [ ! -e "$directory" ]; then
  git clone --depth 1 --branch main "$repo" "$directory"
fi
[ -d "$directory/.git" ] || die 'O diretório /opt/edson-oficina já existe e não é o repositório esperado; nada foi substituído.'
[ "$(git -C "$directory" remote get-url origin)" = "$repo" ] || die 'Origem Git diferente da esperada; atualização recusada.'
cd "$directory"
mkdir -p .cache/hostinger
chmod 700 .cache/hostinger
exec 9>.cache/hostinger/install.lock
flock -n 9 || die 'Outro instalador já está em execução.'
git diff --quiet && git diff --cached --quiet || die 'Existem alterações locais no código; atualização recusada.'
git fetch origin main
git merge --ff-only origin/main

if [ ! -e .env ] && [ ! -L .env ]; then
  bash scripts/hostinger.sh prepare "$domain"
else
  [ -f .env ] && [ ! -L .env ] || die 'A configuração .env existente precisa ser conferida.'
  [ "$(sed -n 's/^DOMAIN=//p' .env)" = "$domain" ] || die 'O domínio em .env é diferente; nenhuma configuração foi substituída.'
  [ "$(sed -n 's/^APP_URL=//p' .env)" = "https://$domain" ] || die 'A origem APP_URL em .env precisa ser conferida antes de continuar.'
  chmod 600 .env
fi

printf '%s\n' 'Construindo o site. Esta etapa pode levar alguns minutos.'
bash scripts/hostinger.sh build
bash scripts/hostinger.sh init-new
bash scripts/hostinger.sh admin
bash scripts/hostinger.sh start
bash scripts/hostinger.sh status

# Report the local application's status independently of public DNS/TLS.
docker compose --env-file .env -f compose.prod.yaml -f compose.hostinger.yaml exec -T web \
  node -e "fetch('http://127.0.0.1:3000/api/health').then(r=>{if(!r.ok)process.exit(1);console.log('Aplicação e banco respondendo no servidor.');}).catch(()=>process.exit(1))"

printf '\n%s\n' "Verificando o endereço público https://$domain ..."
if curl --fail --silent --show-error --connect-timeout 10 --max-time 25 \
  --resolve "$domain:443:127.0.0.1" "https://$domain/api/health" >/dev/null && \
  curl --fail --silent --show-error --connect-timeout 10 --max-time 25 "https://$domain/api/health" >/dev/null; then
  printf '%s\n' "HTTPS respondeu. Acesse https://$domain e valide aulas, imagens e login."
else
  printf '%s\n' 'HTTPS público ainda não confirmado. Confira o DNS A @ apontando para o IP desta VPS e as portas 80/443.'
  printf '%s\n' 'O projeto permanece instalado; não é necessário recriar o banco para corrigir DNS ou certificado.'
fi
printf '%s\n' 'Instalação independente: usuários, progresso e contadores do Render não foram recuperados.'
printf '%s\n' 'Uploads S3, e-mail e buscas por API precisam das respectivas credenciais no arquivo privado .env.'
