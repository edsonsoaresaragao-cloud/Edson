# Migração do EDSON OFICINA para Hostinger

Destino solicitado: VPS KVM 1, Docker, Ubuntu, Campinas. O titular definiu
**https://edson-oficina.com.br** como endereço do site. O IP da VPS informado no
painel Hostinger é **189.24.33.119**. A propriedade/registro e o apontamento DNS
do domínio ainda não foram verificados; as consultas públicas e o resolvedor do
ambiente não responderam. Não é necessário transferir o registro de um domínio
para apontar seu DNS à VPS. O subdomínio `onrender.com` pertence ao Render e não
pode ser transferido.

## Estado da migração

Em 30/11/2026, o banco Render `edson-oficina-db` está suspenso por cobrança,
com PostgreSQL **18** e expiração registrada em 24/11. O titular solicitou
preservação dos dados e informou não possuir backup. O banco deve ser recuperado
no provedor antes da exportação; criar outro banco e executar seed não recupera
usuários, matrículas, progresso ou acessos.

A documentação atual do Render informa uma janela de 14 dias após a expiração
para trocar o plano; depois disso o banco e seus dados são excluídos. Para a
expiração registrada, a previsão dessa janela é **08/12/2026**. Confira o prazo
no painel do banco e priorize a recuperação. Referência:
<https://render.com/docs/free#30-day-limit>.

Esta configuração **não comprova implantação no servidor**. O acesso SSH à VPS
foi recusado no ambiente de execução e a liberação de rede não foi aprovada.
Não há conexão ativa com o console web do titular.

## Configuração preparada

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
```

`prepare` cria `.env` com permissão 600 e segredos aleatórios locais, sem exibi-los,
e recusa sobrescrever uma configuração existente. Copie as integrações da origem
para esse arquivo por canal seguro: S3, YouTube, SMTP e chaves das buscas/IA que
estiverem habilitadas. Preserve o bucket de produção e seus objetos ou execute
uma migração independente de todos os objetos e suas chaves. Os PDFs e imagens
versionados acompanham o código; uploads em S3 não estão no Git nem no dump SQL.

Não copie para a nova `DATABASE_URL` o hostname interno do Render. O Compose usa
`db:5432`, com a senha local. Um novo `SESSION_SECRET` exige novo login, preservando
as senhas e as contas restauradas. Não compartilhe arquivos `.env`, dumps ou
credenciais no Git, nos argumentos de comandos ou em mensagens do chat.

## Recuperar e exportar a origem

1. Reative o banco existente pelo fluxo autorizado do Render. Caso exija troca
   de plano, confira o custo e obtenha a autorização do titular para essa cobrança.
   Não apague o banco nem os recursos antigos.
2. Pare as gravações e o worker da origem durante a cópia final. Faça uma cópia
   inicial para testar a restauração antes de iniciar essa janela.
3. Exporte usando **pg_dump 18**, formato custom `-Fc`, sem owner e ACL. Guarde
   as credenciais em um arquivo privado `.pgpass`/serviço PostgreSQL ou pelo canal
   seguro do provedor, exigindo TLS para a conexão externa. A lista de IPs externa
   atualmente está fechada; não abra `0.0.0.0/0`. Se necessário, autorize somente
   o IP de origem confirmado para a exportação ou use a rede privada do Render.
4. Gere um checksum no diretório do dump, usando somente o nome do arquivo:

```bash
sha256sum edson-render.dump > edson-render.dump.sha256
```

5. Copie dump e checksum por canal privado. Compare as contagens de usuários,
   conteúdos, cursos, matrículas, progresso e contadores, além dos objetos S3.

## Restaurar e publicar

```bash
bash scripts/hostinger.sh restore /CAMINHO-PRIVADO/edson-render.dump
```

O comando confere checksum e formato, recusa um destino não vazio e restaura em
uma transação. Não executa `DROP`, `--clean`, seed ou criação de administrador.
Registra a identidade do volume restaurado para impedir a publicação posterior
de um banco diferente. As migrations do projeto são aplicadas depois da cópia.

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

Confira HTTPS e `/api/health`; login com uma conta restaurada; administração;
listagem e visualização das aulas/PDFs; matrículas e progresso existentes;
contador; upload/download S3; fila do worker; e-mail e buscas configuradas.
Não exclua nem cancele o Render antes de validar os dados e manter uma cópia
externa recuperável. Se houver erro, mantenha a origem e trate o destino sem
apagar volumes ou executar rollback de migrations automaticamente.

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
