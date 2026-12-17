# OperaFrota na mesma VPS do portal

O botão **OperaFrota** fica entre **Academy** e **Doar via Pix**, no computador e no celular. O endereço é `/operafrota/`. Quando o serviço Django está instalado, o Caddy encaminha esse caminho para ele; o portal Next.js continua atendendo os demais caminhos.

## Situação dos anexos recebidos

Foram fornecidos guias, requisitos, `manage.py`, dois scripts de reparo, testes, `.env`, `docker-compose.yml` e um banco SQLite. **Não foram fornecidas as pastas do aplicativo**: `config`, `accounts`, `vehicles`, `tracking`, `dashboards`, `imports_app`, `audits`, `suppliers`, `templates` e `static`. Elas são necessárias para executar as telas, preservar as regras e conferir os links do sistema original.

A integração e os fluxos de autenticação podem ser testados isoladamente, com dados fictícios. O OperaFrota completo **ainda não está instalado na VPS**. Enquanto isso, o novo endereço no Next.js informa que a instalação está em preparação. O preparador recusa uma pasta incompleta, antes de copiar dados ou habilitar o serviço.

O `.env` e o banco recebidos permanecem fora dos arquivos versionados. Os scripts de correção recebidos não são executados. A configuração de produção gera outra chave, desativa DEBUG e mantém o banco do OperaFrota separado do PostgreSQL do portal.

## Login e validação

- Cadastro e login aceitam somente o domínio exato `localiza.com`, sem subdomínios ou domínios parecidos. O endereço é normalizado para minúsculas.
- A senha é **própria do OperaFrota**, com pelo menos 12 caracteres. O sistema não usa, verifica ou solicita a senha do Microsoft/Localiza e não apresenta uma tela de SSO corporativo.
- Um link enviado à caixa `@localiza.com` confirma a posse do endereço. Digitar o domínio correto não libera o acesso.
- Os links têm 30 minutos de validade, são de uso único e são armazenados somente como hash. Abrir o link por GET não o consome: a confirmação exige um POST com proteção CSRF, evitando confirmações feitas por scanners de e-mail.
- Se SMTP não estiver configurado ou o envio falhar, o acesso não é liberado. Não existe fallback que aprova e-mail, imprime token no console ou usa credencial padrão.
- Usuários existentes mantêm suas senhas e permissões. Antes do primeiro acesso, também precisam confirmar um e-mail Localiza cadastrado na conta. Contas com outro domínio não entram nessa área. Não altere automaticamente o e-mail de um administrador para o endereço de exemplo.
- Novas contas não recebem privilégios administrativos nem permissões para consultar carteiras. A atribuição continua no sistema original.
- O middleware protege as telas e os endpoints Django, inclusive admin, APIs e caminhos de anexos, antes de executar as views originais. O login do portal/Academy não concede acesso ao OperaFrota.
- Sessão e CSRF têm nomes próprios, cookies seguros com escopo `/operafrota/`, sem compartilhamento de senha ou cookie com a Academy. Desativar uma conta ou alterar seu e-mail invalida o acesso confirmado.
- Login, cadastro, envio de links e recuperação têm limites persistentes no SQLite, compartilhados pelos processos. Recuperação redefine a senha com outro link de uso único e invalida sessões anteriores.
- Respostas privadas não podem ser armazenadas em cache nem indexadas. Os logs do Caddy omitem a URI; os logs Django filtram links de confirmação/recuperação. Gunicorn não habilita access log com tokens na URL.

## Arquitetura

`corporate_access/` é o app Django adicional com as identidades verificadas, desafios por e-mail e limites de tentativas. `edson_config/` importa a configuração e as URLs do projeto original e aplica a configuração de produção. As migrations são aditivas; não substituem tabelas de veículos, episódios, fornecedores, NPS ou permissões.

A integração usa Django 5.2 LTS, em vez da linha antiga indicada nos anexos. A compatibilidade das telas originais deve ser conferida com o projeto completo antes da implantação.

O Docker usa uma cópia privada e somente para leitura do código original. Banco e anexos ficam em `.cache/hostinger/operafrota-data`, fora do Git e do contexto de build do portal. A porta 8000 do serviço fica somente na rede interna do Compose, sem publicação no host. O Caddy encaminha `/operafrota/`, remove o prefixo e o Django usa `FORCE_SCRIPT_NAME` para gerar os links com esse prefixo.

**Depois de receber o projeto completo**, confira links absolutos escritos manualmente nos templates/views originais, os fluxos de importação e as permissões/anexos. A configuração cobre links feitos por `reverse` e `{% url %}`; links fixos como `/veiculos/` precisam ser adaptados no código original. O SQLite enviado deve ser usado por cópia consistente, nunca movido ou publicado.

Confira também JavaScript que lê o cookie CSRF por um nome fixo: a integração usa `operafrota_csrf`. As novas senhas usam PBKDF2; senhas antigas em PBKDF2/PBKDF2-SHA1/scrypt continuam verificáveis. Algoritmos diferentes exigem revisar a migração da aplicação original.

## Preparação e execução na Hostinger

Estes passos só podem ser concluídos com a pasta completa extraída na VPS, por exemplo `/opt/operafrota-original`. Preserve o original e uma cópia separada do banco. Não coloque `.env` ou SQLite em `public/` nem no Git.

No `.env` privado do **portal**, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` e `SMTP_FROM`. O remetente deve estar autorizado a enviar e-mails. A caixa Localiza pode aplicar filtros: confirme o recebimento de um teste antes de liberar o acesso. Não envie senhas ou chaves na conversa.

```bash
cd /opt/edson-oficina
git pull --ff-only origin main
bash scripts/hostinger.sh build
bash scripts/hostinger.sh start
python3 scripts/prepare-operafrota.py /opt/operafrota-original /opt/operafrota-original/db.sqlite3
bash scripts/operafrota.sh start
```

O preparador exige as pastas completas, cria uma cópia privada do código sem `.env`, bancos ou ambientes virtuais e copia anexos para o volume privado. O SQLite opcional é copiado com a API de backup, preservando o original. A configuração privada contém uma chave aleatória exclusiva; não é sobrescrita numa segunda execução. Para uma instalação sem dados anteriores, omita o segundo argumento.

O início cria um backup privado antes de migrar, executa as migrations do projeto e do acesso corporativo, aguarda a saúde do Django e valida o Caddy antes de habilitar o encaminhamento. Depois disso, `scripts/hostinger.sh` passa a incluir o overlay do OperaFrota nas próximas atualizações do site. `bash scripts/operafrota.sh status` mostra o serviço.

Atualizações da camada Django exigem executar novamente `bash scripts/operafrota.sh start`, que recompila essa aplicação e executa suas migrations após o backup. O build do portal Next.js continua separado.

Se a conta administrativa original não tem e-mail `@localiza.com`, o responsável deve atualizar o endereço dessa conta, de forma controlada, antes da confirmação; não crie nem promova uma conta apenas com base no e-mail de exemplo. O perfil existente continua necessário para gerir permissões.

Backup recorrente e restauração do diretório privado de dados devem fazer parte da rotina da VPS, separadamente do backup PostgreSQL do portal. O SQLite deve permanecer em volume local e em uma única instância de aplicação.

## Testes sem os dados fornecidos

Na raiz do repositório:

```bash
python3 -m venv .cache/operafrota/venv
.cache/operafrota/venv/bin/python -m pip install 'Django>=5.2,<5.3'
PYTHONPATH=integrations/operafrota DJANGO_SETTINGS_MODULE=integration_tests.settings .cache/operafrota/venv/bin/python -m django test integration_tests --noinput
```

Os testes usam banco descartável e caixa postal em memória. Cobrem domínio, senha, confirmação real por token, expiração/reutilização, separação entre confirmação e recuperação, indisponibilidade de SMTP, CSRF, bloqueio de sessão sem confirmação, mudança de e-mail, desativação, limites compartilhados, sessões após redefinição, permissões preservadas, logs privados e cópia segura da preparação. Nenhum e-mail real é enviado e o SQLite corporativo não é utilizado nos testes.
