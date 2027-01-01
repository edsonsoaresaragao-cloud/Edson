# OperaFrota na mesma VPS do portal

O botão **OperaFrota** fica entre **Academy** e **Doar via Pix**, no computador e no celular. O endereço é `/operafrota/`. O Caddy encaminha esse caminho para o Django somente depois de a instalação passar nas verificações; o portal Next.js continua atendendo os demais caminhos.

## Layout e temas

O OperaFrota tem dois temas: **escuro**, com verde profundo e destaques em verde-lima, e **claro**, com superfícies claras e ações em verde. A assinatura tipográfica Localiza&Co acompanha a marca OperaFrota no cabeçalho. O botão de tema aparece tanto no acesso quanto nas telas da operação. A preferência usa somente a chave `operafrota-theme` no navegador, sem alterar o tema do portal; quando o armazenamento está indisponível, a alternância continua funcionando na página.

A navegação destaca a seção atual. Filtros têm rótulos visíveis e mantêm os mesmos parâmetros, permissões e exportações. O painel reorganiza os indicadores existentes e mostra a distribuição da criticidade a partir dos valores reais da carteira. A cobertura de visitas usa os mesmos dados do painel anterior. Tabelas permitem rolagem no celular e foco pelo teclado. As funções de acesso, usuários, importações, acompanhamento, fornecedores e NPS permanecem as mesmas.

O cabeçalho da operação reúne a identificação do usuário (avatar, indicação de sessão e nome) e as ações **Tema → Portal de Ensino → Sair**. No computador, os controles ficam alinhados na mesma altura; em telas menores, o cabeçalho distribui os grupos em linhas. No celular, usuário e tema ficam juntos, com Portal de Ensino e Sair em dois botões de mesma largura e pelo menos 44 px de altura. Nomes longos têm reticências e ficam completos na dica ao passar o mouse. Portal de Ensino abre `/` na mesma aba, retornando à página inicial do Edson Oficina e preservando a sessão do OperaFrota. Sair executa logout por POST com CSRF. Sem JavaScript, os dois acessos permanecem disponíveis.

Abaixo das ações, **Última importação** mostra a data e hora da confirmação mais recente de GF ou RAC, no formato **DD/MM/AAAA - HH:MM** e no fuso do sistema. O indicador é global e se renova ao carregar a página. Prévias, importações canceladas/com erro e registros sem confirmação não mudam a data. Sem confirmação disponível, mostra **Nenhuma importação confirmada**. A informação vem dos registros já salvos, sem precisar reimportar a planilha.

Ícones, estilos e o script de tema são locais. O acesso permite scripts somente da própria origem pela CSP, sem scripts inline ou CDN. A mudança visual não altera as regras de confirmação de e-mail, sessão ou carteira. O novo layout fica restrito aos arquivos da integração OperaFrota.

## Filtros sincronizados

Painel do Gestor, Monitoramento e Entregas do dia aceitam **várias opções em Região, Técnico, Fornecedor e Segmento**, seguindo a hierarquia **Região → Técnico → Fornecedor**. Dentro de um campo, as escolhas se somam; entre campos, as restrições se combinam. Por exemplo, selecionar NDE2 e NDE3 reúne as duas regiões e os técnicos/fornecedores/segmentos selecionados restringem esse conjunto. Cada seleção aparece em um marcador com remoção individual por clique ou teclado, além de Limpar para remover o conjunto. Segmento é transversal: restringe todas essas listas e pode ser alterado independentemente delas. Mudar segmento ou região limpa somente as escolhas dependentes que perderam o vínculo; escolhas compatíveis são preservadas. Mudar técnico afeta os fornecedores, sem trocar a região selecionada.

Os quatro campos permitem buscar dentro das opções. A pesquisa reconhece nomes sem acentos e também nomes completos de regiões, descrição do segmento e CNPJ bruto ou formatado. Escolher um fornecedor usa seu CNPJ completo, distinguindo fornecedores com nomes iguais. A pesquisa livre anterior por nome/CNPJ continua disponível e os links antigos permanecem aceitos. Aplicar/Filtrar atualiza os resultados; a alteração das listas é imediata e não envia formulários por conta própria.

As relações distintas vêm somente dos episódios autorizados para o usuário e do escopo de cada tela. O painel usa a base BI ativa; Monitoramento mantém seu escopo de abertos e a opção de incluir finalizados. A matriz contém apenas região, técnico, fornecedor e segmento, sem placas ou SS, e é incorporada como JSON escapado à página privada. As opções são recalculadas localmente, sem API pública, sem consultas externas e sem truncar o universo pesquisável. Tom Select 2.4.3 e sua licença Apache-2.0 ficam em `project/static/vendor/tom-select/`.

A aplicação no servidor, paginação e CSV compartilham a mesma regra de consulta. As URLs usam parâmetros repetidos, como `regiao=2&regiao=3&segmento=GF&segmento=RAC`, preservados na paginação, CSV, troca de tela e retorno do histórico. Links antigos com uma opção permanecem válidos. Valores inválidos não acrescentam resultados; quando todas as opções de um campo são inválidas ou não há combinação compatível, o resultado é vazio. Sem JavaScript, os seletores múltiplos nativos continuam disponíveis e as opções da resposta respeitam os filtros aplicados. A aba selecionada no painel permanece ao aplicar ou limpar.

## Situação dos arquivos

O código recebido de `config`, `accounts`, `vehicles`, `tracking`, `dashboards`, `imports_app`, `audits`, `suppliers`, `templates`, `static` e `operations`, mais os arquivos Python da raiz, está integrado em `project/`.

A pasta original `operations/` foi recebida e integrada: a Administração e as importações de rede/NPS são executadas com o código completo. O preparador validou a fonte completa e os testes não usam substitutos de módulos. A rotina de início habilita o encaminhamento para o Django após as verificações; antes da ativação, a rota do Next.js informa que a instalação está em preparação.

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
- O campo Usuário aceita espaços, acentos e pontuação, sem a antiga mensagem de caracteres restritos. Mantém unicidade e o limite de armazenamento de 150 caracteres. A criação e a edição pelo admin usam a mesma regra; o login continua por e-mail Localiza confirmado.
- A lista de usuários oferece **Editar** e **Excluir** ao perfil **ADMINISTRADOR** e ao superusuário, sempre com conta ativa e e-mail confirmado. A edição permite alterar usuário, nome, sobrenome, e-mail, perfis e status, preservando a senha, permissões individuais e privilégios administrativos existentes. A unicidade dos nomes também considera maiúsculas/minúsculas acentuadas no SQLite.
- Alterar o e-mail invalida a confirmação anterior e os links pendentes, exigindo uma nova confirmação no próximo acesso. Não há envio automático nem confirmação por decisão do administrador.
- Excluir exige abrir a confirmação e enviar um POST com CSRF. A própria conta, superusuários e contas com o perfil ADMINISTRADOR, mesmo inativas, são protegidas. Para as demais contas, a exclusão encerra o acesso e libera o e-mail e o nome de usuário para outro cadastro, inclusive quando há histórico ou carteira vinculada. A identidade antiga fica arquivada fora da lista de usuários e das rotas de edição/ativação, com senha inutilizada, perfis e permissões removidos, confirmação revogada e links pendentes invalidados. Autoria, visitas, importações, auditoria e vínculos anteriores conservam seus IDs e nomes. A conta recriada tem um novo ID, precisa confirmar o e-mail e receber seus próprios perfis e carteira. Desativar continua sendo reversível e mantém o e-mail reservado. Edições, exclusões e mudanças de status ficam na auditoria, sem senhas.
- Sessão e CSRF têm nomes próprios, cookies seguros com escopo `/operafrota/`, sem compartilhar a sessão da Academy. Desativar a conta ou alterar seu e-mail invalida o acesso confirmado.
- Login, cadastro, links e recuperação têm limites persistentes compartilhados pelos processos. A recuperação de uma conta confirmada redefine a senha por link de uso único e invalida sessões anteriores.
- Respostas privadas não podem ser armazenadas em cache ou indexadas. Logs filtram links privados; Gunicorn não habilita access log com tokens na URL.

O perfil **ADMINISTRADOR**, atribuído por um administrador existente, libera a navegação administrativa, gestão de usuários e importações de BI, rede e NPS do OperaFrota. O menu e as views usam a mesma regra de perfil. Não é necessário alterar `is_superuser`, `is_staff`, senha ou identidade confirmada para esse acesso. O perfil **GESTOR**, permissões individuais ou nomes de grupos parecidos não liberam essas áreas. A retirada do perfil revoga o acesso administrativo na próxima requisição.

Contas técnicas de superusuário e o admin nativo Django continuam reservados aos superusuários. Um administrador por perfil gerencia as demais contas do aplicativo, mas não altera essas contas protegidas. A própria conta não pode remover seu perfil administrativo; a proteção do último administrador ativo também considera administradores por perfil. Não há promoção automática por nome ou e-mail e nenhuma conta pessoal é codificada como exceção.

O middleware exige login e e-mail confirmado antes de executar as views originais. As listagens, exportações, URLs diretas, alterações, visitas e fotos respeitam a carteira do usuário; `view_all_episodes` mantém o acesso global dos gestores. O admin nativo Django exige superusuário confirmado: somente `is_staff` não dá acesso global. Fotos são servidas por uma view autenticada, nunca por uma pasta pública de mídia.

## Código e dados

**Administração → Base única de fornecedores** abre `/operafrota/administracao/base-unica/`. A consulta central usa os cadastros e importações do próprio OperaFrota, sem publicar cópias SQLite ou carregar dados privados no código. Agrupa CNPJs com e sem máscara, inclui cadastros arquivados identificados e mantém uma linha por CNPJ. CNPJs inválidos ficam sinalizados para conferência. Pesquisa por fornecedor/CNPJ/técnico/região, filtro de situação, paginação e exportação Excel usam a mesma consolidação.

Nomes que diferem apenas em espaços, maiúsculas ou acentos são agrupados na consulta. Os valores originais continuam visíveis nas fontes. Vínculos manuais ativos têm prioridade; depois vem um vínculo ativo único. Contas distintas com o mesmo nome não são fundidas. Sem vínculo, nomes diferentes entre rede e o último NPS ficam pendentes. O NPS anterior/legado é somente informativo, nomes ausentes ficam pendentes e o nome importado Giancarlo Nunes exige validação por também ser usado como padrão no código.

O administrador confirmado revisa o técnico de referência por CNPJ selecionando **NDE de origem → Técnico confirmado para esta base**, com busca por nome e motivo da confirmação. **Administração → Base única de fornecedores → Técnicos por NDE** permite cadastrar um nome ausente, editar nome/NDE dos existentes e retornar ao CNPJ para confirmar a escolha. O acesso aos técnicos fica dentro da Base única, sem cartão separado na Administração. Esse cadastro não cria contas de acesso. Nomes equivalentes por espaços, acentos ou maiúsculas no mesmo NDE não geram novos técnicos; homônimos em NDEs diferentes permanecem separados, sem fundir usuários.

As migrations aditivas `suppliers.0006_technician_directory` e `0007_seed_technicians` criam o diretório e carregam os nomes já conhecidos por NDE a partir de perfis de usuários ativos autorizados, vínculos/nomes da rede e NPS com distrito NDE explícito. NDE ausente ou ambíguo não é inventado. As decisões antigas recebem vínculo ao diretório quando o NDE do fornecedor é único; as demais aguardam seleção administrativa. Importações posteriores e o botão **Buscar nomes nas fontes** acrescentam nomes, sem sobrescrever edições do diretório. Aliases preservam a identidade do nome e NDE anteriores para que reimportar uma grafia corrigida não recrie o cadastro antigo.

O técnico confirmado é a primeira referência por CNPJ em **Monitoramento, Entregas do dia, histórico da placa, Painel/Produtividade, Fornecedores, Evolução, filtros, CSV e Excel**. Editar o nome no diretório atualiza todos os CNPJs vinculados, sem reescrever planilhas, fornecedores originais, respostas NPS ou históricos. O NDE de origem do técnico não muda a região operacional das placas/fornecedores. Sem confirmação no diretório, cada tela mantém sua regra anterior de origem. Uma mudança posterior nas fontes sinaliza revisão pendente, mas mantém o técnico confirmado até nova decisão administrativa.

Confirmações e edições registram autor, data e valores na auditoria. Formulários antigos não sobrescrevem fontes, decisões ou cadastros editados por outra pessoa. O nome gravado na decisão anterior permanece como registro histórico; o nome atual vem do técnico vinculado. As carteiras e permissões continuam baseadas nos vínculos operacionais autorizados (`Supplier.owner`/`Episode.assigned_to`); selecionar ou renomear um técnico não concede acesso e não transfere carteira. Essa transferência continua no fluxo **Alterar responsável**, identificado como responsável pela carteira de acesso.

**Atualização automática por Importar planilha.** Confirmar uma planilha **RAC** ou **GF** (incluindo ASSINATURA no arquivo GF) registra os CNPJs ainda ausentes na Base única. A prévia informa CNPJs novos, já cadastrados e inválidos, sem gravar fornecedores, técnicos ou acompanhamentos. A confirmação usa nome do fornecedor, CNPJ, distrito/distrital, cidade, UF e ramo disponíveis no arquivo. O técnico é lido de cabeçalhos como Técnico, Técnico Responsável ou Responsável da oficina; campos ausentes não recebem nomes padrão.

A migration aditiva `suppliers.0008_daily_import_source` guarda a última origem confirmada por fornecedor: arquivo, segmento, aba, linhas, data e valores encontrados. Essas informações aparecem em **Ver fontes e revisar** e na aba **Importação diária** do Excel da Base única. CNPJs repetidos, numéricos ou formatados reutilizam o mesmo cadastro; valores inválidos ou maiores que 14 dígitos não são truncados para identificar outro fornecedor. Um registro arquivado é sinalizado para conferência e não é duplicado nem reativado automaticamente.

Cadastros existentes recebem somente identidade ausente (nome vazio/apenas CNPJ, cidade, UF ou região sem informação); nomes já definidos, fontes da rede, vínculos manuais, referências confirmadas e carteiras permanecem preservados. A regra anterior de atualização de ramo continua aplicada. Um técnico único na planilha passa a ser o nome importado de referência quando não há confirmação, responsável vinculado ou nome da rede. Assim, nome e técnico do novo CNPJ aparecem no Monitoramento, filtros, Painel/Produtividade, histórico da placa, Placas por fornecedor, detalhes e Evolução, respeitando cada carteira. A aba de Fornecedores/NPS mantém o recorte do último arquivo NPS; novos cadastros não inventam respostas nem indicadores de NPS.

Técnicos distintos para o mesmo CNPJ ficam visíveis como divergência na Base única, sem escolher arbitrariamente o primeiro. Nomes equivalentes por acentos, espaços e maiúsculas são agrupados, e o diretório por NDE recebe os nomes informados com origem explícita. Confirmar um técnico ou editar um já vinculado continua herdando a escolha em todo o OperaFrota. Cadastro de nome importado não cria login nem concede acesso à carteira. A confirmação e os novos CNPJs ficam na auditoria, falhas de linha desfazem o cadastro parcial daquela linha e falhas na confirmação preservam a base anterior. Repetir uma confirmação concluída não cria duplicações. Os arquivos originais permanecem preservados.

Listagem, revisão e Excel exigem o perfil ADMINISTRADOR ou superusuário, conta ativa e e-mail confirmado; permissões individuais e GESTOR não liberam o acesso. Escritas usam POST com CSRF e transação. O Excel contém a referência e as fontes, mantém CNPJs como texto e nomes começando com sinais como `=` como texto literal.

`corporate_access/` acrescenta identidades verificadas, desafios por e-mail e limites de tentativas. `edson_config/` aplica a configuração de produção sobre `project/config`. A integração usa Django 5.2 LTS. As migrations do acesso são aditivas e não substituem tabelas do sistema original.

Os links recebidos foram adaptados para o prefixo `/operafrota/`, inclusive login e logout antigos. Bootstrap 5.3.3 e Chart.js 4.4.7 são servidos localmente, com suas licenças em `project/static/vendor/`. As telas não dependem de CDNs. As tabelas do painel e do fornecedor permitem rolagem no celular e acesso pelo teclado.

O container roda sem root com uma cópia privada somente para leitura da fonte. Banco e anexos ficam em `.cache/hostinger/operafrota-data`, fora do Git e do contexto de build do portal. A porta 8000 fica somente na rede interna do Compose, sem publicação no host. O Caddy remove o prefixo e `FORCE_SCRIPT_NAME` mantém os links corretos.

A importação de rede mantém a regra recebida de filtrar a divisional NDE e usar o primeiro técnico antes de `/`; responsáveis manuais não são sobrescritos. O responsável de referência do código recebido continua sendo usado quando o nome está vazio ou inválido. Para vincular a carteira, o nome precisa corresponder a um único usuário ativo que já tenha `view_episode`. Um nome escolhido no autocadastro, sem perfil autorizado, não assume uma carteira. Nomes ambíguos ficam sem vínculo para revisão administrativa.

CNPJ numérico ou formatado mantém zeros iniciais; identificadores com mais de 14 dígitos não são truncados para outro fornecedor. NPS aceita somente notas inteiras de 0 a 10. Respostas repetidas conservam a chave de deduplicação do projeto original, e os totais mensais são recalculados por fornecedor. O painel mostra NPS dos fornecedores com episódios ativos no filtro atual; o histórico completo por fornecedor fica em Fornecedores.

O filtro **Técnico**, entre região e fornecedor, está disponível no Painel do Gestor e no Monitoramento. Usa primeiro o técnico confirmado por CNPJ na base única. Sem confirmação, usa o responsável da oficina exibido nas tabelas: nome do usuário vinculado (ou seu usuário quando não há nome completo), nome importado quando não há vínculo e **Sem responsável** quando não há nome. As opções vêm somente da carteira autorizada. A seleção combina região, fornecedor, segmento e, no Monitoramento, placa/SS; a paginação e o CSV mantêm os mesmos filtros. Aplicar ou limpar os filtros do painel preserva a aba selecionada, incluindo Produtividade.

No Monitoramento, a pesquisa por fornecedor mostra acima da lista o total de placas distintas e a divisão em RAC, GF e ASSINATURA, após combinar região, técnico, fornecedor, segmento e placa/SS na carteira autorizada. Os números consideram todas as páginas; várias SS da mesma placa contam uma vez. Uma pesquisa sem resultados mostra zero no total e em cada segmento.

A aba **Fornecedores** usa somente o último arquivo com respostas válidas importado em **Administração → Importar respostas de NPS**, com uma linha por CNPJ. Fornecedores ausentes desse arquivo deixam de aparecer na lista, sem excluir seus cadastros, respostas, visitas ou acompanhamentos. Nome, cidade, UF e distrito vêm exclusivamente desse arquivo. O responsável exibe o técnico confirmado por CNPJ na base única e, na ausência dessa confirmação, o nome desse arquivo; campos ausentes ficam sem informação, e nome ausente ou contendo apenas o CNPJ mostra o próprio CNPJ. A coluna **Placas** conta placas brasileiras válidas e distintas desse arquivo, normalizando letras, espaços e pontuação. **NPS** e **Respostas** usam somente as respostas do último mês disponível de cada fornecedor dentro do mesmo arquivo. **Última visita** mantém as visitas registradas no sistema. A lista mostra a data/hora da base NPS e, para administradores, o nome do arquivo. A pesquisa usa os mesmos dados exibidos, incluindo nome sem acento, CNPJ com ou sem máscara, cidade, distrito e responsável, com paginação de 50 fornecedores.

A importação registra o arquivo e todas as respostas válidas que ele contém, incluindo as já recebidas em uploads anteriores. Reimportar um arquivo sem respostas novas também atualiza a base exibida, sem duplicar o histórico. Arquivos vazios, inválidos ou com falha não substituem a última base válida. Dentro de um arquivo, os campos cadastrais vêm da resposta mais recente, com desempate pela última linha; colunas opcionais ausentes ou vazias limpam os campos da lista. Os dados do responsável no NPS são informativos e não alteram vínculos de carteira nem concedem acesso. As permissões e a carteira continuam aplicadas na lista, nos detalhes e na seleção de visitas. Os detalhes mantêm o histórico mensal acumulado; o painel NPS e as demais telas operacionais não mudam.

A migration `suppliers.0004_nps_import_batch` acrescenta o registro de arquivos e seus indicadores sem apagar ou alterar o histórico existente. Os uploads anteriores não guardavam a relação completa entre arquivo e respostas, principalmente quando havia respostas repetidas. Por isso, após atualizar esta versão, **reimporte a última planilha de NPS uma vez**. Até essa importação, a lista explica a necessidade de reenvio e não apresenta uma base acumulada como se fosse o último arquivo. Os cadastros continuam acessíveis pelos fluxos operacionais e o histórico permanece salvo. O script de publicação existente faz backup antes de aplicar a migration.

Nos detalhes do fornecedor, **Técnico atual** mostra o nome completo do responsável atualmente vinculado ao fornecedor, ou seu usuário quando não há nome completo. Sem vínculo, usa o nome importado da rede ou o técnico único da planilha diária confirmada; sem essas fontes, exibe **Sem responsável**. A confirmação por CNPJ na Base única tem prioridade sobre essas origens. O nome informativo das respostas de NPS não substitui o responsável atual nesse trecho. Alterar o responsável atualiza a informação ao retornar aos detalhes.

Nos detalhes do fornecedor, **Placas atuais** tem uma única linha de tabela por placa. Todas as SS da placa ficam na mesma célula, uma abaixo da outra, em ordem de SS. Dias BI, status e responsável também aparecem empilhados na mesma ordem, mantendo a correspondência de cada serviço. Cada SS tem seu próprio link para o acompanhamento. A unificação é visual e usa os acompanhamentos abertos e autorizados do fornecedor, preservando registros e históricos individuais.

No formulário **Registrar visita ao fornecedor**, o campo **Fornecedores** permite digitar o nome ou CNPJ, com ou sem pontuação, para localizar e selecionar um fornecedor da carteira autorizada. A lista exibe o CNPJ para distinguir nomes iguais, mantém a seleção após erros de validação e permite limpar ou trocar o fornecedor. O envio continua usando a seleção validada no servidor. Sem JavaScript, o seletor nativo permanece disponível.

O botão **Entregas do dia** aparece no cabeçalho do Monitoramento e abre `/operafrota/veiculos/entregas-do-dia/`. A página mostra somente entregas confirmadas pelo usuário no dia atual do fuso do sistema. Previsão de conclusão e data da próxima ação não confirmam uma entrega. Os filtros de placa/SS, Região → Técnico → Fornecedor e Segmento preservam a carteira autorizada. Total, RAC, GF e ASSINATURA contam placas distintas em todas as páginas. Cada placa conta uma vez, usando a confirmação mais recente entre as SS que atendem aos filtros e à carteira. Entregas já confirmadas continuam no total do dia se o acompanhamento for encerrado ou sair da base; registros ou veículos excluídos permanecem fora. A ordem inicial segue o horário de confirmação, do mais recente ao mais antigo; A–Z/Z–A continua ordenando por fornecedor. Aplicar ou limpar filtros retorna à primeira página.

No formulário de atualização da placa, **Confirmar entrega** salva os dados preenchidos, registra a confirmação no histórico e inclui a placa em Entregas do dia. O comentário é opcional nessa ação; sem comentário, o histórico recebe **Entrega confirmada.**. Registrar atualização continua exigindo comentário. A mesma placa/SS só gera uma confirmação por dia; repetir a requisição não duplica histórico nem contagem. A ação exige a permissão existente de atualização e respeita a carteira, CSRF e o retorno ao histórico e aos filtros.

A **primeira importação confirmada do dia seguinte**, separadamente por arquivo RAC ou GF, confere a placa e a SS da confirmação. ASSINATURA usa o arquivo GF quando está presente nele. Se a mesma placa e SS permanecerem abertas e presentes com o mesmo status, o histórico recebe **Prorrogada** e o pedido de atenção à tratativa, e o Monitoramento mostra **Prorrogado** junto à placa. Reenvios no mesmo dia da confirmação e arquivos posteriores à primeira importação do dia seguinte não criam esse alerta. Prévia e recuperação de arquivos antigos também não o criam. Sem importação no dia seguinte, não é inventada uma conferência de outra data. Alterar o status remove a marcação atual e preserva o histórico. A anotação automática tem origem Importação e não atualiza a data do último contato humano nem a produtividade de acompanhamento.

A migration `tracking.0013_delivery_confirmation` acrescenta o registro auditável por placa/SS e dia, sem transformar previsões ou históricos antigos em entregas confirmadas. A rotina existente de início faz backup e aplica a migration.

No **Monitoramento** e em **Entregas do dia**, clicar em qualquer coluna ou espaço da linha da placa abre o histórico daquele acompanhamento. A linha indica a ação pelo cursor e pelo destaque; o link da placa permanece acessível pelo teclado e mantém a navegação nativa com Ctrl/Cmd ou botão do meio. Arrastar para selecionar texto na linha não abre o histórico. Sem JavaScript, os links da placa e de todos os status continuam disponíveis.

O endereço completo da lista acompanha os links do histórico e do formulário de atualização. Depois de **Registrar atualização**, a tela mostra o histórico atualizado com a informação mais recente primeiro. **Voltar** no histórico retorna à lista com pesquisa, Região, Técnico, Fornecedor, Segmento, ordenação e página preservados. O retorno do formulário abre o histórico, inclusive após erro de validação. Inverter a ordem do histórico preserva a origem; o fluxo funciona sem JavaScript e mantém o contexto separado entre abas. Também aceita as origens Entregas do dia e detalhes do fornecedor. O servidor valida as rotas locais e o prefixo `/operafrota/`; entradas sem origem válida retornam ao Monitoramento.

No histórico de **RAC e ZARP**, o cartão mostra abaixo de **Tempo parado**, nesta ordem: **Modelo** completo, **Odômetro** em km, **Teve reboque?**, **Idade (Dias)**, **Desativar?**, **Fipe**, **Situação Anterior** e **Situação Atual**. **Situação Atual** lê a coluna **Situação** da planilha; o cabeçalho antigo **Situação Atual** continua aceito quando não existe **Situação**. **Desativar?** lê a coluna **Desativar?**, mantendo o cabeçalho antigo **Desativado** como alternativa quando não existe **Desativar?**; sim/S mostra **Sim**, não/N mostra **Não** e ausência mostra **—**. A mesma leitura é aplicada na recuperação dos arquivos confirmados já salvos. Os demais valores vêm das colunas correspondentes da planilha confirmada. Reboque usa exclusivamente **Teve Reboque?**: sim/S mostra **Rebocado**, não/N mostra **Não** e ausência mostra **—**. Zero de odômetro, idade ou Fipe é preservado; ausência não é transformada em zero. Fipe mantém o texto ou número informado no arquivo, incluindo códigos com zeros iniciais e valores com moeda, sem pressupor que seja um preço. Situação Anterior/Atual são dados importados separados da etapa e do status alterados manualmente no acompanhamento.

A migration `tracking.0011_episode_rac_vehicle_details` acrescenta os campos importados por placa/SS, preservando o odômetro original e os demais dados existentes. Prévias não mudam esses valores; confirmar uma nova planilha atualiza ou limpa os campos opcionais correspondentes. A rotina de início recupera os campos pelos XLSX confirmados ainda salvos, com as mesmas conferências de sincronização, placa/SS, fornecedor e região. Comentários, responsáveis, previsões e atualizações manuais ficam preservados durante essa recuperação. Os campos reconhecem acentos, espaços e sublinhados dos cabeçalhos, e o cartão mantém a carteira autorizada. GF e ASSINATURA não exibem esse bloco adicional.

Na coluna **Status**, passar o mouse ou focar pelo teclado sobre **qualquer status**, incluindo **PEÇAS**, exibe o mesmo balão com o comentário completo do **último histórico daquele acompanhamento**. A consulta usa data e ID do registro para desempate; não reaproveita comentários de outra SS nem uma descrição antiga quando há atualização mais recente. Sem histórico ou descrição, o balão informa essa ausência. O texto é exibido de forma literal, com quebras de linha, sem interpretar HTML, e pode ser rolado quando longo. Escape ou um toque fora fecha o balão. Clicar ou tocar no status abre o histórico da placa, assim como o restante da linha. Sem JavaScript, o texto continua disponível na dica nativa do navegador. O balão de PEÇAS mantém o mesmo estilo, conteúdo e comportamento.

No canto direito do cabeçalho da tabela, junto de Previsão, o controle **A/Z** ordena pelo nome do **Fornecedor** em **A–Z** ou **Z–A**, considerando acentos e maiúsculas/minúsculas. A ordenação é aplicada antes da paginação, preserva os filtros e também se aplica ao CSV. Dentro de um mesmo fornecedor, mantém a prioridade por dias BI e desempate estável por placa/SS. Trocar a ordem ou aplicar filtros retorna à primeira página; a seleção fica preservada ao trocar de página ou reaplicar filtros. Sem JavaScript, selecione a ordem e use Filtrar. A opção Padrão mantém a prioridade por dias BI. Acompanhamentos sem fornecedor ficam no fim tanto em A–Z quanto em Z–A.

Na coluna **Placa / Modelo**, o modelo aparece abaixo da placa com até 10 caracteres, sem cortar o valor completo no cadastro (disponível ao passar o cursor). A SS continua na busca, nos detalhes e no CSV. Ao lado de RAC aparece o código numérico da **Situação** do veículo informado na planilha, incluindo 24, 26, 34, 36 e 87; esse código é separado da etapa do acompanhamento. **REBOQUE** aparece ao lado da situação quando a coluna **Teve Reboque?** da última planilha confirmada contém **S** (também aceita Sim e o cabeçalho `TEVE_REBOQUE`). As colunas `REBOQUE` e `Pendente Reboque` não são usadas para essa indicação; **N**, Não, vazio ou ausência de Teve Reboque? deixam a etiqueta ausente. O cabeçalho é localizado pelo nome, mesmo na coluna AD ou em outra posição. As colunas opcionais aceitam variações de acentos, espaços e sublinhados, como `SITUAÇÃO_DO_VEÍCULO`. Uma nova confirmação atualiza o modelo não vazio e os indicadores; sem situação/reboque informados, os indicadores ficam ausentes. A atualização das bases salvas também relê Teve Reboque? da última planilha confirmada para corrigir etiquetas existentes.

ASSINATURA é o nome exibido nas listas, formulários, detalhes, filtros, prévias, bases comparadas e CSV. O código interno `MEOO` é mantido para preservar os vínculos dos veículos e snapshots existentes. Os filtros e as planilhas aceitam `MEOO`, `MEO` e `ASSINATURA` para esse segmento.

**Placas por fornecedor**, ao lado de Monitoramento, abre `/operafrota/fornecedores/quadro/`. Os quadros agrupam a rede autorizada por região e ramo de atividade, com RAC, GF, ASSINATURA, total e placas incluídas/entregues. “Entregues” significa placas que saíram da base em relação à anterior. Regiões restringem as opções de ramo; os dois filtros aceitam seleção múltipla com busca e remoção individual. A região das placas vem do BI. Somente fornecedores com placas no recorte atual aparecem nos quadros. Linhas sem placas em RAC, GF e ASSINATURA são omitidas, inclusive fornecedores que aparecem somente na base anterior; regiões, ramos e opções de filtro sem placas atuais também são omitidos. O histórico continua preservado para calcular as movimentações dos fornecedores que permanecem. Ramo ou fornecedor ausentes na base atual são identificados. O total geral e o total de cada região contam placas únicas, mesmo quando há várias SS ou alocações em mais de uma linha.

**Evolução dos fornecedores**, na navegação principal entre **Placas por fornecedor** e **Fornecedores**, abre `/operafrota/fornecedores/evolucao/` com destaque próprio de aba ativa. O acesso pela aba ou pelo atalho no cabeçalho de Placas por fornecedor recebe as regiões selecionadas nessa tela. A página tem semana de segunda a domingo, mês de referência e filtros múltiplos de Região, Técnico, Fornecedor e Segmento, com a mesma busca e hierarquia das telas operacionais. No quadro **Movimentação por dia**, **Ver em linhas / Ver em barras** alterna a apresentação no mesmo gráfico, mantendo séries, cores, datas e escala. A escolha é mantida na mesma aba ao aplicar filtros ou navegar entre páginas. As linhas não ligam dias sem comparação; valores zero continuam sendo zero. O gráfico acompanha os temas claro/escuro, e os números permanecem disponíveis na tabela. Mostra recebidos e entregues por fornecedor e dia, gráfico, total semanal de todas as páginas e histórico diário do mês escolhido e do mês anterior. O mês em andamento é parcial, com cobertura visível para distinguir períodos com quantidades diferentes de comparações. A tabela semanal pagina 25 fornecedores; filtros e períodos permanecem nos links.

A evolução usa **o primeiro arquivo RAC e o primeiro arquivo GF confirmados em cada dia**, pela data/hora de confirmação no fuso do sistema, com desempate pelo ID da importação. ZARP está no RAC e ASSINATURA usa o mesmo primeiro GF quando informada nele. Prévias, arquivos cancelados/com erro e confirmações futuras não participam. Envios posteriores no mesmo dia continuam atualizando a base operacional, mas não substituem a primeira base usada nesta evolução. A explicação fica recolhida antes dos filtros e pode ser aberta ou fechada ao clicar em **Primeiros anexos de cada dia**, inclusive pelo teclado e sem JavaScript.

Quando um anexo foi enviado incorretamente, o administrador confirmado pode abrir **Administração → Importar planilha → Histórico de importações**, pesquisar o nome ou número, selecionar as importações e informar o motivo em **Desconsiderar arquivos selecionados**. Confira segmento e data, pois nomes de arquivos podem se repetir. A ação usa IDs explícitos, exige POST com CSRF e registra autor, motivo e horário; não cria uma lista global de nomes proibidos. Uma nova planilha correta pode ter o mesmo nome do anexo desconsiderado.

Uma importação desconsiderada deixa de ser fonte válida. Sua primeira base é removida, liberando o primeiro arquivo válido restante daquele dia, ou a próxima confirmação no mesmo dia. A base operacional diária é recuperada do último arquivo válido arquivado na data, quando disponível, e as diferenças dos dias seguintes são recalculadas. Sem fonte válida completa, a evolução mostra ausência de comparação. Arquivos ausentes não são substituídos por um envio posterior para inventar uma primeira base. O novo upload usa a data real de confirmação; não preenche retroativamente um dia sem arquivo válido.

Placas cuja última sincronização veio exclusivamente do anexo desconsiderado ficam fora do monitoramento até uma nova importação válida; sincronizações válidas posteriores e alterações manuais são preservadas. A ação mantém arquivos originais, acompanhamentos, comentários, cadastros, carteiras e confirmações manuais de entrega. Uma verificação automática de **Prorrogado** produzida pelo anexo incorreto é retirada e recebe uma correção no histórico. Importações desconsideradas não voltam a participar ao reiniciar o serviço ou executar a recuperação de bases. A migration aditiva `imports_app.0003` inclui a situação e a identificação da desconsideração, sem excluir anexos ou registros operacionais.

Acima de **Histórico e comparativo mensal**, **Semanas do mês** apresenta as semanas numeradas do mês selecionado, com período, incluídos, entregues, saldo e cobertura de comparação. As semanas seguem segunda a domingo, limitadas aos dias dentro do mês, para que a soma dos totais corresponda ao histórico mensal. O resumo usa os mesmos filtros e carteira autorizada, em todas as páginas. Dias sem comparação não viram zero; semanas futuras aguardam as datas e semanas incompletas indicam valores parciais.

O movimento do dia **D** compara **a primeira base de D com a primeira base de D+1** e é registrado em **D**. Assim, a diferença entre os arquivos de 28/12 e 29/12 aparece em 28/12; a diferença entre 29/12 e 30/12 aparece em 29/12. O gráfico de barras/linhas, as colunas por fornecedor, os totais semanais, as semanas do mês e os históricos mensais usam essa mesma data inicial. O cabeçalho da tabela informa a data do fechamento como **até 29/12**. Um relatório de segunda-feira fecha o domingo da semana anterior; o de 01/01 fecha 31/12, entrando nos totais de dezembro e do ano anterior.

Os segmentos escolhidos precisam ter primeiras bases completas nos dois dias consecutivos. Sem o primeiro arquivo de D ou D+1, sem detalhamento completo ou antes da confirmação do arquivo seguinte, o resultado é **—**; não se usa um arquivo posterior para preencher a lacuna. Zero representa uma comparação válida sem movimento. O dia atual aguarda a primeira base do dia seguinte, e a cobertura considera somente os dias já encerrados. Semana, mês e mês anterior somam apenas as comparações disponíveis. Várias SS da mesma placa e troca entre segmentos não duplicam a movimentação; transferência de fornecedor conta como entrega na origem e inclusão no destino. O histórico mantém os limites atuais de carteira/técnico e a distribuição da NDE12 pelo CNPJ na primeira base RAC de referência do período. A consulta inclui a primeira base do dia seguinte ao fim de cada período, respeitando o instante atual e a situação válida da importação; não altera anexos, datas de confirmação ou snapshots já gravados.

As primeiras bases são guardadas separadamente em `FirstDailySnapshot` e `FirstDailySnapshotItem`, pela migration aditiva `tracking.0012_first_daily_snapshots`, com o vínculo ao arquivo confirmado. A confirmação grava as placas/SS, região e fornecedor da primeira fonte de cada dia sem alterar esse registro nos reenvios. A base diária existente, usada pelas demais telas, mantém sua atualização normal. A página consulta os dados já salvos, sem reler planilhas ou gravar alterações ao carregar. Um primeiro GF sem ASSINATURA não é complementado por um segundo GF do mesmo dia; a base desse segmento fica indisponível naquele recorte.

O comando existente `operafrota_refresh_bases`, executado no início da atualização, também recupera os primeiros arquivos RAC/GF históricos ainda arquivados. Confere os segmentos, o estoque confirmado e os vínculos de região/CNPJ antes de preencher as novas bases. Arquivo ausente ou incompatível fica indisponível e não é trocado por um envio posterior nem pela última base do dia. A recuperação é idempotente e preserva os acompanhamentos, históricos, cadastros e as bases diárias existentes. Não há reconstrução de datas de entrega física a partir de dias sem arquivo.

As colunas e cartões **GF** e **ASSINATURA** vêm dos itens da última base confirmada e completa de cada segmento, produzida pelo anexo importado como **GF / Gestão de Frotas**. Cada placa conta uma vez por segmento, inclusive quando tem várias SS. A prévia não altera as contagens; confirmar um novo arquivo atualiza a base correspondente. Acompanhamentos manuais e alterações posteriores nos acompanhamentos não modificam esses estoques importados. Uma base completa vazia resulta em zero real; bases legadas sem atribuição completa mantêm os registros atuais autorizados como compatibilidade. RAC continua contando os acompanhamentos atuais abertos e presentes no BI.

GF e ASSINATURA com **Distrital=NDE12** são reunidas ao fornecedor na **NDE2, NDE3 ou NDE4 indicada para o mesmo CNPJ na última base RAC confirmada e completa**. O cadastro do fornecedor não define essa subdivisão. Sem referência RAC completa ou com mais de uma subdivisão para o CNPJ, as placas permanecem em NDE12. Distritos explícitos diferentes de NDE12 e as placas RAC mantêm a região original. A apresentação não altera os episódios nem os itens históricos gravados.

A referência RAC usa o CNPJ visível completo, para que a carteira parcial de placas do usuário não escolha uma subdivisão incorreta; as contagens continuam restritas às placas/SS autorizadas. O link de um fornecedor com NDE12 consolidada abre o Monitoramento pelo CNPJ, incluindo os distritos de origem; as demais linhas mantêm o filtro de região.

As importações gravam região e fornecedor em cada item do snapshot. A movimentação compara a última planilha confirmada de cada dia com a última data anterior disponível por segmento, preservando a atribuição de cada arquivo e contando placas únicas. O mesmo cruzamento atual de CNPJ com a base RAC é aplicado às duas datas de GF/ASSINATURA, evitando entradas/entregas fictícias quando NDE12 passa a ser informada como uma subdivisão explícita. Reimportar no mesmo dia substitui a base daquele dia; não gera uma comparação intradiária. Troca de SS ou de segmento no mesmo fornecedor não conta como entrada/saída. Datas futuras não entram na comparação. Carteira autorizada e exclusão lógica também se aplicam ao histórico.

Ao iniciar o OperaFrota, após backup e migrations, `operafrota_refresh_bases` recupera as duas últimas bases antigas pelos arquivos `.xlsx` confirmados e ainda salvos no armazenamento privado. Confere data, fonte, placas/SS e estoque antes de preencher região/fornecedor. Também preenche modelo, situação do veículo, reboque e os dados adicionais dos detalhes RAC/ZARP das placas atuais quando a última sincronização BI, placa/SS, região e fornecedor correspondem ao arquivo confirmado. Preserva comentários, etapa do acompanhamento, responsáveis, estoque e totais históricos. O comando é idempotente e pode ser executado manualmente com `python -m django operafrota_refresh_bases`. Sem arquivo compatível ou base anterior, a coluna usa `—`, sem estimar zero e sem o antigo painel de mensagens.

O ramo é atualizado pela coluna **Ramo de Atividade** (incluindo `RAMO_DE_ATIVIDADE`) da planilha confirmada mais recente de GF/RAC ou da rede. Planilhas sem essa coluna ou com valor vazio preservam o último ramo conhecido; prévias não alteram o cadastro. A data da fonte impede que uma recuperação antiga sobrescreva um ramo mais recente. As variações de escrita conhecidas são agrupadas na exibição, nesta ordem: **FUNILARIA/PINTURA**, **OFICINA MECANICA**, **CONCESSIONARIA**, **INTERNALIZAÇÃO**, **CENTRO DE MANUTENÇÃO**, **SERVIÇO DE VIDRO**, **CHAVEIRO**. Os dois primeiros e os dois seguintes formam pares no computador; Centro de Manutenção ocupa uma linha, seguido de Vidro e Chaveiro. Outros ramos ficam depois. Dentro de cada quadro, fornecedores são ordenados pelo maior total de placas, com desempate pelo nome.

Após confirmar uma nova base, o Monitoramento padrão mostra somente acompanhamentos abertos e presentes na última importação do respectivo segmento (`bi_present=True`). Placas/SS que saíram da base deixam a fila de tratamento, o CSV, os contadores e as opções de filtro. Os acompanhamentos, comentários e anexos permanecem armazenados; os detalhes e a consulta histórica (`finalizada=1`) continuam sujeitos à carteira autorizada. Se uma placa/SS ainda aberta voltar à base, o mesmo acompanhamento volta ao Monitoramento com seu histórico. Gerar a prévia do Excel não altera a fila: a atualização ocorre ao confirmar a importação.

O resumo **Total / RAC / GF / ASSINATURA** aparece sempre no Monitoramento e na Visão Geral do Painel do Gestor, inclusive sem fornecedor selecionado, sem filtros ou sem resultados. Os números consideram a carteira autorizada e todos os filtros aplicados, antes da paginação. Pesquisa por placa/SS também restringe os totais no Monitoramento. Cada placa conta uma vez, mesmo com várias SS, e resultados vazios exibem zero em todos os segmentos. Acompanhamentos ou veículos excluídos ficam fora das contagens.

Os cartões de placas anteriores, atuais, entradas, saídas e variação respeitam a combinação de região, técnico, fornecedor e segmento. A base anterior é a penúltima importação de cada segmento, escolhida por sua própria data; GF, RAC e ASSINATURA não precisam ter sido importados no mesmo dia. As placas/SS salvas nessa base são cruzadas com os episódios visíveis da carteira atualmente cadastrada, incluindo episódios encerrados ou ausentes do BI para não perder as saídas. Esse cruzamento usa a atribuição atual de região, técnico e fornecedor; não afirma reconstruir quem era o responsável na data antiga. Episódios excluídos e fora da carteira não autorizam registros históricos.

“Placas atual” conta placas únicas nos episódios ativos e presentes no BI após os filtros; “Placas anterior” conta as placas únicas da base anterior nesse mesmo recorte da carteira. Entradas são as placas atuais ausentes na anterior; saídas são as anteriores ausentes na atual; variação é atual menos anterior. Uma placa com várias SS conta uma vez nesses cartões. Criticidade também usa uma placa por vez, considerando seu maior tempo parado, e prazo vencido não duplica a placa. O segmento histórico vem da base salva, mesmo se o veículo tiver mudado de segmento; sem filtro de segmento, a união das placas evita contar uma transferência duas vezes. A tabela de produtividade também conta placas únicas por técnico, conforme as regras abaixo.

Em **Criticidade da carteira**, **Baixa**, **Média**, **Alta** e **Grave** são links para o Monitoramento e preservam Região, Técnico, Fornecedor e Segmento, incluindo seleções múltiplas. Usam o tempo parado importado: menos de 20, de 20 a 29, de 30 a 59 e a partir de 60 dias. A classificação considera o maior tempo entre as SS visíveis da placa no recorte atual; uma SS de outra carteira ou fora dos filtros não altera essa classificação. O Monitoramento mostra as SS dessa faixa das mesmas placas do cartão, identifica a criticidade aplicada e permite removê-la mantendo os demais filtros. A faixa permanece ao filtrar, ordenar, paginar, abrir o histórico e exportar CSV; **Limpar** remove todos os filtros. Os links também funcionam pelo teclado e sem JavaScript, mantendo as cores e o formato dos cartões.

Não há estimativa nem distribuição proporcional dos totais globais. Sem duas bases ou sem os detalhes completos da base anterior de um segmento necessário ao recorte, os cartões históricos mostram `—` com a indicação de falta de histórico, e as placas atuais continuam filtradas. Uma base anterior vazia, mas completa, resulta em zero real. Os detalhes já existentes são aproveitados sem reimportação ou migração de banco. O cartão “Placas anterior” vem antes de “Placas atual”, sem subtítulos nos seis indicadores da Visão Geral. As datas comparadas aparecem acima deles; visitas e NPS continuam seguindo a carteira filtrada.

Os demonstrativos de etapas introduzidos pelos PRs #40–#43 foram revertidos. As migrations `tracking.0009_episode_bi_secondary_stage` e `tracking.0010_episode_bi_primary_stage`, com seus campos legados, são mantidas para preservar os dados já gravados e a dependência da migration `0011`, usada pelos detalhes RAC/ZARP. Esses campos não são exibidos no painel nem atualizados pela importação/recuperação. As reversões não exigem rollback de migrations ou remoção de dados.

Na aba Produtividade, as colunas são **Técnico, Placas, Placas atualizadas hoje, Pendentes, No prazo, Prazo vencido, Quant. Fornecedores e Visitas 30 dias**, nessa ordem. “Quant. Fornecedores” é a quantidade de fornecedores distintos com placas no recorte atual do técnico; placas sem fornecedor não aumentam essa coluna. Os números e seus cabeçalhos são centralizados, e os nomes dos técnicos ficam à esquerda. Não são exibidas as antigas colunas “Não monitorado” e “% atuação no prazo”.

Cada placa conta uma vez por técnico. Uma atualização em qualquer SS da placa no dia local conta como placa atualizada; pendentes são as demais placas desse técnico. Para os prazos de monitoramento, uma SS vencida prevalece; sem vencimento, uma SS não monitorada impede que a placa seja considerada no prazo. Visitas contam os registros dos fornecedores do recorte no intervalo já usado pelo painel, de hoje menos 30 dias até hoje, incluindo as datas-limite e excluindo datas futuras. Mais placas ou SS do mesmo fornecedor não multiplicam suas visitas. Placas atuais e métricas de produtividade consideram somente episódios abertos, presentes no BI e visíveis ao usuário.

Na aba **NPS / Fornecedores**, os filtros **Ano** e **Mês** compartilham o formulário de região, técnico, fornecedor e segmento. O padrão é o ano vigente no calendário local e todos os meses. O seletor de ano aceita somente esse ano, renovado automaticamente na virada; meses fora de 1–12 ou anos diferentes retornam validação sem consultar outro período. Os dados de anos anteriores e futuros não aparecem nessa aba. Os controles de período permanecem ao aplicar os filtros operacionais ou trocar de aba; Limpar restaura todos os meses do ano vigente. A seleção de período se aplica ao NPS e aos cartões de visitas dessa aba, sem alterar os indicadores de placas ou produtividade.

O NPS tem **uma linha por CNPJ**, mesmo com vários meses, placas, SS ou distritos. O CNPJ é exibido formatado; nomes iguais com CNPJs distintos continuam separados. O recorte é o conjunto de fornecedores dos episódios ativos, presentes no BI e autorizados após a combinação dos quatro filtros operacionais. O distrito exibido vem desses episódios filtrados, reunindo os distritos quando necessário. Cada linha soma as respostas mensais do período e calcula `100 × (promotores − detratores) / respostas` com arredondamento decimal. Resumos legados sem categorias completas usam seu NPS mensal ponderado pelo número de respostas. Não se faz média simples dos meses nem se somam novamente as respostas individuais que já formaram os resumos. Sem volume ou sem informação suficiente de nota, o NPS aparece como `-`, sem descartar respostas silenciosamente. A consolidação não tem o antigo corte de 500 registros mensais.

Os cartões de oficinas visitadas, pendentes e cobertura no NPS seguem o mesmo mês/ano e a carteira selecionada. Uma oficina visitada conta uma vez por CNPJ no período; visitas de anos anteriores ou em datas futuras não são contadas. As importações e os registros históricos permanecem armazenados: o limite de ano é da visualização dessa aba.

As novas senhas usam PBKDF2; os formatos antigos PBKDF2/PBKDF2-SHA1/scrypt continuam verificáveis. Não há seed automático, criação de alunos/usuários fictícios ou redefinição automática de perfis existentes.

## Atualizar o botão e a página do portal

Se o menu ainda não mostra OperaFrota e `/operafrota` retorna “Conteúdo não encontrado”, confira a saída do Console. Um erro de preparação do SQLite antes do build interrompe uma sequência encadeada com `&&` e deixa a imagem anterior do portal em execução.

Atualize primeiro o portal, independentemente da preparação do OperaFrota. No Console web da VPS:

```bash
cd /opt/edson-oficina &&
git pull --ff-only origin main &&
bash scripts/hostinger.sh build &&
bash scripts/hostinger.sh start
```

Ao concluir, o botão OperaFrota aparece entre Academy e Doar via Pix. Ele faz navegação de página completa para `/operafrota/`, permitindo que o Caddy entregue o Django quando ativado. Antes da ativação, a página do portal informa “Instalação em preparação”. Essa etapa não depende do arquivo SQLite do OperaFrota nem de SMTP.

Se o Console mostrar `[Errno 2] No such file or directory: '/opt/operafrota-original'`, o banco ainda não está no caminho usado no comando de instalação. No PowerShell do computador, dentro da pasta do banco original, copie uma versão consistente do SQLite para a área privada da VPS:

```powershell
ssh root@189.24.33.119 "mkdir -p /opt/operafrota-original && chmod 700 /opt/operafrota-original"
scp .\db.sqlite3 root@189.24.33.119:/opt/operafrota-original/db.sqlite3
```

Use um snapshot consistente ou feche o sistema local antes de copiar. Não execute `owner` até concluir `prepare` e `start`: ele precisa da configuração privada e do container em execução. A preparação recusa banco ausente e não cria uma base vazia automaticamente.

## Configurar o envio de confirmação por Gmail

Se a tela mostrar “Confirmação por e-mail indisponível”, o serviço SMTP pode estar ausente ou ter recusado a conexão/autenticação. A aplicação mantém a exigência de confirmação real do endereço Localiza.

Depois de instalar o OperaFrota, gere uma [senha de app Google](https://myaccount.google.com/apppasswords) na conta Gmail pessoal remetente, com a verificação em duas etapas ativada. Ela é diferente da senha normal do Gmail e da senha de acesso ao OperaFrota. Digite-a somente no Console da VPS.

```bash
cd /opt/edson-oficina &&
git pull --ff-only origin main &&
bash scripts/operafrota.sh email
```

Escolha `1` (Gmail), informe seu Gmail pessoal completo como remetente, pressione Enter para usar o mesmo endereço no campo remetente e cole a senha de app uma única vez. O formato de 16 caracteres é validado antes de salvar, e os espaços entre grupos são removidos. A senha fica oculta. O comando usa `smtp.gmail.com:587` com STARTTLS, aplica a configuração ao container e verifica conexão/autenticação. A opção `2` usa uma caixa Hostinger já criada (`smtp.hostinger.com:465`, SSL); a opção `3` permite informar outro SMTP.

A configuração fica exclusivamente em `.cache/hostinger/operafrota.env`, com permissão `600` e backup privado anterior. O valor `OPERAFROTA_SMTP_SECRET_B64` codifica os campos para impedir que caracteres de senha sejam interpretados pelo Compose; **continua sendo um segredo**, não é criptografia. Não o publique. Banco, identidades, perfis e `.env` do portal não são alterados. A configuração dedicada tem prioridade sobre o SMTP compartilhado já existente no `.env` do portal; sem ela, a configuração anterior continua funcionando.

Para repetir somente o diagnóstico, sem enviar mensagens:

```bash
bash scripts/operafrota.sh email-check
```

Se uma tentativa anterior mostrou “As senhas não conferem. Configuração mantida”, a nova chave não foi salva e o container continuou usando a configuração anterior. A opção Gmail agora recebe a chave uma vez; outras opções SMTP continuam pedindo confirmação. Uma chave Gmail com formato inválido mantém o arquivo privado anterior intacto.

O diagnóstico não imprime credenciais, não envia e-mails, não confirma contas e não redefine senhas de acesso. Ele distingue configuração ausente, falha de autenticação e falha de TLS/conexão. Após o diagnóstico passar, entre novamente em `/operafrota/acesso/entrar/` com o endereço Localiza e a senha exclusiva do OperaFrota: essa solicitação envia o link de confirmação. A conexão SMTP aceita não garante entrega; confira também a caixa de entrada e o lixo eletrônico do destinatário.

## Enviar confirmações aos usuários pendentes

Cada usuário confirma somente o próprio e-mail; o acesso de uma pessoa não depende das confirmações dos demais. O status **Ativo** na lista de usuários é independente dessa confirmação.

Para solicitar os links individuais das contas ativas ainda não confirmadas, execute no Console da VPS:

```bash
cd /opt/edson-oficina &&
git pull --ff-only origin main &&
bash scripts/operafrota.sh confirmations
```

O comando usa o SMTP configurado do OperaFrota e a URL HTTPS do domínio da VPS. Ignora e-mails fora do domínio exato Localiza, endereços duplicados, contas inativas e contas já confirmadas. Uma solicitação ainda válida não é repetida. Cada mensagem contém apenas o link da própria conta, com validade de 30 minutos; não há confirmação automática, troca de senha, ativação ou atribuição de perfil.

Os limites existentes de envio são preservados. Ao atingir o limite, o comando informa que deve ser repetido depois; contas ainda não contatadas têm prioridade no próximo lote. Falhas SMTP interrompem o lote e mostram somente o tipo do erro. O resumo informa o total encaminhado, os já confirmados, as solicitações ainda válidas e os cadastros para revisar; links e tokens não são impressos.

Esse comando passa o script do repositório por stdin ao container em execução. Não precisa recompilar a imagem nem reiniciar a aplicação para esse envio.

## Instalação na Hostinger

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

A cópia consistente do SQLite fornecido passou pelas migrations com todos os módulos originais e pela verificação de integridade. As linhas das tabelas originais de negócio, usuários, grupos e atribuições de permissões permaneceram idênticas. O arquivo fornecido permaneceu intacto.

Os 37 testes de autenticação/preparação/e-mail usam banco descartável e e-mail em memória:

```bash
PYTHONPATH=integrations/operafrota DJANGO_SETTINGS_MODULE=integration_tests.settings .cache/operafrota/venv/bin/python -m django test integration_tests --noinput
```

Os 106 testes funcionais usam todos os módulos reais recebidos. Cobrem as regressões fornecidas, GF/RAC, carteiras, alterações, exportações, fotos privadas, preservação do administrador e as novas importações de rede/NPS. Verificam colunas acentuadas, NDE, responsáveis manuais, duplicação, meses separados, notas inválidas, CNPJ numérico/formatado, rollback de falhas e acesso restrito ao administrador. Também cobrem o filtro de técnico nas duas telas, nomes importados, ausência de responsável, combinações de filtros, totais históricos, aba ativa, paginação, CSV e limites da carteira. A gestão de usuários verifica edição, perfis múltiplos, nomes livres, preservação de senhas/privilégios, mudança de e-mail, revogação de confirmação, exclusão com CSRF, histórico arquivado, proteção administrativa e auditoria. Não existe substituto de `operations` nos caminhos desses testes.
```bash
PYTHONPATH=integrations/operafrota/project:integrations/operafrota DJANGO_SETTINGS_MODULE=functional_tests.settings .cache/operafrota/venv/bin/python -m django test functional_tests --noinput
```

Login, painel, histórico e fornecedores foram verificados por navegador com dados sintéticos. A Administração, o upload real de Excel e a visualização do NPS também passaram no computador e no celular; as telas de Administração e importação passaram na verificação automatizada WCAG A/AA usada nesses testes.

O filtro de técnico no painel e no Monitoramento passou no computador, tablet e celular, incluindo filtros combinados, permanência na aba Produtividade, limpeza, ausência de resultados e CSV. Essas duas telas filtradas também passaram na verificação automatizada WCAG A/AA, sem erros de JavaScript ou transbordamento horizontal da página.

A gestão de usuários passou no navegador no computador, tablet e celular: lista, edição, perfis, ativação/desativação, cancelamento e confirmação da exclusão e bloqueio por carteira vinculada. Lista, edição e confirmação também passaram na verificação automatizada WCAG A/AA, sem erros de JavaScript ou transbordamento horizontal da página. Foram usadas somente contas e dados sintéticos.

O novo layout passou em 13 telas nos temas claro e escuro, no computador, tablet e celular, incluindo login, preferência persistida, abas, filtros e CSV. A verificação automatizada WCAG A/AA não apontou violações nas telas verificadas; também foram conferidos largura da página, erros de JavaScript e funcionamento sem armazenamento do navegador. Os testes funcionais e os 32 de acesso/preparação/e-mail passaram após a troca do layout.

A imagem de produção Docker foi construída e executada sem root, com a fonte completa somente para leitura e banco descartável. Passaram migrations, estáticos locais, rotas com `/operafrota`, cookies seguros, PBKDF2, login/logout/importações com CSRF, admin nativo, idempotência do NPS, saúde do banco e recusa de cadastro sem SMTP.

Os testes de SMTP também cobrem caracteres especiais na senha, gravação atômica, backup privado, preservação dos dados existentes, configuração TLS/SSL e mensagens de erro sem credenciais. As conexões externas são simuladas nesses testes; a verificação da conta real é executada pelo comando na VPS.

Os testes não enviam e-mails reais nem alteram o banco corporativo. A entrega SMTP, o acesso público com HTTPS e o funcionamento na VPS devem ser conferidos no ambiente de destino após a instalação ou atualização.

Os 11 testes do perfil administrativo reproduzem uma conta ativa no grupo `ADMINISTRADOR`, sem privilégios técnicos de superusuário. Verificam login, menu, todas as telas administrativas, atribuição pelo editor, gestão de contas, prévia/confirmação de BI e importações reais de rede/NPS em banco sintético. Também verificam confirmação de e-mail, inatividade, revogação do perfil, CSRF, bloqueio de gestores/grupos parecidos e proteção dos superusuários.

No navegador, uma conta sintética com esse perfil e sem superusuário passou por login, menu administrativo, criação/edição/exclusão de usuários e prévia/confirmação de importação BI no computador e no celular. Senhas, identidades e contas reais não foram alteradas nesses testes.

Os cinco testes do envio em lote usam somente banco descartável e e-mail em memória. Verificam destinatários individuais, contas ativas, domínio Localiza, duplicados, confirmações existentes, links recentes, idempotência, limites e prioridade do próximo lote. Também conferem o prefixo `/operafrota/`, recusa sem SMTP e falhas sem exibir tokens ou credenciais. Nenhum e-mail real é enviado nesses testes.

Dez testes de herança verificam segmento, região, técnico e fornecedor, CNPJ com nomes duplicados, busca livre sem acentos, consultas inválidas, limites da carteira, escopos BI/abertos/finalizados, rótulos escapados, relações sem duplicação e episódios sem fornecedor. Os testes usam somente dados sintéticos.

No navegador, os filtros passaram nas duas telas e nos dois temas em larguras de 1440, 1024 e 390 px. A verificação cobre busca além das primeiras 100 opções, herança, preservação e limpeza de escolhas, nomes sem acentos, CNPJ, navegação por teclado, CSV, aba ativa e formulário sem JavaScript. As análises automatizadas de acessibilidade WCAG A/AA não encontraram violações nos estados verificados, incluindo listas abertas. O manifesto de arquivos estáticos também foi validado com os nomes versionados e o prefixo de produção `/operafrota/`.

Doze testes do histórico filtrado comparam os registros de placas, em vez de reutilizar totais globais: herança dos quatro filtros, carteiras restritas e atribuições diretas, saídas encerradas/ausentes do BI, exclusões, SS distintas, placas sem duplicação, criticidade, transferências, datas independentes por segmento, mudança de responsável, histórico incompleto e base vazia. Também fazem duas importações XLSX reais no banco de teste e conferem os cinco indicadores calculados. No navegador, os seis cartões e a mudança dos recortes passaram nos dois temas, em computador e celular, preservando a aba e sem erros JavaScript ou transbordamento da página. Todos os dados dessas verificações são sintéticos.

Seis testes de produtividade verificam placas únicas com várias SS, atualização no dia local, pendências, prioridade dos prazos, fornecedores distintos, visitas sem multiplicação, filtros combinados, carteira autorizada e ausência de fornecedor. Episódios inativos e o estado vazio também são cobertos. A conferência no navegador valida a ordem das oito colunas e seus valores nos dois temas, no computador e no celular, com filtros aplicados e aba preservada.

Treze testes do período NPS verificam a consolidação anual/mensal por CNPJ, ponderação exata por categorias, resumos legados, nomes iguais, distritos múltiplos, carteira restrita, ausência de notas, anos excluídos, validação, renovação automática do ano, filtros operacionais, visitas e mais de 500 fornecedores sem truncamento. No navegador, a aba NPS passou nos dois temas em 1440, 1024 e 390 px, com aplicação conjunta do período e dos filtros herdados, mudança de segmento, preservação da aba, limpeza, período inválido e controles sem JavaScript. As análises WCAG A/AA não encontraram violações nos estados verificados. Os testes usam somente contas, bancos e respostas sintéticos.
