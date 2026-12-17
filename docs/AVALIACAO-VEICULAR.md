# Avaliação Técnica Veicular — EDSON OFICINA

Implementação do módulo solicitado na categoria **Avaliação de veículos** (`/categorias/avaliacao-de-veiculos`), preservando o filtro e os conteúdos publicados existentes. O acesso fica nessa categoria, disponível em **Sistemas**, sem atalho próprio no menu superior ou móvel. Os critérios são internos, sem certificação legal ou aprovação automática.

## Utilização

1. Acesse a categoria ou `/avaliacao-veicular`. A aprendizagem é pública; as operações exigem login.
2. Um **administrador do portal** cadastra a empresa na área operacional. Ele recebe o perfil ADMIN **somente nessa empresa**. Ser administrador do portal não permite ler avaliações de outras empresas.
3. Em **Dashboard → Configuração da empresa**, cadastre os e-mails de pessoas que já possuem conta no portal, atribuindo os perfis necessários. Configure filiais, oficinas, pesos e faixas. Uma pessoa pode participar de várias empresas. Não há criação silenciosa de contas nem senhas padrão.
4. Inicie um rascunho, identifique o veículo e preencha as nove etapas. As alterações são salvas automaticamente após um segundo sem edição. O histórico permite retomar a inspeção.
5. Selecione o registro/região antes de anexar fotos ou PDFs. A captura pela câmera depende do aparelho/navegador. As imagens são reduzidas, convertidas para JPEG e têm os metadados originais removidos na preparação pelo navegador.
6. Revise cobertura, impedimentos, custos, conclusão e responsável. A emissão preserva uma revisão. Reabrir permite corrigir a avaliação sem modificar o relatório anterior. O QR abre a revisão com autenticação e autorização.

## Rotas

| Rota                                                  | Finalidade                                         |
| ----------------------------------------------------- | -------------------------------------------------- |
| `/avaliacao-veicular`                                 | Apresentação dos dois modos                        |
| `/avaliacao-veicular/nova`                            | Criar rascunho autorizado                          |
| `/avaliacao-veicular/historico`                       | Retomar avaliações e filtrar histórico             |
| `/avaliacao-veicular/checklist`                       | Referência educativa dos 164 itens                 |
| `/avaliacao-veicular/treinamento`                     | 12 módulos, três níveis, questionários e progresso |
| `/avaliacao-veicular/diagnostico`                     | Investigação por evidências e casos                |
| `/avaliacao-veicular/manutencao`                      | Referências e alertas de manutenção                |
| `/avaliacao-veicular/relatorios`                      | Avaliações finalizadas e revisões                  |
| `/avaliacao-veicular/dashboard`                       | Indicadores, filtros e administração da empresa    |
| `/avaliacao-veicular/avaliacoes/{uuid}`               | Inspeção operacional                               |
| `/avaliacao-veicular/avaliacoes/{uuid}?report={uuid}` | Consulta autorizada à revisão emitida              |

A API Node fica em `/api/vehicle-evaluation/[...path]`: `context`, `companies`, `companies/{id}/members`, `companies/{id}/settings`, `evaluations`, `evaluations/{id}`, suas ações `assign`, `reopen`, `finalize`, `evidence`, `audit`, `assistant`, além de `files/{id}`, `reports/{id}`, `training`, `training/certificate`, `dashboard` e `exports`. Consulte `http.ts` para os contratos exatos. Downloads: `reports/{id}?format=pdf`; exportações: `exports?company={uuid}&format=csv|xlsx|pdf`.

## Permissões

| Perfil na empresa   | Operações                                                                       |
| ------------------- | ------------------------------------------------------------------------------- |
| ADMIN               | Gestão, membros, critérios, todas as avaliações e relatórios da própria empresa |
| GESTOR              | Gestão e todas as avaliações; não concede/altera ADMIN                          |
| AVALIADOR / TECNICO | Cria, altera, finaliza e reabre avaliações próprias ou designadas               |
| OFICINA             | Registra avaliações próprias/designadas; não finaliza nem reabre                |
| CONSULTOR           | Consulta avaliações próprias/designadas e respectivos anexos/relatórios         |
| ALUNO               | Aprendizagem e progresso pessoal; sem acesso operacional                        |

A última pessoa ADMIN não pode ser rebaixada. A designação de responsáveis pertence à gestão. Empresa e permissões são verificadas no servidor para cada operação. URLs imprevisíveis complementam, mas não substituem, essa verificação. O contador de páginas públicas não registra os caminhos privados deste módulo.

## Modelo e persistência

Migração aditiva: `prisma/migrations/202612020001_vehicle_evaluation/migration.sql`.

- `InspectionCompany`, `InspectionMember`: empresa, configurações e perfis.
- `InspectionVehicle`, `VehicleEvaluation`: identificação e revisões dos registros.
- `EvaluationEvidence`: anexos privados em BYTEA, tamanho, hash SHA-256, região e autoria.
- `EvaluationReport`: snapshot JSONB imutável, checklist/legendas congelados, índice, cobertura, finanças, responsável, metadados das evidências e hash da revisão; PDF final e seu hash são preservados na primeira renderização.
- `EvaluationAudit`: criação, diferenças de campos, designação, reabertura, emissão, arquivos, membros, configurações e consentimento de IA.
- `EvaluationTrainingProgress`, `EvaluationTrainingCertificate`: tentativas, melhor resultado, conclusão e certificado interno.

Os itens, avarias, mapas, medições, scanner, pneus, manutenção, documentos, finanças e critérios pertencem ao JSONB versionado de cada avaliação. O catálogo tipado `catalog.ts` é o modelo inicial `2026-12-01.1`. Essa organização conserva uma revisão completa em uma transação. As consultas gerenciais usam o resumo calculado pelo servidor. A migração inclui um índice de expressão para a placa que não é representado pelo Prisma DSL.

O repositório usa SQL parametrizado pela conexão Prisma/adapter-pg existente. PostgreSQL pode ordenar propriedades JSONB: a igualdade dos critérios é semântica, não uma comparação da serialização. A gravação exige a revisão recebida e bloqueia a linha em transação; conflito retorna 409 e conserva o rascunho no navegador. É possível usar a revisão do servidor, baixar o próprio rascunho ou criar outra avaliação com os campos. Anexos ficam no registro original.

## Cálculo e segurança

- Pontos por item: conforme 1; atenção 0,7; não conforme 0,3; crítico e não avaliado 0. Não aplicável sai do denominador e exige justificativa na emissão.
- Nota de cada grupo = pontos / itens aplicáveis. Nota geral = média dos grupos com pesos configurados; grupos sem itens aplicáveis redistribuem seu peso. Documentos e teste dinâmico participam da cobertura, sem peso inicial no índice.
- Cobertura = itens avaliados / aplicáveis; uma inspeção sem avaliação é inconclusiva. Se todos forem não aplicáveis, nota e cobertura ficam indefinidas.
- Falhas críticas em qualquer item, não conformidades nos componentes marcados de segurança e avarias estruturais graves não resolvidas bloqueiam condução/liberação independentemente da nota.
- Antes do teste dinâmico são exigidos registros mínimos de combustível, direção, freios e pneus, autorização e confirmação das condições de segurança. O servidor desmarca a realização se esses pré-requisitos forem invalidados; a alteração fica auditada.
- Conformidade não pode ser emitida com cobertura incompleta. Conformidade integral também não pode coexistir com ressalvas registradas. Impedimentos exigem parecer de não liberação.
- Pressões, espessuras, fluidos, torques, intervalos e demais limites específicos devem ter referência da aplicação. Não há valor universal de pintura usado para comprovar repintura.
- Revisão próxima: janela operacional interna de 30 dias ou 1.000 km antes do vencimento informado. Não é um intervalo de manutenção do fabricante.
- Finanças somam peças, mão de obra e serviços dos itens e extras não duplicados. Improdutividade = dias × custo diário. R$ 123 é apenas exemplo editável. O valor líquido desconta somente os custos selecionados e outros descontos explicitados. Valores de mercado são manuais, com origem/data informadas.

## Arquivos, PDF e privacidade

Não exige S3 neste módulo. Arquivos e PDFs ficam no PostgreSQL privado; o backup do banco inclui ambos. A aplicação valida assinatura, tamanho e dimensões das imagens. Aceita JPEG, PNG e PDF; PDFs anexados são disponibilizados como downloads e não executados nem interpretados como instruções. Limites iniciais: 5 MB/arquivo, 50 arquivos e 25 MB/avaliação, 200 MB de anexos/empresa. PDFs preservados: até 32 MB/documento e 200 MB/empresa. São limites conservadores para VPS pequena; acompanhe armazenamento e memória.

Evidências usadas em relatório não podem ser removidas pela interface. URLs de arquivos e PDFs exigem sessão e permissão e respondem com `private, no-store`, `nosniff`; PDFs são downloads. Não há token público no QR. Hash da revisão e hash do arquivo PDF têm finalidades distintas; nenhum constitui assinatura digital certificada. Defina retenção e procedimentos administrativos de exclusão conforme a operação; não há exclusão irreversível de histórico pela interface.

## Uso offline

É opcional, limitado a uma avaliação previamente carregada e autorizada na aba. Rascunhos e anexos pendentes são criptografados com AES-GCM em IndexedDB; a chave fica no sessionStorage da aba e o escopo separa usuário, aba e avaliação. Recarregar conectado recupera pendências da mesma sessão; o retorno da conexão tenta sincronizá-las. A política de revisões continua válida e conflitos não sobrescrevem o servidor.

Não há Service Worker, primeiro acesso totalmente offline nem garantia de abrir a página desconectada. Encerrar a sessão apaga dados/chaves locais e comunica a limpeza às outras abas. Fechar a aba pode perder a capacidade de recuperar pendências. Sem habilitar offline, anexos pendentes ficam somente na memória. Aparelhos compartilhados exigem encerramento de sessão.

## Aprendizagem e integrações

12 módulos com 48 questões específicas, três níveis, casos, simulação explicitamente fictícia, ilustrações próprias de fumaça/coifas/pneus, painel de advertências e links para o atlas `/explodedview` e os vídeos já publicados. `/360view` não existe no projeto e não foi vinculado. Não foram inventadas fotos reais nem vídeos autorizados ausentes. Novos conteúdos audiovisuais podem ser publicados pelo fluxo editorial existente.

Questionários são corrigidos no servidor; pelo menos 75% por módulo. A melhor nota permanece após novas tentativas. Os 12 módulos concluídos permitem um certificado interno nominal, sem alegação de habilitação oficial. O progresso é individual, independente das empresas.

Scanner, consultas documentais e valores de mercado são registros manuais. Não existe conexão simulada com hardware, consulta automática de sinistros/leilões ou FIPE. Fontes educativas identificadas incluem manuais da aplicação, Senatran e orientações Michelin; conteúdo é orientação de inspeção, sem limites mecânicos inventados.

O assistente apresenta regras locais sem chave. IA externa é opcional: usa `OPENAI_API_KEY` já suportada no projeto e `AUTOMOTIVE_AI_MODEL` (padrão `gpt-4.1-mini`). A chave fica apenas no `.env` privado da VPS. Cada solicitação exige consentimento explícito e autorizado; envia somente identificadores/nomes dos componentes selecionados e textos do catálogo, sem campos livres ou documentos. Limite: dez solicitações/dia por usuário. Respostas são hipóteses, não aprovação ou diagnóstico conclusivo. O modelo não foi consultado nos testes por ausência de credenciais. Custos seguem o provedor contratado.

## Publicação na Hostinger

No terminal da VPS existente:

```bash
cd /opt/edson-oficina &&
bash scripts/hostinger.sh backup &&
git pull --ff-only origin main &&
bash scripts/hostinger.sh build &&
bash scripts/hostinger.sh start
```

O serviço `migrate` do Compose aplica as migrações antes de iniciar a aplicação. Não execute `init-new`, reset ou restauração de outro banco para atualizar. Não é necessário alterar o domínio, DNS, certificado, sessão, senha ou configurar novo bucket. Use HTTPS e mantenha as configurações privadas existentes. A publicação do commit no GitHub, por si só, não atualiza esta VPS.

Confirme o login administrativo, cadastre a empresa e faça uma inspeção de teste claramente fictícia antes de começar a operação. Guarde cópias do backup fora da VPS e teste a restauração em ambiente separado. Os dados antigos do Render não são recuperados por este módulo.

## Verificação

Testes e resultados finais são registrados abaixo após a validação. Os testes de PostgreSQL e navegador exigem `VEHICLE_EVALUATION_TEST_DATABASE_URL` igual a `DATABASE_URL`, ambos apontando para localhost. O helper recusa outro destino, gera pessoas/empresas nomeadas FICTÍCIO e remove somente seus próprios registros ao terminar. Não há seed demonstrativo automático em produção.

```bash
npm run typecheck
npm run lint
node --import tsx --test tests/vehicle-evaluation.test.ts
# Com ambiente privado apontando para banco exclusivo de testes:
node --import tsx --test tests/vehicle-evaluation-postgres.test.ts
npx playwright test tests/browser/vehicle-evaluation.spec.ts
npm run build
```

A migração deve estar aplicada no banco de testes. Os testes do navegador usam `TEST_BASE_URL`, normalmente `http://127.0.0.1:3100`, igual ao `APP_URL` do servidor local e à configuração de cookie do cenário. Nenhuma credencial fictícia de teste deve ser reutilizada na VPS.

### Resultados da validação — 01/12/2026

- **14 testes do módulo aprovados**: regras de pontuação/cobertura, não aplicáveis, bloqueios, finanças, validação, exportação, PDF, PostgreSQL real, permissões por empresa, conflitos de revisão, evidências privadas, reabertura, conservação de PDFs e aprendizagem.
- **Regressão do projeto**: 320 testes aprovados e dois testes opcionais sem configuração própria. O fluxo integrado de autenticação, CMS, matrícula, progresso, certificado, upload S3 e transcodificação foi executado separadamente com servidor, S3 local e worker ativos e passou. A tentativa inicial sem todos esses serviços não concluiu o processamento; não exigiu alteração no código existente.
- TypeScript e ESLint dos arquivos alterados: sem erros. Planilha XLSX aberta com `openpyxl`: valores numéricos e texto preservados, incluindo texto semelhante a fórmula sem execução. PDF conferido com `pdf-lib` e extração de texto pelo `pdftotext`.
- Schema Prisma validado pela implementação WASM oficial da mesma versão, com 32 modelos; migração aplicada ao PostgreSQL local de testes. Neste ambiente Cloud, o CLI do Prisma recebeu HTTP 403 ao buscar `binaries.prisma.sh`. O build Next de produção e a preparação standalone passaram com o cliente instalado; o comando completo `npm run build` mantém a geração normal do cliente na VPS.
- O build emitiu o aviso de rastreamento de arquivos já existente no acesso ao acervo Academy. A compilação e a preparação standalone terminaram com sucesso.

- **Produção standalone: seis fluxos de navegador aprovados**, em desktop e celular. Verificações adicionais em tablet e temas claro/escuro; sem violações WCAG A/AA detectadas pelo axe no módulo e sem transbordamento horizontal. Os cenários cobrem a categoria indicada, aprendizado/progresso, criação, salvamento e recarga, offline/sincronização, conflitos, duas evidências (foto e PDF), seis vistas, média de pintura, scanner, pneus, manutenção/documentos, bloqueio dinâmico, emissão/consulta do PDF, exportações, acesso entre empresas, proteção de origem e limpeza local no logout.

## Arquivos da entrega

```text
docs/AVALIACAO-VEICULAR.md
prisma/migrations/202612020001_vehicle_evaluation/migration.sql
prisma/schema.prisma
src/app/api/actions/[action]/route.ts
src/app/api/vehicle-evaluation/[...path]/route.ts
src/app/avaliacao-veicular/[[...section]]/page.tsx
src/app/categorias/[slug]/page.tsx
src/app/globals.css
src/app/layout.tsx
src/app/login/page.tsx
src/app/privacidade/page.tsx
src/components/forms.tsx
src/components/vehicle-evaluation/editor-sections.tsx
src/components/vehicle-evaluation/editor.tsx
src/components/vehicle-evaluation/evaluation.css
src/components/vehicle-evaluation/evidence.tsx
src/components/vehicle-evaluation/landing.tsx
src/components/vehicle-evaluation/learning.tsx
src/components/vehicle-evaluation/management.tsx
src/components/vehicle-evaluation/module.tsx
src/components/vehicle-evaluation/offline.ts
src/components/vehicle-evaluation/primitives.tsx
src/components/vehicle-evaluation/report-view.tsx
src/components/vehicle-evaluation/use-draft.ts
src/components/vehicle-evaluation/visuals.tsx
src/components/vehicle-evaluation/workspace.tsx
src/lib/vehicle-evaluation/calculations.ts
src/lib/vehicle-evaluation/catalog.ts
src/lib/vehicle-evaluation/exports.ts
src/lib/vehicle-evaluation/http.ts
src/lib/vehicle-evaluation/model.ts
src/lib/vehicle-evaluation/reports.ts
src/lib/vehicle-evaluation/repository.ts
src/lib/vehicle-evaluation/return-path.ts
src/lib/vehicle-evaluation/training-answers.ts
src/lib/vehicle-evaluation/training-repository.ts
src/lib/vehicle-evaluation/training.ts
tests/browser/vehicle-evaluation.spec.ts
tests/support/vehicle-evaluation-fixture.ts
tests/vehicle-evaluation-postgres.test.ts
tests/vehicle-evaluation.test.ts
```
