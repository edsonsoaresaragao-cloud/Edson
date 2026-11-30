# Migração do EDSON OFICINA para Hostinger

Destino solicitado: VPS KVM 1, Docker, Ubuntu, Campinas. O titular definiu
**https://edson-oficina.com.br** como endereço do site. O IP da VPS informado no
painel Hostinger é **189.24.33.119**. A propriedade/registro e o apontamento DNS
do domínio ainda não foram verificados; as consultas públicas e o resolvedor do
ambiente não responderam. Não é necessário transferir o registro de um domínio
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

Esta configuração **não comprova implantação no servidor**. O acesso SSH à VPS
foi recusado no ambiente de execução e a liberação de rede não foi aprovada.
Não há conexão ativa com o console web do titular.

## Instalar pelo console da VPS

Abra o Console web da VPS Hostinger como root. Baixe o instalador do repositório
do titular e execute-o, preferencialmente fixando o URL no commit revisado:

```bash
curl -fsSL https://raw.githubusercontent.com/edsonsoaresaragao-cloud/Edson/main/scripts/install-hostinger.sh -o /tmp/instalar-edson.sh
bash /tmp/instalar-edson.sh edson-oficina.com.br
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
bash scripts/hostinger.sh prepare edson-oficina.com.br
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
`DOMAIN=edson-oficina.com.br` e `APP_URL=https://edson-oficina.com.br`.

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
