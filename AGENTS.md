<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

## Portal e OperaFrota publicados

Este checkout contém os dois sistemas: portal Next.js em `src/` e OperaFrota Django em `integrations/operafrota/`. O mapa do código e os comandos de preparação/teste estão em [CLAUDE.md](CLAUDE.md).

Os endereços são `https://edson-oficina.tech/` e `https://edson-oficina.tech/operafrota/`. Para navegar nas áreas administrativas com contas autorizadas, siga [docs/ACESSO_SITE_AGENTES.md](docs/ACESSO_SITE_AGENTES.md). O cliente `python3 scripts/site-access.py login --system both` utiliza os quatro valores privados configurados no ambiente, verifica o acesso administrativo e grava sessões privadas compatíveis com Playwright em `.cache/site-access/`.

Credenciais e cookies não devem ser impressos, colocados em mensagens ou versionados. GitHub, liberação de rede e login no site são acessos independentes. Execute as suítes de criação/exclusão apenas com dados sintéticos nos ambientes de teste; a navegação autorizada no site publicado serve para as verificações e alterações específicas solicitadas pelo usuário.
