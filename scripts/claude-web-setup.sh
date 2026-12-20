#!/usr/bin/env bash
# Prepares a development checkout; never connects to the production databases.
set -euo pipefail
cd "$(dirname "$0")/.."

die() { printf '%s\n' "$*" >&2; exit 1; }
mode="${1:-all}"
case "$mode" in
  all|portal|operafrota|--check) ;;
  *) die 'Uso: bash scripts/claude-web-setup.sh [all|portal|operafrota|--check]' ;;
esac

# Claude cloud images provide Node 24 alongside the default Node runtime.
if [ -x /opt/node24/bin/node ]; then
  export PATH="/opt/node24/bin:$PATH"
fi
if [ "$mode" != 'operafrota' ]; then
  command -v node >/dev/null || die 'Node.js 24 não encontrado.'
  command -v npm >/dev/null || die 'npm não encontrado.'
  node -e 'if (Number(process.versions.node.split(".")[0]) !== 24) process.exit(1)' ||
    die 'Selecione Node.js 24 antes de preparar o portal.'
fi
if [ "$mode" != 'portal' ]; then
  command -v python3 >/dev/null || die 'Python 3 não encontrado.'
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' ||
    die 'O OperaFrota exige Python 3.10 ou posterior.'
fi

if [ "$mode" = '--check' ]; then
  printf '%s\n' 'Pré-requisitos disponíveis: Node.js 24, npm e Python compatível.'
  exit 0
fi

# Prevent the development bootstrap from reinstalling a known production checkout.
[ "$PWD" != '/opt/edson-oficina' ] || die 'Use este preparador no checkout de desenvolvimento do Claude.'
for marker in operafrota.env operafrota.enabled restored-db new-db; do
  [ ! -e ".cache/hostinger/$marker" ] ||
    die 'Configuração de produção detectada. Prepare uma cópia de desenvolvimento.'
done

if [ "$mode" != 'operafrota' ]; then
  npm ci --no-fund --no-audit
  # Prisma generate needs a URL to load prisma.config.ts; generation does not
  # connect to it. This development-only value overrides any inherited URL.
  DATABASE_URL='postgresql://claude_dev:development_only@127.0.0.1:5432/edson_claude_dev' npm run db:generate
fi
if [ "$mode" != 'portal' ]; then
  python3 -m venv .cache/operafrota/venv
  .cache/operafrota/venv/bin/python -m pip install --disable-pip-version-check \
    -r integrations/operafrota/requirements.txt
fi
printf '%s\n' 'Dependências preparadas. Os comandos de teste estão em CLAUDE.md.'
printf '%s\n' 'Na nuvem Claude, use PATH=/opt/node24/bin:$PATH no mesmo comando dos próximos comandos npm.'
