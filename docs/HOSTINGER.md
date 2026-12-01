# Migração do EDSON OFICINA para Hostinger

Destino solicitado: VPS KVM 1, Docker, Ubuntu, Campinas. O titular definiu
**https://edson-oficina.tech** como endereço do site e confirmou o registro na
Hostinger. O IP da VPS informado no painel é **189.24.33.119**. O apontamento DNS
ainda não foi verificado externamente; as consultas do ambiente não responderam.
Não é necessário transferir o registro de um domínio
para apontar seu DNS à VPS. O subdomínio `onrender.com` pertence ao Render e não
pode ser transferido.

## Instalação escolhida

O titular escolheu concluir na Hostinger **sem reativar o Render**. O instalador
cria um PostgreSQL novo e independente, aplica as migrations e cadastra os
conteúdos iniciais do código. PDFs, imagens, catálogos e aulas versionados no
projeto acompanham a instalação. Usuários, senhas, matrículas, progresso,
contadores e conteúdos que existam apenas no banco suspenso do Render não são
recuperados. Uploads de um bucket externo também não estão no Git.

O banco anterior não é modificado por esses comandos. Não é necessário
reativá-lo nem contratar outro plano no Render para executar a instalação nova.

O titular executou o instalador na VPS e mostrou banco, web e worker saudáveis,
administrador criado e a aplicação respondendo localmente. O certificado falhou
porque o domínio anterior `.com.br` retornava NXDOMAIN. O domínio `.tech` foi
registrado depois; sua troca na VPS, DNS e emissão de HTTPS ainda precisam ser
concluídos. Não há conexão administrativa direta com o console do titular.

## Instalar pelo console da VPS

Abra o Console web da VPS Hostinger como root. Baixe o instalador do repositório
do titular e execute-o, preferencialmente fixando o URL no commit revisado:

```bash
curl -fsSL https://raw.githubusercontent.com/edsonsoaresaragao-cloud/Edson/main/scripts/install-hostinger.sh -o /tmp/instalar-edson.sh
bash /tmp/instalar-edson.sh edson-oficina.tech
```

O instalador baixa/atualiza o código em `/opt/edson-oficina`, conserva `.env`,
constrói a imagem, prepara o banco novo e pede e-mail e senha do administrador
**no terminal da VPS**. A senha fica oculta durante a digitação e é transmitida
ao contêiner por um arquivo privado temporário, apagado ao terminar. Nenhum
administrador existente tem sua senha alterada. O comando pode ser retomado
se uma execução parar; volumes ou configurações existentes não são apagados.

Depois inicia web, worker e Caddy, verifica a aplicação local e tenta conferir
HTTPS. DNS ou emissão de certificado pendentes são informados sem recriar o
banco. Não são solicitadas nem usadas credenciais do Render.

## Aplicar o domínio registrado à instalação existente

Na zona DNS do domínio `edson-oficina.tech`, ajuste o registro A de nome `@` para
`189.24.33.119`. Edite o registro existente em vez de adicionar outro destino
para o mesmo nome. Confira possíveis AAAA e preserve os registros de e-mail.

No console da VPS, a instalação existente pode receber o domínio sem recriar
banco, usuário ou senha:

```bash
cd /opt/edson-oficina
git pull --ff-only origin main
bash scripts/hostinger.sh set-domain edson-oficina.tech
bash scripts/hostinger.sh build
bash scripts/hostinger.sh start
```

`set-domain` troca somente `DOMAIN` e `APP_URL` e guarda uma cópia privada da
configuração anterior em `.cache/hostinger/`. Chaves de integrações e senhas
permanecem iguais. Não chama migrations, seed ou criação de administrador.
O build atualiza as URLs presentes em páginas estáticas; `start` recria os
serviços necessários e deixa o Caddy solicitar o certificado para o novo domínio.

## Configuração e execução por etapas

`compose.hostinger.yaml` complementa `compose.prod.yaml`, usa o projeto separado
`edson-hostinger`, PostgreSQL 18 e um volume novo montado em `/var/lib/postgresql`,
conforme a imagem oficial 18. Não reutiliza o volume PostgreSQL 17 da configuração
genérica. O processamento fica limitado a 0,75 vCPU para caber no KVM 1; as
reservas máximas de memória precisam ser acompanhadas durante vídeos grandes.
O cache de imagens do servidor standalone tem diretório temporário gravável.
Banco e worker não são expostos por portas públicas.

Com acesso autorizado à VPS, clone a branch principal em `/opt/edson-oficina` e
execute no diretório do projeto:

```bash
bash scripts/hostinger.sh prepare edson-oficina.tech
bash scripts/hostinger.sh build
bash scripts/hostinger.sh init-new
bash scripts/hostinger.sh admin
```

`prepare` cria `.env` com permissão 600 e segredos aleatórios locais, sem exibi-los,
e recusa sobrescrever uma configuração existente. Configure nesse arquivo as
integrações que quiser habilitar: S3, YouTube, SMTP e chaves das buscas/IA. Se
reutilizar um bucket de produção, preserve seus objetos e credenciais. Esses
serviços não são presumidos como habilitados pelo simples funcionamento do site.

Não copie para a nova `DATABASE_URL` o hostname interno do Render. O Compose usa
`db:5432`, com a senha local. Um novo `SESSION_SECRET` exige novo login, preservando
as senhas e as contas quando restauradas de um backup. Não compartilhe arquivos `.env`, dumps ou
credenciais no Git, nos argumentos de comandos ou em mensagens do chat.

## Restauração opcional de um backup existente

Este caminho substitui `init-new` quando houver um backup real e o destino estiver
vazio. Não é uma etapa obrigatória da instalação escolhida. Use um dump criado
por **pg_dump 18**, formato custom `-Fc`, sem owner e ACL. Gere um checksum no
diretório do dump, usando somente o nome do arquivo:

```bash
sha256sum edson-render.dump > edson-render.dump.sha256
```

Copie dump e checksum por canal privado. Compare as contagens de usuários,
conteúdos, cursos, matrículas, progresso e contadores, além dos objetos S3.

```bash
bash scripts/hostinger.sh restore /CAMINHO-PRIVADO/edson-render.dump
```

O comando confere checksum e formato, recusa um destino não vazio e restaura em
uma transação. Não executa `DROP`, `--clean`, seed ou criação de administrador.
Registra a identidade do volume restaurado para impedir a publicação posterior
de um banco diferente. As migrations do projeto são aplicadas depois da cópia.

## DNS e publicação

Depois de conferir a restauração e as integrações, aponte o domínio para o IP
da VPS, valide o DNS e libere as portas 80/443 para HTTP e HTTPS. Mantenha SSH
restrito aos acessos administrativos autorizados. O proxy Caddy emite o certificado.

O apontamento planejado para o domínio principal é um registro **A**, nome
**@**, destino **189.24.33.119**. Confira os registros atuais e possíveis AAAA
antes da troca. Preserve os registros de e-mail e só altere o tráfego após
preparar e validar a nova instalação. Na configuração privada, os valores são
`DOMAIN=edson-oficina.tech` e `APP_URL=https://edson-oficina.tech`.

```bash
bash scripts/hostinger.sh start
bash scripts/hostinger.sh status
```

Confira HTTPS e `/api/health`; login do administrador; administração;
listagem e visualização das aulas/PDFs; matrículas e progresso;
contador; upload/download S3; fila do worker; e-mail e buscas configuradas.
Mantenha uma cópia externa recuperável dos dados da nova instalação. Se houver
erro, trate o destino sem apagar volumes ou executar rollback de migrations
automaticamente.

## Habilitar a pesquisa externa

A instalação nova não inclui credenciais de serviços externos. A mensagem
“Pesquisa externa ainda não configurada” indica que nenhuma fonte técnica está
habilitada. As referências locais do portal continuam disponíveis nas pesquisas
reconhecidas, sem serem apresentadas como anúncios ou resultados da internet.

Com uma chave já obtida no provedor, execute no console da VPS:

```bash
bash scripts/configure-search.sh brave
```

Cole a chave somente quando o terminal pedir; ela não é exibida. O comando grava
`AUTOMOTIVE_BRAVE_API_KEY` no `.env` privado, preserva as outras configurações,
guarda uma cópia privada anterior e recria apenas web e worker para carregar o
novo ambiente. A mesma chave é usada na busca técnica e de páginas de produtos.
Seu plano precisa permitir os endpoints web e imagens. O comando não contrata
planos nem inclui créditos: confirme as condições na sua conta do provedor.

Outras integrações usam o mesmo comando com `serpapi` (ofertas), `youtube`
(vídeos) ou `openai` (síntese). A chave OpenAI sozinha não habilita busca na web;
a síntese exige fontes externas retornadas pela pesquisa. Não cole chaves em
mensagens, capturas de tela ou comandos compartilhados.

Para contas novas, não siga o antigo passo a passo de criar Google Custom Search
JSON API: o Google encerrou o acesso a novos clientes, e a documentação atual
prevê a descontinuação para os existentes em 01/01/2027. Referência:
<https://developers.google.com/custom-search/v1/overview>.

## Backup da VPS

```bash
bash scripts/hostinger.sh backup
```

O comando produz um dump custom e checksum em `backups/`. Agende-o e mantenha
uma cópia criptografada fora da VPS, mais backup independente dos objetos S3.
Teste restauração em outra instância isolada. Volumes Docker e snapshots na
mesma conta não substituem uma cópia externa.

## Validação da preparação

Em 30/11/2026, a sintaxe Bash, a composição YAML e as proteções do instalador
foram verificadas localmente. Um PostgreSQL 18 isolado recebeu um dump sintético,
preservou suas contagens e produziu um backup que foi restaurado em um segundo
banco de teste. Foram recusados domínio incompleto, sobrescrita de `.env`,
checksum incorreto, arquivo inválido, backup de outra aplicação, restauração
em banco ocupado e início após troca da identidade do volume. Os recursos de
teste foram removidos; nenhum dado do Render ou da VPS participou desse teste.
O build e a validação funcional no destino continuam pendentes de acesso real.

O fluxo de banco novo também foi exercitado com PostgreSQL 18 real e um
contêiner de aplicação de teste para migrations, seed e criação de administrador.
Foi conferida a retomada após falha, recusa de banco alheio, preservação de contas
na repetição, senha oculta no terminal, montagem do segredo com modo 400 para
UID 1000 e remoção do arquivo após o cadastro. Esse teste de orquestração não
substitui o build da aplicação e a validação de DNS/HTTPS no servidor de destino.
