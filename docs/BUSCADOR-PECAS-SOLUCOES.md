# Buscador Inteligente de Peças e Soluções Automotivas

## Arquitetura preservada

Next.js 16 com App Router, React 19, TypeScript e Prisma 7 com adaptador PostgreSQL. A rota pública existente é `src/app/[section]/page.tsx`; o caso `pecas` renderiza o formulário cliente. Os handlers técnicos/comerciais ficam no servidor e o endpoint unificado os orquestra sem HTTP de retorno ao próprio site. A produção usa Docker Compose/Caddy na Hostinger; os arquivos legados do Render continuam presentes. Não foram trocadas tecnologias, rotas, autenticação, esquema ou migrações.

## Interface e rotas

A página `/pecas` mantém o cabeçalho, a identidade, os menus e a estrutura existentes. Seu título agora é “Buscador Inteligente de Peças e Soluções Automotivas”. Há **um único formulário** com a pergunta “O que você procura para seu veículo?”, o botão “Pesquisar”, sugestões, filtros opcionais, histórico e limpeza da consulta.

A pesquisa alimenta **PEÇAS | TODOS | IMAGENS | VÍDEOS | DIAGNÓSTICO | ESQUEMAS | CÓDIGOS | MANUAIS**, nessa ordem. A barra aparece depois da pesquisa, permite teclado e rolagem horizontal no celular. TODOS prioriza a resposta técnica e reúne ofertas, fontes e mídia. PEÇAS mostra os anúncios e links de compra. O formulário de ofertas antigo é reutilizado em modo de resultados, sem gerar um segundo formulário na tela.

O antigo bloco técnico independente e a biblioteca de cards educativos retirados pelo proprietário não voltaram. A rota `/pesquisa-automotiva` continua redirecionando para `/pecas`. Conteúdos educativos e catálogos das outras páginas continuam disponíveis. Nada foi excluído do banco.

`auto` e `auto_*` conservam os filtros técnicos. `auto_tab` guarda a aba escolhida e `auto_image` o tipo de imagem. `offer_sort`, `offer_store`, `offer_brand`, `offer_condition`, `offer_min`, `offer_max`, `offer_photo` e `offer_confirmed` guardam ordenação e filtros comerciais, inclusive após recarregar ou compartilhar o link. Uma nova pesquisa limpa esses controles; a restauração por URL os preserva. `buy`, `carBrand`, `carModel`, `carYear`, `carEngine`, `partCode` e `buyPage` mantêm compatibilidade com URLs antigas de ofertas. Trocar abas conserva o estado local, inclusive os filtros comerciais. Histórico local é optativo; histórico de conta exige autenticação, validação de origem para gravação/exclusão e isolamento por usuário.

## Serviços e carregamento progressivo

`GET /api/automotive-search/unified` recebe `q`, `brand`, `model`, `year`, `engine`, `code`, `source` e os controles:

| Parâmetro   | Valores                                                                          |
| ----------- | -------------------------------------------------------------------------------- |
| `offerPage` | 1 a 5                                                                            |
| `scope`     | `all`, `technical`, `commercial`                                                 |
| `stream`    | `0` (JSON) ou `1` (NDJSON progressivo)                                           |
| `tab`       | Os oito nomes das abas; indicação de apresentação                                |
| `category`  | `all`, `images`, `videos`, `diagnosis`, `diagrams`, `codes`, `manuals`; opcional |
| `sort`      | `relevance`, `low`, `high`, `brand`, `total`                                     |

O formulário pede `stream=1`. O servidor envia primeiro a interpretação/consulta e depois cada resultado técnico ou comercial assim que ele termina, encerrando com `complete`. Uma categoria não espera a conclusão da outra. O cliente consome os eventos progressivamente, mostra carregamento separado e preserva dados já recebidos se a conexão cair. Fontes técnicas independentes também são consultadas em paralelo, com timeout próprio. Consultas obsoletas são canceladas no cliente; a geração impede que respostas antigas sobrescrevam a atual. Uma consulta externa já iniciada pode continuar no servidor para alimentar o cache compartilhado.

A tentativa novamente de pesquisa técnica usa apenas essa categoria. Paginação/repetição comercial usa `scope=commercial`, sem repetir a pesquisa técnica. Uma aba com resultados já recebidos não dispara outra chamada. Se a categoria estiver vazia e houver um provedor configurado, a primeira visita faz uma consulta técnica específica com `category`, preservando termo, veículo, OEM e filtro de fonte. Imagens consultam apenas o adaptador de imagens, vídeos apenas o YouTube e as demais categorias apenas a busca web, com termos apropriados. O complemento não repete ofertas nem grava outra pesquisa no histórico. Resultados adicionais são deduplicados e aproveitados nas outras abas. Falhas têm estado próprio e nova tentativa; buscas obsoletas são abortadas e não contaminam uma nova consulta. Cache e coalescência existentes continuam valendo. Respostas técnicas com falha temporária de um provedor ou da IA não são armazenadas em cache, para permitir recuperação imediata. `sort` organiza a página recuperada, não todas as ofertas da internet.

A intenção inicial usa regras para compras, aprendizado, diagnóstico, imagens, vídeos, DTC, especificações e manuais. Quando a IA está configurada, a resposta estruturada também classifica a intenção; ela só muda a aba inicial se o usuário ainda não tiver escolhido outra. Um DTC isolado, inclusive com veículo no texto, não determina uma peça para compra. OEM sozinho pode preencher o termo da busca sem inferir veículo.

## Catálogo de veículos

`/api/vehicle-catalog` consulta exclusivamente a API pública FIPE Parallelum: `https://parallelum.com.br/fipe/api/v1/carros/marcas`, com seus segmentos de modelos, anos e detalhes. Marca/modelo são pesquisáveis. Selecionar marca limpa dependentes e carrega modelos; modelo carrega anos; ano pode oferecer a descrição exata da versão/combustível retornada pela fonte. Não há lista fictícia de motorizações.

A FIPE não substitui um catálogo de aplicação OEM e pode não separar cilindrada e versão. O campo motor/versão permite selecionar a identificação disponível e também aceita texto manual. Sem resposta da API, os campos continuam utilizáveis manualmente; não são criadas opções de modelo/ano/motor. Há validação de hierarquia/IDs, cache de seis horas, coalescência, limite local e timeout de seis segundos. A seleção do veículo refina a consulta e **não certifica compatibilidade da peça**.

## Configuração de produção

A produção atual é a VPS Hostinger em `https://edson-oficina.tech`. Preserve os contêineres e o banco PostgreSQL existentes. Consulte [HOSTINGER.md](./HOSTINGER.md) e use o `.env` privado da VPS; as configurações abaixo também são compatíveis com instalações legadas no Render:

| Função                   | Configuração                                                                                |
| ------------------------ | ------------------------------------------------------------------------------------------- |
| Web/imagens técnicas     | `AUTOMOTIVE_BRAVE_API_KEY`; Google Custom Search somente para contas legadas já autorizadas |
| Ofertas Shopping         | `PARTS_SERPAPI_KEY` (também aceita os aliases existentes)                                   |
| Busca comercial Brave    | `PARTS_BRAVE_API_KEY`, `BRAVE_SEARCH_API_KEY` ou `AUTOMOTIVE_BRAVE_API_KEY`                 |
| Vídeos                   | `YOUTUBE_API_KEY`, com YouTube Data API v3 habilitada                                       |
| Interpretação/síntese    | `OPENAI_API_KEY`, modelo padrão `AUTOMOTIVE_AI_MODEL=gpt-4.1-mini`                          |
| Veículos                 | HTTPS permitido para `parallelum.com.br`; sem chave neste adaptador                         |
| Histórico, cache e cotas | `DATABASE_URL` do PostgreSQL existente                                                      |

As chaves ficam exclusivamente no servidor, sem prefixo `NEXT_PUBLIC_`. Não envie chaves pelo chat nem as versione. Google Programmable Search técnico não fornece preços: configure o comércio separadamente, ou use Brave com permissões adequadas. Não há API direta fictícia de Mercado Livre, Amazon ou Magazine Luiza. Anúncios vêm dos serviços autorizados configurados; links de pesquisa externa são identificados como atalhos, não como anúncios já consultados.

**A nova experiência usa APIs comerciais por padrão.** O fallback público RSS/HTML só é usado nela com `PARTS_PUBLIC_SEARCH_ENABLED=true`, quando o operador tem acesso permitido às fontes. Não são contornados bloqueios, captchas ou recusas. A API antiga `/api/parts-search` mantém seu comportamento anterior para clientes existentes; as cotas, validações e o serviço comercial foram centralizados em `src/lib/parts/runtime.ts`. Para uma implantação somente com APIs, configure `PARTS_PUBLIC_SEARCH_ENABLED=false`.

Limites técnicos: `AUTOMOTIVE_WEB_DAILY_LIMIT`, `AUTOMOTIVE_WEB_MONTHLY_LIMIT`, `AUTOMOTIVE_AI_DAILY_LIMIT`, `AUTOMOTIVE_YOUTUBE_DAILY_SEARCHES`. Limites comerciais: `PARTS_DAILY_API_LIMIT`, `PARTS_MONTHLY_API_LIMIT`, `PARTS_SEARCH_CACHE_SECONDS`. Cache técnico: `AUTOMOTIVE_CACHE_SECONDS`. Os valores padrão existentes continuam. Web e imagens podem consumir chamadas separadas; uma busca YouTube normalmente consome 100 unidades da cota real do Google. Considere a sincronização de vídeos que usa a mesma chave. Reserva de cota paga falha fechada se o banco estiver indisponível. Consultas em cache não fazem outra chamada ao fornecedor.

Não foram alterados esquema, migrações ou dados do banco. O processo existente `scripts/start-render.sh` continua aplicando as migrações necessárias antes de iniciar o standalone. Na Hostinger, `bash scripts/configure-search.sh brave`, `youtube`, `serpapi` ou `openai` solicita a respectiva chave sem exibi-la e recria somente web/worker. Para mudanças de código, faça backup, `git pull --ff-only origin main`, `bash scripts/hostinger.sh build` e `bash scripts/hostinger.sh start`. Em instalações legadas no Render, use **Manual Deploy → Deploy latest commit**. Nenhum desses passos exige resetar o banco.

## Dados comerciais e evidência

Os cards exibem imagem de origem, título, descrição, marca, código, aplicação declarada, preço BRL, frete, total, condição, estoque, loja, URL específica, fonte e datas **quando a integração informa esses dados**. Ausências ficam explícitas. Total só é calculado com preço e frete numérico em reais. Não se presume frete grátis. “Consultado em” é a coleta, não uma confirmação de que o vendedor atualizou o preço nesse momento. Data de preço fornecida pela origem é mostrada separadamente; cache mantém o horário original.

Há três estados de aplicação: confirmada por integração técnica, declarada pelo vendedor e não verificada. Nenhum adaptador atual certifica aplicação OEM: o filtro de confirmação pode retornar zero. Correspondência de texto/código não certifica compatibilidade. A menor oferta só é marcada em grupos com mesma marca, referência explícita, condição e aplicações; a comparação não inclui frete nem confirma aplicação. Variantes diferentes no mesmo URL não têm seus preços misturados.

**VER OFERTA / COMPRAR** abre o produto retornado pela fonte. Páginas iniciais e páginas de busca da loja não são transformadas em anúncios. Google Shopping é identificado quando só está disponível o URL específico desse serviço. A compra é concluída fora do portal.

## Conhecimento técnico e mídia

DIAGNÓSTICO organiza nove etapas: sintoma, funcionamento, causas, ferramentas, testes, interpretação, confirmação, reparos e referências. Cada trecho fundamentado tem citações e classificação geral/hipótese/não confirmado. Etapas sem evidência informam a ausência; nenhum valor universal de tensão, pinagem ou reparo é inventado. CÓDIGOS separa a estrutura geral do DTC da definição efetivamente encontrada nas fontes.

Um mesmo documento pode aparecer em MANUAIS, ESQUEMAS, CÓDIGOS e DIAGNÓSTICO quando título, trecho ou formato sustentam essas categorias. Essa organização é textual, não certificação da aplicação. O horário de cada complemento acompanha os seus resultados. Se a pesquisa inicial vier vazia, as fontes e a resposta fundamentada de um complemento também ficam disponíveis em TODOS; uma falha posterior de síntese não apaga uma resposta já disponível. Fontes técnicas aparecem em blocos de oito com “Mostrar mais resultados”, sem nova chamada externa.

IMAGENS amplia em diálogo acessível e filtra tipos pelos títulos/URLs da origem; não é uma classificação visual nem confirmação de aplicação. VÍDEOS apresenta canal, miniatura, resumo, publicação e link, com player carregado após clique quando a API permite incorporação. Caso a autorização mude na origem, o link continua disponível. MANUAIS/ESQUEMAS mostram origem e formato quando identificável e abrem a publicação original; aplicação/licença ausente não é inventada e documentos protegidos não são redistribuídos.

A resposta direta é montada somente com fatos aprovados pelas verificações de referências, mantendo os rótulos de hipótese e não confirmado; o resumo livre do modelo não é exibido. A IA recebe títulos e trechos, não a leitura integral de todos os documentos. Citações desconhecidas e números/códigos ausentes nos trechos citados são rejeitados. Essas verificações não provam correção semântica de toda resposta. Confirme procedimentos, valores, OEM e aplicação na documentação original.

## Verificação e pendências

- Serviços: `npx tsx --test tests/intelligent-search.test.tsx tests/automotive-search.test.tsx tests/parts-search.test.tsx tests/parts-public-search.test.tsx`.
- Interface nova: `npx playwright test tests/browser/search-platform.spec.ts tests/browser/automotive-search.spec.ts`, com servidor local.
- Os testes comerciais foram adaptados à página pública `/pecas`, incluindo paginação sem repetir a pesquisa técnica e o fallback explicitamente autorizado.
- Cobertura: busca por peça/OEM/sintoma/DTC, veículo completo ou ausente, catálogo dependente/manual, oito abas, links e preços, filtros, mídia, histórico, erro parcial, resposta vazia, cancelamento e URL. Há teste específico de streaming que comprova a entrega comercial antes de uma fonte técnica deliberadamente lenta.

Não há chaves externas disponíveis neste ambiente. Validações positivas de fornecedores/IA usam respostas controladas, explicitamente restritas a `tests/`; não são importadas em produção. O endpoint real sem credenciais foi exercitado e não fabrica anúncios. O acesso à API FIPE esteve bloqueado pelo proxy HTTP 403 nos trabalhos anteriores; o teste do catálogo valida os parsers e a hierarquia com respostas controladas, não comprova acesso ao serviço no Render.

A validação desta revisão está registrada ao final. Testes com respostas controladas não comprovam credenciais, disponibilidade comercial, precisão de preços atuais ou permissão para incorporação na origem.

## Mapa dos arquivos do buscador

| Arquivo/grupo                                                                                                        | Responsabilidade                                                                        |
| -------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `src/app/[section]/page.tsx`                                                                                         | Título, descrição e integração na rota existente de peças                               |
| `src/components/automotive-search/search.tsx`                                                                        | Formulário único, oito abas, estado, histórico e consumo progressivo                    |
| `src/components/automotive-search/use-category-search.ts`                                                            | Consulta adicional por categoria, cancelamento e recuperação preservando resultados     |
| `src/lib/automotive-search/categories.ts`                                                                            | Associação múltipla de documentos às abas, habilitação por fonte e estado da aba na URL |
| `src/lib/parts/view-state.ts`                                                                                        | Validação dos filtros comerciais compartilhados pela URL                                |
| `tests/search-categories.test.tsx`                                                                                   | Regressões de categorias, cache, evidência e parâmetros                                 |
| `src/components/automotive-search/vehicle-filters.tsx`                                                               | Seletores dependentes e entrada manual                                                  |
| `src/components/automotive-search/evidence.tsx`                                                                      | Diagnóstico em nove etapas e consulta DTC                                               |
| `src/components/parts-marketplace.tsx`                                                                               | Resultados em modo integrado, cards, filtros e compra                                   |
| `src/lib/automotive-search/{unified,stream,media}.ts`                                                                | Orquestração, protocolo progressivo e tipos de imagem                                   |
| `src/lib/automotive-search/{ai,contracts,providers,service}.ts`                                                      | Interpretação por IA, evidência e adaptadores técnicos                                  |
| `src/lib/parts/{runtime,details,catalog,providers,public-search,service}.ts`                                         | Cotas comerciais, normalização, variantes e comparação                                  |
| `src/lib/vehicles/catalog.ts` e `src/app/api/vehicle-catalog/route.ts`                                               | Catálogo verificável e proteção das consultas                                           |
| `src/app/api/automotive-search/unified/route.ts`                                                                     | Endpoint unificado                                                                      |
| `src/app/api/parts-search/route.ts`                                                                                  | Compatibilidade da API comercial antiga                                                 |
| `src/app/globals.css`, `.env.example`                                                                                | Apresentação e configuração                                                             |
| `tests/intelligent-search.test.tsx`, `tests/browser/search-platform.spec.ts`, `tests/fixtures/intelligent-search.ts` | Cobertura nova; demais suítes de pesquisa/ofertas foram atualizadas                     |

## Integrações comerciais verificadas

Consulta à documentação oficial em 01/12/2026. Os adaptadores existentes continuam usando Brave para páginas de produtos e SerpApi para Shopping. Nenhuma integração direta adicional foi declarada ativa sem credenciais e acesso verificados.

| Origem                                                                                                                  | Requisito identificado                                                                                                                             | Estado neste projeto                                                              |
| ----------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| [Mercado Livre](https://developers.mercadolivre.com.br/itens-e-buscas)                                                  | A documentação de itens/buscas usa token de acesso. Permissões e disponibilidade do endpoint precisam ser verificadas para o aplicativo e a conta. | Sem token/app autorizado fornecido; sem conector direto ativado.                  |
| [Amazon Creators API](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/onboarding/register-for-creators-api) | Conta de Associados aceita no programa e credenciais próprias; conferir elegibilidade, marketplace e termos.                                       | Sem conta/credenciais autorizadas fornecidas; sem conector direto ativado.        |
| [Magalu](https://developers.magalu.com/docs/first-steps/create-an-application/)                                         | Cliente de aplicação, escopos e consentimento do seller via OAuth 2.0 para o catálogo autorizado.                                                  | Não é presumida uma busca pública universal; sem autorização do seller fornecida. |
| Distribuidores e lojas regionais                                                                                        | API/feed e autorização do respectivo fornecedor, além de dados de catálogo/aplicação.                                                              | Nenhum feed contratado foi fornecido.                                             |

Preços, imagens, disponibilidade, frete e aplicação só são mostrados quando retornados pelas integrações configuradas. Correspondência textual não comprova compatibilidade e ausência de preço não vira valor estimado.

## Verificação desta revisão

- **58 testes de serviço/dados aprovados**: pesquisa técnica/comercial, categorias, evidência, cache, limites, normalização, contratos e referências locais.
- **28 cenários de navegador em desktop/celular aprovados**: formulário, oito abas, catálogo dependente e manual, OEM, sintoma, DTC, links/preços, paginação, filtros, mídia, acessibilidade nos dois temas, histórico, cancelamento, nova tentativa e restauração da URL. Execução conjunta final: 28 aprovados, sem falhas.
- ESLint no escopo alterado e TypeScript passaram. O build otimizado `next build` e a preparação standalone passaram com o cliente Prisma já gerado para o esquema atual. Nenhum esquema ou migração foi alterado.
- O comando completo `npm run build`, que começa por `prisma generate`, ficou bloqueado pelo HTTP 403 no download do checksum do schema engine em `binaries.prisma.sh`. Não foi desabilitada a verificação de integridade nem utilizado um cliente fictício. A etapa Next.js foi executada separadamente com o cliente existente.
- Não havia chaves de fornecedores/IA disponíveis: os cenários positivos usam fixtures somente em `tests/`, e as rotas reais sem credenciais foram verificadas sem fabricar resultados. Não foram confirmados preços atuais, autorização comercial, cotas de contas reais, incorporação na origem nem conectividade da FIPE a partir da VPS.
- A implantação Hostinger não foi alterada a partir deste ambiente. Após atualizar o código na VPS e configurar as respectivas chaves, valide uma consulta real em cada integração e acompanhe consumo e logs.

### Arquivos alterados nesta revisão

- `src/components/automotive-search/search.tsx` e `use-category-search.ts`.
- `src/components/parts-marketplace.tsx` e `src/app/globals.css`.
- `src/lib/automotive-search/categories.ts`, `contracts.ts`, `providers.ts`, `service.ts` e `ai.ts`.
- `src/lib/parts/view-state.ts`.
- `tests/search-categories.test.tsx`, `tests/browser/search-platform.spec.ts` e `tests/fixtures/intelligent-search.ts`.
- Este documento, `docs/BUSCADOR-PECAS-SOLUCOES.md`.
