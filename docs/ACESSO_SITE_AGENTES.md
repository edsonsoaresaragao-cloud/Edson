# Claude e Codex nos dois sistemas publicados

O mesmo domínio tem duas aplicações, com logins e permissões independentes. Ambos os assistentes podem trabalhar no código pelo GitHub e usar as contas autorizadas no site para conferir suas páginas administrativas.

| Área | Endereço |
| --- | --- |
| Site público | https://edson-oficina.tech/ |
| Login do portal | https://edson-oficina.tech/login |
| Administração do portal | https://edson-oficina.tech/admin |
| Usuários do portal | https://edson-oficina.tech/admin/usuarios |
| Login do OperaFrota | https://edson-oficina.tech/operafrota/acesso/entrar/ |
| Painel do OperaFrota | https://edson-oficina.tech/operafrota/ |
| Administração do OperaFrota | https://edson-oficina.tech/operafrota/administracao/ |
| Usuários do OperaFrota | https://edson-oficina.tech/operafrota/contas/usuarios/ |

## 1. Liberar o domínio nos ambientes

No Claude Code na web, abra a configuração do ambiente, mantenha o acesso de rede limitado e acrescente `edson-oficina.tech` aos domínios permitidos. Isso vale também para URLs sob `/operafrota/`.

No Codex, abra os ajustes do ambiente utilizado nesta conversa ou **Settings → Codex Cloud → Environments**, e acrescente o mesmo domínio, preservando os domínios de desenvolvimento existentes. Aplique a alteração à conversa em execução e salve no ambiente quando desejar reutilizá-la em próximas tarefas. Se uma solicitação de acesso for recusada, o proprietário/editor do ambiente precisa aprovar ou alterar a configuração antes de testar o site publicado.

As configurações do Claude e do Codex são separadas. Autorizar o GitHub concede acesso ao repositório, enquanto a rede permite alcançar o site. A autenticação nos painéis continua sendo feita pelo login normal de cada aplicação. Mantenha o proxy, TLS e certificados fornecidos pelo ambiente.

## 2. Configurar os quatro valores privados

Configure estes nomes nas variáveis/segredos de **cada ambiente** que usará o acesso:

| Nome | Valor |
| --- | --- |
| `EDSON_PORTAL_EMAIL` | E-mail de uma conta do portal com perfil `ADMIN` |
| `EDSON_PORTAL_PASSWORD` | Senha dessa conta do portal |
| `OPERAFROTA_EMAIL` | E-mail `@localiza.com` confirmado de uma conta ativa com perfil `ADMINISTRADOR` |
| `OPERAFROTA_PASSWORD` | Senha exclusiva dessa conta no OperaFrota |

No Codex, vincule os nomes a segredos privados do ambiente/cofre. No Claude Code, use a configuração privada de variáveis do ambiente. Os valores serão utilizados pelos comandos dessa sessão: disponibilize contas que você autorizou aos assistentes. Não coloque valores de senha em pedidos, arquivos versionados, capturas, linhas de comando ou no repositório.

Você pode usar contas administrativas existentes que controla. Para uma conta adicional no portal, um administrador pode cadastrá-la em **Usuários** como editor e depois atualizar seu perfil para administrador. No OperaFrota, um administrador cadastra o e-mail Localiza controlado pelo responsável, atribui `ADMINISTRADOR` e o titular confirma a caixa postal no fluxo de acesso. O cliente abaixo não cria contas, não redefine senhas e não promove usuários.

## 3. Entrar com o cliente preparado

Na raiz do checkout do projeto, em cada assistente:

```bash
python3 scripts/site-access.py check
python3 scripts/site-access.py login --system both
```

`check` faz somente GET das páginas de login. `login` lê as quatro variáveis privadas, envia os formulários normais com Origin/CSRF, confere a página administrativa e o cookie de sessão de cada sistema. Há uma tentativa por sistema, sem repetição automática em caso de falha ou HTTP 429. O OperaFrota mantém a exigência de confirmação do e-mail; o fluxo normal pode enviar a confirmação ao titular quando ela estiver pendente.

O resultado informa o sistema e o caminho da sessão salva. Senhas, cookies e corpos das respostas de autenticação não são impressos. As sessões ficam em:

```text
.cache/site-access/portal.json
.cache/site-access/operafrota.json
```

Esses arquivos são privados, com permissão `600`, dentro de uma pasta `700`, e `.cache/` já é ignorada pelo Git. Eles concedem acesso enquanto a sessão for válida; mantenha-os somente no ambiente autorizado.

Os arquivos são compatíveis com `storageState` do Playwright. No navegador de testes já configurado do assistente:

```javascript
const context = await browser.newContext({
  storageState: ".cache/site-access/portal.json",
});
const page = await context.newPage();
await page.goto("https://edson-oficina.tech/admin");
```

Para o OperaFrota, use `operafrota.json` e a URL `/operafrota/administracao/`. Claude e Codex mantêm seus próprios arquivos e sessões; o login no seu navegador pessoal não autentica automaticamente os navegadores deles. Uma sessão expirada exige novo login pelo mesmo cliente.

Com acesso, os assistentes podem inspecionar páginas e realizar as correções solicitadas nos painéis. Alterações no código continuam pelo repositório e pela publicação descrita no [guia Claude Code](CLAUDE_CODE.md). Os testes automatizados da aplicação continuam usando bancos sintéticos; não aponte as suítes de criação/exclusão de dados para o site publicado.

## Encerrar o acesso

No mesmo ambiente que criou as sessões:

```bash
python3 scripts/site-access.py logout --system both
```

O comando usa o logout normal de cada aplicação e remove os respectivos arquivos após conferir o encerramento. Para trabalhar em um sistema por vez, `check`, `login` e `logout` também aceitam `--system portal` ou `--system operafrota`. Para suspender futuros logins, remova as variáveis/segredos do ambiente ou revogue a conta/sessões no sistema correspondente.

## Verificação do cliente

```bash
python3 -m unittest discover -s tests -p site_access_test.py
```

Os testes usam apenas um servidor local e credenciais sintéticas. Cobrem autenticação nos dois painéis, perfis sem administração, confirmação pendente, CSRF, limites de tentativas, destino dos redirecionamentos, arquivos privados e logout. Não equivalem a testar as credenciais do site publicado.
