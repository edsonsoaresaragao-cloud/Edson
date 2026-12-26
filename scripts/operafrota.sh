#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
compose() {
  docker compose --env-file .env --env-file .cache/hostinger/operafrota.env -f compose.prod.yaml -f compose.hostinger.yaml -f compose.operafrota.yaml "$@"
}
case "${1:-help}" in
  prepare)
    python3 scripts/prepare-operafrota.py "${@:2}"
    ;;
  start)
    [ -f .cache/hostinger/operafrota.env ] || { printf '%s\n' 'Prepare primeiro o projeto completo.' >&2; exit 1; }
    python3 scripts/prepare-operafrota.py --refresh-bundled
    compose config --quiet
    compose build operafrota
    # Back up the private database before additive Django migrations.
    compose run --rm --no-deps operafrota python -c 'import sqlite3,pathlib,datetime; p=pathlib.Path("/data/db.sqlite3"); backup=p.with_name("before-migrate-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%f")+".sqlite3"); source=sqlite3.connect(p.as_uri()+"?mode=ro",uri=True) if p.exists() else None; target=sqlite3.connect(backup) if source else None; source.backup(target) if source else None; target.close() if target else None; source.close() if source else None'
    compose run --rm --no-deps operafrota python -m django migrate --noinput
    compose run --rm --no-deps operafrota python -m django operafrota_refresh_bases
    compose up -d --wait --force-recreate operafrota
    compose run --rm --no-deps proxy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
    touch .cache/hostinger/operafrota.enabled
    compose up -d --wait proxy
    printf '%s\n' 'OperaFrota iniciado. Confira cadastro, e-mail, login e permissões antes de liberar às pessoas.'
    ;;
  owner)
    compose exec operafrota python -m django operafrota_owner
    ;;
  email)
    python3 scripts/configure-operafrota-mail.py
    compose config --quiet
    compose build operafrota
    compose up -d --wait --force-recreate operafrota
    compose exec -T operafrota python -m django operafrota_mailcheck
    ;;
  email-check)
    compose exec -T operafrota python -m django operafrota_mailcheck
    ;;
  gf-stages-check)
    compose exec -T operafrota python - < scripts/diagnose-operafrota-gf-stages.py
    ;;
  confirmations)
    compose exec -T operafrota python - < scripts/send-operafrota-confirmations.py
    ;;
  status)
    compose ps operafrota
    ;;
  *)
    printf '%s\n' 'Uso: bash scripts/operafrota.sh prepare --database BANCO.sqlite3 | prepare --new-database | start | owner | email | email-check | gf-stages-check | confirmations | status'
    ;;
esac
