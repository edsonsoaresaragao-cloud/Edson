# OperaFrota na mesma VPS do portal

O botão **OperaFrota** fica entre **Academy** e **Doar via Pix**, no computador e no celular. O endereço é `/operafrota/`. O Caddy encaminha esse caminho para o Django somente depois de a instalação passar nas verificações; o portal Next.js continua atendendo os demais caminhos.

## Situação dos arquivos

O código recebido de `config`, `accounts`, `vehicles`, `tracking`, `dashboards`, `imports_app`, `audits`, `suppliers`, `templates` e `static`, mais os arquivos Python da raiz, está integrado em `project/`.

**Ainda falta a pasta original `operations/`.** Ela é importada pela configuração e pelas URLs e implementa a Administração e as importações de rede/NPS. O usuário confirmou que essa pasta existe no computador; o ZIP ainda não foi recebido. O preparador recusa essa fonte incompleta, antes de copiar dados ou habilitar o serviço. O sistema completo ainda não foi implantado na Hostinger. Até lá, a rota do Next.js informa que a instalação está em preparação.

O banco recebido referencia quatro arquivos de importação, mas nenhum arquivo de foto. A pasta `media/` não foi fornecida: para preservar também as planilhas originais, é necessário transferi-la para a área privada da VPS. As linhas e os resultados já gravados no SQLite são independentes desses arquivos.

O `.env`, o SQLite, as planilhas e os arquivos privados não são versionados. Os scripts de reparo enviados não são executados. A produção gera outra chave, desativa DEBUG e mantém o banco do OperaFrota separado do PostgreSQL do portal.

## Login e validação

- Cadastro e login aceitam somente o domínio exato `localiza.com`, sem subdomínios ou domínios parecidos. O endereço é normalizado para minúsculas.
- A senha é **exclusiva do OperaFrota**, com pelo menos 12 caracteres. O sistema não usa nem solicita a senha corporativa Microsoft/Localiza; não é SSO.
- Um link enviado à caixa `@localiza.com` confirma a posse do endereço. Informar o domínio correto não libera o acesso.
- Links duram 30 minutos, são de uso único e ficam armazenados como hash. Abrir por GET não consome o link: a confirmação exige POST com proteção CSRF para evitar ativações por scanners de e-mail.
- SMTP ausente ou indisponível não libera acesso. Não há aprovação automática, token impresso no console ou credencial padrão.
- Usuários existentes mantêm IDs, senhas e permissões; também precisam confirmar o endereço Localiza da conta. Contas com outro domínio não entram nessa área.
- Novas contas não recebem permissões para consultar carteiras nem privilégios administrativos. Um administrador existente deve atribuir o perfil apropriado.
- Sessão e CSRF têm nomes próprios, cookies seguros com escopo `/operafrota/`, sem compartilhar a sessão da Academy. Desativar a conta ou alterar seu e-mail invalida o acesso confirmado.
- Login, cadastro, links e recuperação têm limites persistentes compartilhados pelos processos. A recuperação de uma conta confirmada redefine a senha por link de uso único e invalida sessões anteriores.
- Respostas privadas não podem ser armazenadas em cache ou indexadas. Logs filtram links privados; Gunicorn não habilita access log com tokens na URL.

O middleware exige login e e-mail confirmado antes de executar as views originais. As listagens, exportações, URLs diretas, alterações, visitas e fotos respeitam a carteira do usuário; `view_all_episodes` mantém o acesso global dos gestores. O admin nativo Django exige superusuário confirmado: somente `is_staff` não dá acesso global. Fotos são servidas por uma view autenticada, nunca por uma pasta pública de mídia.

## Código e dados

`corporate_access/` acrescenta identidades verificadas, desafios por e-mail e limites de tentativas. `edson_config/` aplica a configuração de produção sobre `project/config`. A integração usa Django 5.2 LTS. As migrations do acesso são aditivas e não substituem tabelas do sistema original.

Os links recebidos foram adaptados para o prefixo `/operafrota/`, inclusive login e logout antigos. Bootstrap 5.3.3 e Chart.js 4.4.7 são servidos localmente, com suas licenças em `project/static/vendor/`. As telas não dependem de CDNs. As tabelas do painel e do fornecedor permitem rolagem no celular e acesso pelo teclado.

O container roda sem root com uma cópia privada somente para leitura da fonte. Banco e anexos ficam em `.cache/hostinger/operafrota-data`, fora do Git e do contexto de build do portal. A porta 8000 fica somente na rede interna do Compose, sem publicação no host. O Caddy remove o prefixo e `FORCE_SCRIPT_NAME` mantém os links corretos.

As novas senhas usam PBKDF2; os formatos antigos PBKDF2/PBKDF2-SHA1/scrypt continuam verificáveis. Não há seed automático, criação de alunos/usuários fictícios ou redefinição automática de perfis existentes.

## Instalação após receber `operations/`

Preserve os originais do computador e transfira o SQLite e `media/` para um diretório privado da VPS, por exemplo `/opt/operafrota-original`. Não os coloque em `public/` nem no Git.

No `.env` privado do **portal**, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` e `SMTP_FROM`. O remetente precisa estar autorizado. Confirme a entrega de um teste na caixa Localiza antes de liberar o acesso. Não envie senhas ou chaves pela conversa.

```bash
cd /opt/edson-oficina
git pull --ff-only origin main
bash scripts/hostinger.sh build
bash scripts/hostinger.sh start
bash scripts/operafrota.sh prepare --database /opt/operafrota-original/db.sqlite3 --media /opt/operafrota-original/media
bash scripts/operafrota.sh start
bash scripts/operafrota.sh status
```

Se não houver pasta de anexos, omita `--media` sabendo que arquivos históricos não terão sido transferidos. O preparador usa a fonte integrada por padrão; também aceita uma fonte completa externa como argumento posicional. Copia o SQLite com a API de backup, preserva o original e não substitui uma preparação existente. Uma base vazia exige `prepare --new-database` explicitamente; **não use essa opção para migrar os dados recebidos**.

O início faz backup privado antes das migrations, aguarda a saúde do Django e valida o Caddy antes de habilitar o encaminhamento. O marcador privado faz `scripts/hostinger.sh` incluir o OperaFrota nas próximas atualizações do portal.

Para ajustar o acesso de um **superusuário ativo já existente**, sem criar/promover contas nem trocar seus IDs:

```bash
bash scripts/operafrota.sh owner
```

O comando pede interativamente o usuário existente, seu endereço Localiza e uma nova senha exclusiva do OperaFrota. Não exibe a senha. A confirmação do e-mail continua obrigatória no próximo login. Não atribua automaticamente a conta ao endereço de exemplo do usuário. Os perfis existentes continuam responsáveis pelas permissões.

Para atualizar a fonte integrada depois da instalação:

```bash
git pull --ff-only origin main
bash scripts/operafrota.sh start
```

O início copia a nova fonte integrada para a área privada, preserva a versão anterior em `operafrota-source-backups`, recompila a camada Django e recria o container para carregar o novo código. Banco, anexos e configuração privada são preservados. Fontes externas não são substituídas automaticamente. O build do Next.js é separado.

Mantenha backup recorrente e restauração testada do diretório privado de dados, além do backup PostgreSQL do portal. SQLite deve permanecer em disco local e em uma única instância da aplicação.

## Verificações

A cópia consistente do SQLite fornecido passou por migrations e verificação de integridade sem mudar as quantidades das tabelas originais, incluindo usuários e permissões. O arquivo fornecido permaneceu intacto. Essa verificação não substitui o teste das migrations e importações da pasta `operations`, ainda ausente.

Os 20 testes de autenticação/preparação usam banco descartável e e-mail em memória:

```bash
PYTHONPATH=integrations/operafrota DJANGO_SETTINGS_MODULE=integration_tests.settings .cache/operafrota/venv/bin/python -m django test integration_tests --noinput
```

Os 22 testes das telas recebidas cobrem as regressões fornecidas, GF/RAC, carteiras, alterações, exportações, fotos privadas e preservação do administrador. Login, painel, atualização com histórico e fornecedores também foram verificados por navegador no computador e no celular, com dados sintéticos. O painel passou na verificação automatizada WCAG A/AA usada nesses testes.

Esses testes de negócio usaram uma dependência temporária de teste para as URLs de `operations`, que respondia 503 e não implementava funções de negócio. Ela ficou somente na área privada `.cache` e não integra o código de produção. **As funções de Administração e importação de rede/NPS não foram testadas.** Após receber a pasta real, executar o conjunto com todas as dependências originais:

```bash
PYTHONPATH=integrations/operafrota/project:integrations/operafrota DJANGO_SETTINGS_MODULE=functional_tests.settings .cache/operafrota/venv/bin/python -m django test functional_tests --noinput
```

Os testes não enviam e-mails reais nem alteram o banco corporativo. A entrega SMTP, o acesso público com HTTPS e o funcionamento completo na VPS permanecem pendentes da instalação.
