# Claude Code na web para o site completo

O repositório [edsonsoaresaragao-cloud/Edson](https://github.com/edsonsoaresaragao-cloud/Edson) contém o portal, Academy, APIs, integrações e OperaFrota. A conexão será feita com esse repositório na sua conta Claude. Este guia e o [CLAUDE.md](../CLAUDE.md) já preparam o projeto para o trabalho do assistente.

[Abrir o projeto no Claude Code](https://claude.ai/code?repositories=edsonsoaresaragao-cloud%2FEdson&prompt=Leia%20CLAUDE.md%20e%20prepare%20o%20projeto%20completo%2C%20incluindo%20o%20OperaFrota.) deixa o repositório e o pedido inicial preenchidos. Faça a conexão abaixo se ainda não estiver autorizada.

## Conectar a sua conta

1. Entre em [claude.ai/code](https://claude.ai/code) com a conta que tem Claude Code habilitado.
2. Use a opção de conectar o GitHub e autorize na sua própria conta GitHub.
3. Na instalação do aplicativo GitHub do Claude, selecione **Only select repositories** e o repositório **Edson**, da conta **edsonsoaresaragao-cloud**.
4. De volta ao Claude Code, escolha **edsonsoaresaragao-cloud/Edson** e a branch **main** para iniciar uma tarefa com o código atualizado.

Essa autorização concede acesso ao código completo desse repositório. Ela não concede SSH, painel Hostinger ou acesso ao banco de produção. A confirmação no GitHub precisa ser feita por você; um arquivo no repositório não instala o aplicativo na sua conta.

Para o Claude e o Codex entrarem também nos **painéis administrativos do site e do OperaFrota**, siga [Acesso aos dois sistemas publicados](ACESSO_SITE_AGENTES.md). Esse guia inclui a liberação do domínio, os nomes dos segredos e um cliente de login com sessões privadas para o navegador.

## Primeiro pedido para o Claude

Cole na tarefa do Claude Code:

> Este é o código completo do meu site Edson Oficina e do OperaFrota. Leia CLAUDE.md e AGENTS.md. Confira os pré-requisitos com `bash scripts/claude-web-setup.sh --check` e prepare as dependências com `bash scripts/claude-web-setup.sh` se necessário. Trabalhe em uma branch da sessão, faça a correção que eu solicitar, execute as verificações pertinentes e entregue um pull request com o resultado. Use os bancos sintéticos dos testes para reproduzir problemas. Comece me mostrando onde ficam o portal e o OperaFrota.

Depois desse pedido, descreva a correção ou anexe a captura da página correspondente. Não é necessário enviar a pasta inteira novamente: o Claude lê os arquivos pelo GitHub autorizado.

## Ambiente de desenvolvimento

O preparador seleciona o Node 24 disponível na imagem Claude, instala o lockfile npm, gera o cliente Prisma e prepara o Python da integração. Não escreve `.env`, não aplica migrations e não inicia serviços. Caso você use outra imagem, disponibilize Node 24, npm e Python 3.10+ antes de executar o script.

Para preparar somente a aplicação que será corrigida, use `bash scripts/claude-web-setup.sh portal` ou `bash scripts/claude-web-setup.sh operafrota`. O modo padrão prepara as duas. Se as dependências já estiverem instaladas, execute diretamente as verificações pertinentes.

A instalação precisa de acesso a `registry.npmjs.org`, `pypi.org`, `files.pythonhosted.org` e, para a geração Prisma, `binaries.prisma.sh`. O modo de rede limitado do Claude normalmente permite esses serviços. Se houver um bloqueio, confira o domínio indicado pelo erro na configuração de rede do ambiente. Mantenha TLS e os checksums ativos; um HTTP 403 ao baixar o motor Prisma impede essa etapa até o acesso ser resolvido.

Os testes Django usam SQLite descartável e e-mail em memória. Para trabalhar no portal com páginas dependentes de banco, peça ao Claude que prepare PostgreSQL e armazenamento **locais de desenvolvimento**, conforme o [README](../README.md) e a [configuração de CI](../.github/workflows/ci.yml). O site público não é destino dos testes funcionais. Quando faltarem serviços, o Claude deve indicar quais verificações ainda não executou.

`CLAUDE.md` é contexto para o assistente, não um mecanismo de permissões de sistema. A proteção dos dados reais vem de usar um checkout de desenvolvimento sem credenciais e bancos da VPS.

## Trazer uma correção para o site

O Claude entrega a branch/PR no GitHub. Revise a alteração e faça o merge na `main`. Depois, no **Console da Hostinger**, publique a parte que mudou.

Somente OperaFrota:

```bash
cd /opt/edson-oficina &&
git pull --ff-only origin main &&
bash scripts/operafrota.sh start
```

Portal/Academy/APIs do portal:

```bash
cd /opt/edson-oficina &&
git pull --ff-only origin main &&
bash scripts/hostinger.sh build &&
bash scripts/hostinger.sh start
```

Se a correção envolver as duas aplicações, execute também `bash scripts/operafrota.sh start` depois da publicação do portal. O OperaFrota usa a fonte versionada em `integrations/operafrota/project/`; não edite a cópia gerada dentro de `.cache/hostinger/` como solução permanente.

Esses comandos atualizam a instalação existente com os scripts do projeto. A conexão do GitHub com o Claude não publica sozinha na VPS.

## Se o repositório não aparecer

Confira se você conectou a conta GitHub correta e se a instalação do aplicativo Claude inclui `Edson`. Em contas de organização, a instalação pode depender do administrador. Reabra o seletor de repositórios após salvar a autorização. A disponibilidade do Claude Code na web depende da sua conta/plano.

Referências oficiais: [conexão e primeira sessão](https://code.claude.com/docs/en/web-quickstart), [ambiente na nuvem](https://code.claude.com/docs/en/cloud-environments), [instruções CLAUDE.md](https://code.claude.com/docs/en/memory).
