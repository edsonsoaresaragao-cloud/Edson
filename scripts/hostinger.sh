#!/usr/bin/env bash
# Supports restoring a backup or explicitly initializing a separate new database.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

die() { printf '%s\n' "$*" >&2; exit 1; }
validate_domain() {
  local domain="${1:-}" label
  local -a labels
  [[ ${#domain} -le 253 && "$domain" =~ ^[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)+$ ]] ||
    die 'Informe um domínio completo, sem https:// ou caminho; por exemplo edson-oficina.tech.'
  IFS='.' read -r -a labels <<< "$domain"
  for label in "${labels[@]}"; do
    [ "${#label}" -le 63 ] || die 'Um dos rótulos do domínio excede 63 caracteres.'
  done
}
compose() {
  if [ -f .cache/hostinger/operafrota.enabled ]; then
    [ -f .cache/hostinger/operafrota.env ] || die 'Configuração privada do OperaFrota ausente.'
    docker compose --env-file .env --env-file .cache/hostinger/operafrota.env -f compose.prod.yaml -f compose.hostinger.yaml -f compose.operafrota.yaml "$@"
  else
    docker compose --env-file .env -f compose.prod.yaml -f compose.hostinger.yaml "$@"
  fi
}
configured() {
  [ -f .env ] || die 'Execute primeiro: bash scripts/hostinger.sh prepare dominio-completo'
  compose config --quiet
}
sql() { compose exec -T db psql -X -v ON_ERROR_STOP=1 -At -U edson -d edson -c "$1"; }
db_identity() { sql 'SELECT system_identifier FROM pg_control_system()'; }
state_dir() { mkdir -p .cache/hostinger; chmod 700 .cache/hostinger; }
empty_database() {
  [ "$(sql "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','S','f')")" = 0 ]
}
ready_database() {
  marker=.cache/hostinger/restored-db
  if [ ! -s "$marker" ]; then marker=.cache/hostinger/new-db; fi
  [ -s "$marker" ] || die 'Prepare o banco com restore BACKUP.dump ou, para uma instalação nova, init-new.'
  [ "$(db_identity)" = "$(cat "$marker")" ] || die 'O volume do banco mudou desde a preparação; operação bloqueada.'
  check_schema
}
check_schema() {
  [ "$(sql "SELECT count(*) FROM (VALUES ('public.\"User\"'), ('public.\"Content\"'), ('public._prisma_migrations')) AS t(name) WHERE to_regclass(name) IS NOT NULL")" = 3 ] ||
    die 'O banco não contém as tabelas esperadas do EDSON OFICINA.'
}
case "${1:-help}" in
  prepare)
    domain="${2:-}"
    # A domain is public configuration, not a URL, credential or shell fragment.
    validate_domain "$domain"
    [ ! -e .env ] && [ ! -L .env ] || die 'O arquivo .env já existe; nenhuma configuração foi substituída.'
    command -v openssl >/dev/null || die 'Instale openssl antes de preparar a configuração.'
    pg_password="$(openssl rand -hex 24)"
    session_secret="$(openssl rand -hex 48)"
    # noclobber also prevents replacing a file created during this operation.
    (
      set -o noclobber
      while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
          DOMAIN=*) printf 'DOMAIN=%s\n' "$domain" ;;
          APP_URL=*) printf 'APP_URL=https://%s\n' "$domain" ;;
          POSTGRES_PASSWORD=*) printf 'POSTGRES_PASSWORD=%s\n' "$pg_password" ;;
          DATABASE_URL=*) printf 'DATABASE_URL=postgresql://edson:%s@db:5432/edson\n' "$pg_password" ;;
          SESSION_SECRET=*) printf 'SESSION_SECRET=%s\n' "$session_secret" ;;
          # Existing production S3 credentials must be copied from the source.
          # Do not point a production deployment at localhost's dev emulator.
          S3_ENDPOINT=*|S3_PUBLIC_ENDPOINT=*) printf '%s=\n' "${line%%=*}" ;;
          *) printf '%s\n' "$line" ;;
        esac
      done < .env.example > .env
    )
    chmod 600 .env
    printf '%s\n' 'Configuração privada criada. Configure em .env as integrações S3, e-mail e buscas que desejar habilitar.'
    printf '%s\n' 'O banco não foi iniciado e o portal ainda não foi publicado.'
    ;;
  set-domain)
    domain="${2:-}"
    validate_domain "$domain"
    [ -f .env ] && [ ! -L .env ] || die 'A configuração .env precisa existir como arquivo regular.'
    for field in DOMAIN APP_URL; do
      [ "$(awk -F= -v name="$field" '$1 == name { n++ } END { print n+0 }' .env)" = 1 ] || die 'Confira os campos DOMAIN e APP_URL em .env; configuração não alterada.'
    done
    if [ "$(sed -n 's/^DOMAIN=//p' .env)" = "$domain" ] && [ "$(sed -n 's/^APP_URL=//p' .env)" = "https://$domain" ]; then
      printf '%s\n' 'O domínio já está configurado; segredos, contas e banco foram mantidos.'
      exit 0
    fi
    state_dir
    env_backup=".cache/hostinger/env-before-domain-$(date -u +%Y%m%dT%H%M%SZ)-$$"
    cp -p .env "$env_backup"
    chmod 600 "$env_backup"
    env_temporary="$(mktemp "$PWD/.env.hostinger-XXXXXX")"
    trap 'rm -f -- "$env_temporary"' EXIT
    while IFS= read -r line || [ -n "$line" ]; do
      case "$line" in
        DOMAIN=*) printf 'DOMAIN=%s\n' "$domain" ;;
        APP_URL=*) printf 'APP_URL=https://%s\n' "$domain" ;;
        *) printf '%s\n' "$line" ;;
      esac
    done < .env > "$env_temporary"
    chmod 600 "$env_temporary"
    mv -f -- "$env_temporary" .env
    printf '%s\n' "Domínio configurado: https://$domain. Cópia privada da configuração anterior salva."
    printf '%s\n' 'Execute build e start para aplicar a mudança na aplicação e no certificado.'
    ;;
  build)
    configured
    compose build web
    ;;
  init-new)
    configured
    compose up -d --wait db
    state_dir
    identity="$(db_identity)"
    if [ -s .cache/hostinger/new-db ]; then
      ready_database
      printf '%s\n' 'O banco novo já está preparado; os dados e as contas existentes foram mantidos.'
      exit 0
    fi
    # A failed initialization can be resumed only on the same volume that this
    # command recorded while it was empty. Never adopt an arbitrary populated DB.
    if [ -s .cache/hostinger/initializing-db ]; then
      [ "$(cat .cache/hostinger/initializing-db)" = "$identity" ] || die 'O volume mudou durante a inicialização; operação bloqueada.'
    else
      empty_database || die 'O banco já contém dados e não foi iniciado por este instalador; nada foi substituído.'
      printf '%s\n' "$identity" > .cache/hostinger/initializing-db
    fi
    compose run --rm --no-deps migrate
    compose run --rm --no-deps migrate npm run db:seed
    check_schema
    printf '%s\n' "$identity" > .cache/hostinger/new-db
    rm .cache/hostinger/initializing-db
    printf '%s\n' 'Banco novo preparado com os conteúdos iniciais do projeto. Dados do Render não foram recuperados.'
    ;;
  admin)
    configured
    ready_database
    if [ "$(sql "SELECT count(*) FROM \"User\" WHERE role='ADMIN'")" != 0 ]; then
      printf '%s\n' 'Já existe administrador; nenhuma senha ou conta foi alterada.'
      exit 0
    fi
    [ -r /dev/tty ] || die 'Abra este comando em um terminal interativo para cadastrar o administrador.'
    IFS= read -r -p 'E-mail para entrar como administrador: ' admin_email < /dev/tty
    IFS= read -r -s -p 'Crie a senha do administrador (mínimo 12 caracteres, máximo 72 bytes): ' admin_password < /dev/tty
    printf '\n' > /dev/tty
    IFS= read -r -s -p 'Repita a senha: ' admin_confirmation < /dev/tty
    printf '\n' > /dev/tty
    [ "$admin_password" = "$admin_confirmation" ] || die 'As senhas não conferem; nenhum administrador foi criado.'
    [ "${#admin_password}" -ge 12 ] && [ "$(printf '%s' "$admin_password" | wc -c)" -le 72 ] || die 'Use pelo menos 12 caracteres e no máximo 72 bytes.'
    [[ "$admin_password" != *[[:space:]] ]] || die 'A senha não deve terminar com espaços.'
    state_dir
    admin_password_file="$(mktemp "$PWD/.cache/hostinger/admin-password-XXXXXX")"
    trap 'rm -f -- "$admin_password_file"' EXIT
    printf '%s\n' "$admin_password" > "$admin_password_file"
    unset admin_password admin_confirmation
    chown 1000:1000 "$admin_password_file"
    chmod 400 "$admin_password_file"
    compose run --rm --no-deps \
      -e "ADMIN_EMAIL=$admin_email" -e ADMIN_NAME=Edson \
      -e ADMIN_PASSWORD_FILE=/run/admin-password \
      -v "$admin_password_file:/run/admin-password:ro" \
      migrate npm run admin:create
    ;;
  restore)
    configured
    dump="${2:-}"
    [ -f "$dump" ] && [ -r "$dump" ] || die 'Informe um backup PostgreSQL custom (-Fc) legível.'
    [ -s "$dump.sha256" ] || die 'Falta o arquivo de checksum: BACKUP.dump.sha256'
    # Hash the selected archive itself: do not trust a manifest's filename to
    # choose what is checked. Credentials or unrelated files are never read.
    expected_checksum="$(awk 'NR == 1 { print $1 }' "$dump.sha256")"
    [[ "$expected_checksum" =~ ^[a-fA-F0-9]{64}$ ]] || die 'Checksum SHA-256 inválido.'
    actual_checksum="$(sha256sum < "$dump")"
    [ "${actual_checksum%% *}" = "${expected_checksum,,}" ] || die 'O checksum do backup não confere; restauração recusada.'
    compose up -d --wait db
    # Read the archive before performing any restore. Never use --clean.
    toc="$(compose exec -T db pg_restore --list < "$dump")"
    for table in User Content _prisma_migrations; do
      printf '%s\n' "$toc" | awk -v name="$table" '
        $4 == "TABLE" && $5 == "public" && $6 == name { found = 1 }
        END { exit !found }
      ' || die 'O arquivo não contém as tabelas esperadas do EDSON OFICINA; restauração recusada.'
    done
    empty_database ||
      die 'O banco de destino já contém objetos. Restauração recusada; nenhum objeto foi apagado.'
    compose exec -T db pg_restore --exit-on-error --single-transaction --no-owner --no-privileges -U edson -d edson < "$dump"
    check_schema
    state_dir
    db_identity > .cache/hostinger/restored-db
    printf '%s\n' 'Backup restaurado. Confira as contagens com o relatório antes de iniciar o portal.'
    sql 'SELECT '\''User'\'', count(*) FROM "User" UNION ALL SELECT '\''Content'\'', count(*) FROM "Content"'
    ;;
  start)
    configured
    [ -s .cache/hostinger/restored-db ] || [ -s .cache/hostinger/new-db ] || die 'Prepare o banco com restore BACKUP.dump ou init-new antes de publicar.'
    compose up -d --wait db
    ready_database
    compose up -d --wait web worker proxy
    printf '%s\n' 'Contêineres iniciados. Confira HTTPS, aulas, login e as integrações configuradas.'
    ;;
  status)
    configured
    compose ps
    ;;
  backup)
    configured
    backup_dir="${BACKUP_DIR:-./backups}"
    mkdir -p "$backup_dir"
    chmod 700 "$backup_dir"
    backup_name="edson-hostinger-$(date -u +%Y%m%dT%H%M%SZ)-$$.dump"
    backup_file="$backup_dir/$backup_name"
    compose exec -T db pg_dump -Fc --no-owner --no-acl -U edson -d edson > "$backup_file.partial"
    compose exec -T db pg_restore --list < "$backup_file.partial" >/dev/null
    mv "$backup_file.partial" "$backup_file"
    (cd "$backup_dir" && sha256sum "$backup_name" > "$backup_name.sha256")
    printf '%s\n' 'Backup e checksum criados. Copie ambos para armazenamento externo protegido.'
    ;;
  help|--help|-h)
    printf '%s\n' \
      'Uso: bash scripts/hostinger.sh prepare DOMINIO | set-domain DOMINIO | build | init-new | admin | restore BACKUP.dump | start | status | backup' \
      'init-new cria uma instalação independente; restore recupera um backup. Bancos existentes e .env não são substituídos.'
    ;;
  *) die 'Comando desconhecido. Consulte: bash scripts/hostinger.sh help' ;;
esac
