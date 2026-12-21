# EDSON OFICINA — instruções do projeto

Responda em português brasileiro. Este repositório contém o código do portal inteiro e do OperaFrota. Trabalhe no checkout e na branch da sessão; preserve alterações existentes e entregue a correção com as verificações pertinentes.

Leia também [AGENTS.md](AGENTS.md), [README.md](README.md) e, para conectar a conta ou preparar a sessão, [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md). As instruções aqui são orientação do projeto, não uma concessão de credenciais da VPS.

## Acesso ao site publicado

O portal está em `https://edson-oficina.tech/` e o OperaFrota em `https://edson-oficina.tech/operafrota/`. Para a navegação administrativa autorizada, siga [docs/ACESSO_SITE_AGENTES.md](docs/ACESSO_SITE_AGENTES.md). O cliente `python3 scripts/site-access.py login --system both` usa as variáveis privadas `EDSON_PORTAL_EMAIL`, `EDSON_PORTAL_PASSWORD`, `OPERAFROTA_EMAIL` e `OPERAFROTA_PASSWORD`; não peça esses valores em mensagens. Confira o sucesso do comando antes de carregar os arquivos de sessão privados no Playwright. Não imprima nem envie os cookies ou as senhas. A conexão GitHub não autentica os painéis; liberação de rede e credenciais precisam estar configuradas no ambiente da sessão.

## Mapa do código

| Área | Local |
| --- | --- |
| Páginas, rotas e APIs do portal | `src/app/` |
| Componentes compartilhados | `src/components/` |
| Regras, autenticação, serviços e integrações | `src/lib/` |
| Academy, aulas, avaliações e progresso | `src/app/academy/`, `src/lib/academy/` |
| Materiais editoriais protegidos da Academy | `academy-materials/` |
| Esquema e migrations PostgreSQL do portal | `prisma/` |
| Testes do portal | `tests/` e configuração Playwright na raiz |
| Aplicação Django OperaFrota | `integrations/operafrota/project/` |
| Login corporativo, confirmação e permissões do OperaFrota | `integrations/operafrota/corporate_access/` |
| Configuração de produção do OperaFrota | `integrations/operafrota/edson_config/` |
| Testes isolados do OperaFrota | `integrations/operafrota/functional_tests/`, `integrations/operafrota/integration_tests/` |
| Publicação, worker, armazenamento e operação | `scripts/`, `compose*.yaml`, `Caddyfile*` |

## Preparação e validação

O portal exige **Node.js 24** e usa o `package-lock.json`. Nas imagens do Claude na nuvem, o Node padrão pode ser 22; use `PATH=/opt/node24/bin:$PATH` no mesmo comando dos comandos npm quando necessário. Antes de alterar Next.js, leia a documentação correspondente em `node_modules/next/dist/docs/`, conforme `AGENTS.md`.

Para instalar as dependências do código em uma sessão de desenvolvimento:

```bash
bash scripts/claude-web-setup.sh
```

Esse preparador instala npm/Python e gera o cliente Prisma. Não inicia serviços, não aplica migrations e não cria ou altera `.env`. Para conferir apenas os pré-requisitos, use `bash scripts/claude-web-setup.sh --check`.

Para uma correção em somente uma aplicação, use `bash scripts/claude-web-setup.sh portal` ou `bash scripts/claude-web-setup.sh operafrota`; isso evita reinstalar as dependências da outra aplicação. Se o ambiente já estiver preparado, prossiga com as verificações pertinentes.

Portal, escolhendo as verificações de acordo com a alteração:

```bash
PATH=/opt/node24/bin:$PATH npm run typecheck
PATH=/opt/node24/bin:$PATH npm run lint
```

Execute os testes pertinentes de `tests/` com `npx tsx --test` e, quando a mudança exigir, o build e os fluxos completos descritos no README. `npm test` inclui `tests/flows.test.ts`, que exige PostgreSQL, web, worker, FFmpeg e armazenamento local de teste ativos. Os testes PostgreSQL adicionais usam `AUTOMOTIVE_TEST_DATABASE_URL`, `COUNTER_TEST_DATABASE_URL` e `VEHICLE_EVALUATION_TEST_DATABASE_URL`; não substitua essas URLs por bancos de produção. Se um teste for pulado ou depender de um serviço ausente, informe isso no resultado.

OperaFrota, sem banco corporativo ou SMTP reais, na raiz do repositório:

```bash
PYTHONPATH=integrations/operafrota/project:integrations/operafrota DJANGO_SETTINGS_MODULE=functional_tests.settings .cache/operafrota/venv/bin/python -m django test functional_tests --noinput
PYTHONPATH=integrations/operafrota DJANGO_SETTINGS_MODULE=integration_tests.settings .cache/operafrota/venv/bin/python -m django test integration_tests --noinput
```

Os requirements compatíveis com a integração são `integrations/operafrota/requirements.txt`. A pasta `project/` mantém arquivos recebidos do aplicativo original; não use seu requirements antigo no lugar do requirements da integração.

## Regras que precisam ser preservadas

- Portal e OperaFrota são aplicações diferentes no mesmo domínio. O portal usa PostgreSQL/Prisma; o OperaFrota usa seu SQLite privado, sob `/operafrota/`. Preserve esse prefixo e o isolamento das sessões.
- Para alterações apenas no OperaFrota, concentre a implementação na integração; o portal não precisa ser redesenhado.
- Preserve confirmação do e-mail `@localiza.com`, autorização no servidor, carteiras de cada usuário, proteção do administrador e auditoria. O perfil `ADMINISTRADOR` do aplicativo não equivale automaticamente ao superusuário Django.
- No OperaFrota, os filtros seguem Região → Técnico → Fornecedor, com Segmento restringindo a combinação. Listas, indicadores e CSV devem respeitar a carteira autorizada.
- O NPS do painel usa o ano vigente, período selecionado e uma linha por CNPJ, com respostas somadas e cálculo ponderado. Consulte o README da integração para as demais regras de placas e produtividade.
- Materiais da Academy dependem de autorização, integridade e regras de acesso. Preserve originais, gabaritos privados, progresso individual e exigências de conclusão.
- Use dados sintéticos para reproduzir erros e testes. `.env`, bancos reais, backups e arquivos privados de `.cache/hostinger/` não fazem parte do código para enviar a serviços externos ou ao Git.

## Entrega e publicação

Entregue uma branch com a correção e um pull request, explicando o comportamento final e o que foi validado. Não sobrescreva trabalho de outra sessão nem use force push para conciliar branches.

O site público é `https://edson-oficina.tech`; o checkout de produção fica em `/opt/edson-oficina` na VPS. Uma sessão do Claude na web trabalha em outra máquina. Push e pull request não publicam automaticamente nessa VPS. Os comandos de publicação estão em [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md); execute-os na VPS quando o usuário solicitar a publicação, usando os scripts existentes e preservando os dados.
