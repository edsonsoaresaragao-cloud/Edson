export const trainingLessons = [
  {
    id: "fundamentos",
    level: "Básico",
    title: "Evidência, escopo e segurança",
    body: "Um checklist documenta o que foi realmente inspecionado. Registre as condições de acesso, instrumentos, fonte consultada e limitações. Item não avaliado não é aprovação. Uma nota alta não elimina uma condição impeditiva.",
    example:
      "Ausência de vazamento aparente não comprova pressão de óleo correta; a medição exige método e referência da aplicação.",
    questions: [
      {
        prompt: "O componente ficou inacessível na inspeção. Como registrar?",
        options: [
          "Aprovar pela aparência",
          "Não avaliado, com a limitação",
          "Não aplicável sem justificativa",
          "Omitir do checklist",
        ],
      },
      {
        prompt: "O que diferencia observação de hipótese?",
        options: [
          "Observação é o que foi constatado; hipótese requer confirmação",
          "São sempre equivalentes",
          "Uma foto confirma qualquer hipótese",
          "O nome da peça já confirma a causa",
        ],
      },
      {
        prompt: "Uma nota alta permite ignorar uma falha crítica?",
        options: [
          "Sim, acima de 90",
          "Sim, se o cliente pedir",
          "Não; o impedimento é independente da nota",
          "Sim, se o reparo for barato",
        ],
      },
      {
        prompt: "Qual registro permite reavaliar a conclusão?",
        options: [
          "Somente a cor do status",
          "Somente o preço",
          "Somente a opinião verbal",
          "Condições, método, referência, resultado e limitações",
        ],
      },
    ],
  },
  {
    id: "motor",
    level: "Básico",
    title: "Motor: funcionamento e sinais",
    body: "Registre partida a frio/quente, estabilidade, ruídos, vazamentos e condições de ocorrência. Fumaça azulada pode sugerir participação de óleo na combustão; fumaça preta pode envolver mistura/combustão; fumaça branca persistente pede investigação, diferenciando condensação de vapor em condições normais. Nenhuma cor sozinha fecha diagnóstico. Tuchos e conjunto inferior exigem correlação com pressão, temperatura, carga e inspeção apropriada.",
    example:
      "Diferencie observação (cor, duração, temperatura) de hipótese (possível origem) e confirmação por testes.",
    questions: [
      {
        prompt:
          "Fumaça branca por poucos instantes em partida fria confirma defeito?",
        options: [
          "Sim, condena o cabeçote",
          "Não; diferencie condensação e persistência antes de testar",
          "Sim, condena a injeção",
          "Dispensa qualquer registro",
        ],
      },
      {
        prompt: "Fumaça azulada orienta qual investigação?",
        options: [
          "Possível participação de óleo na combustão, a confirmar",
          "Troca imediata do catalisador",
          "Aprovação do motor",
          "Defeito comprovado da bomba de combustível",
        ],
      },
      {
        prompt: "Como investigar ruído metálico interno?",
        options: [
          "Acelerar até desaparecer",
          "Usar óleo mais viscoso sem referência",
          "Registrar condições e avaliar pressão, carga e inspeção apropriada",
          "Trocar todas as peças",
        ],
      },
      {
        prompt: "Perda de potência isolada permite concluir qual peça falhou?",
        options: [
          "Sempre a bobina",
          "Sempre a bomba",
          "Sempre o turbo",
          "Nenhuma; requer hipóteses e testes da aplicação",
        ],
      },
    ],
  },
  {
    id: "pneus",
    level: "Básico",
    title: "Pneus e padrões de desgaste",
    body: "Inspecione as cinco posições. Registre medida, DOT, sulcos em mais de um ponto, TWI, pressão e condição das rodas. Desgaste central, nas bordas ou irregular pode orientar investigação de pressão, carga, geometria e suspensão; a imagem isolada não prova a causa. Pressão e limites aplicáveis devem vir da referência correta.",
    example:
      "Uma bolha ou corte com suspeita de dano exige avaliação antes de conduzir; não realize teste de rodagem para confirmar falha do pneu.",
    questions: [
      {
        prompt: "De onde deve vir a pressão de referência?",
        options: [
          "Do número máximo no flanco sem contexto",
          "Etiqueta/manual da aplicação e condição de carga",
          "Da aparência do pneu",
          "Do veículo de outro modelo",
        ],
      },
      {
        prompt: "Bolha ou corte com suspeita de dano exige:",
        options: [
          "Avaliação antes de conduzir",
          "Teste rápido em alta velocidade",
          "Somente calibragem",
          "Marcar conforme se não perde pressão",
        ],
      },
      {
        prompt: "Desgaste central confirma sozinho pressão incorreta?",
        options: [
          "Sim, em todos os casos",
          "Sim, dispensa medir",
          "Não; investigar pressão, carga e histórico",
          "Confirma defeito na bateria",
        ],
      },
      {
        prompt: "Quais posições precisam de registro?",
        options: [
          "Somente as dianteiras",
          "Somente a mais gasta",
          "As quatro rodantes, ignorando o estepe",
          "Quatro rodantes e estepe, com suas particularidades",
        ],
      },
    ],
  },
  {
    id: "eletrica",
    level: "Básico",
    title: "Luzes de advertência e sistemas",
    body: "Diferencie o autoteste ao ligar a ignição de aviso persistente durante funcionamento. Os símbolos e comportamentos variam por veículo. Compare com o manual. Registre os sistemas efetivamente instalados, sem marcar ADAS ou TPMS como aprovados quando ausentes.",
    example:
      "Não aplique tensão nem teste resistência em disparadores de airbags. Circuitos de alta tensão exigem treinamento e procedimento específicos.",
    questions: [
      {
        prompt: "Luz que acende no autoteste e apaga deve ser interpretada:",
        options: [
          "Como pane definitiva",
          "Conforme comportamento descrito no manual da aplicação",
          "Como sensor defeituoso",
          "Sempre como situação crítica",
        ],
      },
      {
        prompt: "Como proceder em disparadores de airbags?",
        options: [
          "Não aplicar tensão ou medir resistência sem procedimento específico",
          "Testar com lâmpada comum",
          "Aplicar tensão da bateria",
          "Desligar a luz e aprovar",
        ],
      },
      {
        prompt: "ADAS não instalado no veículo deve ser:",
        options: [
          "Marcado conforme",
          "Substituído por outro sistema",
          "Não aplicável, com justificativa",
          "Ignorado sem registro",
        ],
      },
      {
        prompt: "Advertência de pressão de óleo durante funcionamento pede:",
        options: [
          "Seguir rodando até aquecer",
          "Apagar o código",
          "Aumentar rotação para testar",
          "Interromper em segurança e seguir o manual/procedimento",
        ],
      },
    ],
  },
  {
    id: "ferramentas",
    level: "Intermediário",
    title: "Ferramentas e medições",
    body: "Identifique instrumento, unidade e condição do ensaio. Equipamento incompatível, acesso inseguro ou referência ausente exigem registrar a limitação. Comparar uma medida com valor genérico de internet não confirma conformidade.",
    example:
      "Na pintura, faça várias medições em superfícies equivalentes e registre substrato e aparelho. Uma espessura única não confirma repintura.",
    questions: [
      {
        prompt: "Qual registro torna uma medição rastreável?",
        options: [
          "Apenas o número",
          "Instrumento, unidade, condições e referência aplicável",
          "A cor da ferramenta",
          "A opinião do vendedor",
        ],
      },
      {
        prompt: "Instrumento incompatível com o substrato da pintura:",
        options: [
          "Limita a medição; registrar e usar método apropriado",
          "Confirma repintura",
          "Pode ser ignorado",
          "Fornece automaticamente o valor correto",
        ],
      },
      {
        prompt:
          "Uma leitura de espessura acima de um valor genérico prova reparo?",
        options: [
          "Sempre",
          "Somente se a peça estiver limpa",
          "Não; comparar aplicação, material e regiões equivalentes",
          "Prova colisão estrutural",
        ],
      },
      {
        prompt: "Sem apoio seguro para inspecionar sob o veículo:",
        options: [
          "Improvisar sustentação",
          "Entrar rapidamente",
          "Usar somente o macaco de emergência como suporte",
          "Não executar; registrar limitação e providenciar apoio adequado",
        ],
      },
    ],
  },
  {
    id: "scanner",
    level: "Intermediário",
    title: "Scanner e interpretação de DTC",
    body: "Registre módulo, código, descrição fornecida, condição ativa/intermitente/histórica e contexto. Freeze frame e parâmetros ajudam a correlacionar o evento com as condições de operação. Famílias P, B, C e U organizam sistemas, mas a definição exata depende da norma e da aplicação.",
    example:
      "Um código de falha não autoriza trocar a peça citada sem testes. O formulário registra o scanner manualmente; não simula uma conexão com hardware.",
    questions: [
      {
        prompt: "DTC indicando um circuito comprova defeito na peça citada?",
        options: [
          "Sim, basta trocar",
          "Não; avaliar circuito e testes da aplicação",
          "Sim, se estiver ativo",
          "Sim, se for da família P",
        ],
      },
      {
        prompt: "Freeze frame ajuda a:",
        options: [
          "Relacionar o evento às condições registradas",
          "Apagar o histórico automaticamente",
          "Medir compressão mecânica",
          "Garantir compatibilidade de peça",
        ],
      },
      {
        prompt: "Qual família organiza falhas de comunicação/rede?",
        options: ["B", "P", "U", "C"],
      },
      {
        prompt: "O formulário deste portal se conecta ao scanner?",
        options: [
          "Sim, por Bluetooth automaticamente",
          "Sim, sem hardware",
          "Sim, pela placa",
          "Não; registra manualmente os dados obtidos em equipamento externo",
        ],
      },
    ],
  },
  {
    id: "transmissao",
    level: "Intermediário",
    title: "Transmissão, direção e suspensão",
    body: "Identifique o tipo de transmissão e seu procedimento. Registre engates, patinação, vazamentos e condições de ocorrência. Em direção/suspensão, observe integridade, fixações e folgas com apoio seguro. Ruído e desvio podem ter mais de uma origem.",
    example:
      "Não faça testes de carga ou adaptação sem procedimento específico. Folga perigosa ou fixação comprometida impede a condução.",
    questions: [
      {
        prompt: "Antes de interpretar um tranco, registre:",
        options: [
          "Somente a marca",
          "Tipo de transmissão e condições de ocorrência",
          "A cor da carroceria",
          "Somente o valor de mercado",
        ],
      },
      {
        prompt: "Folga perigosa na direção exige:",
        options: [
          "Impedir condução e encaminhar para inspeção/correção",
          "Rodar para confirmar em alta velocidade",
          "Ignorar se a nota for alta",
          "Somente recalibrar pneus",
        ],
      },
      {
        prompt: "Fluido ou adaptação da transmissão deve seguir:",
        options: [
          "Uma especificação universal",
          "Sugestão de qualquer anúncio",
          "Procedimento específico da aplicação",
          "Apenas a quilometragem",
        ],
      },
      {
        prompt: "Ruído em piso irregular comprova amortecedor defeituoso?",
        options: [
          "Sempre",
          "Somente na dianteira",
          "Somente na traseira",
          "Não; investigar fixações, articulações e componentes relacionados",
        ],
      },
    ],
  },
  {
    id: "manutencao",
    level: "Intermediário",
    title: "Manutenção e documentos",
    body: "Use o plano do fabricante da versão correta. Registre data, quilometragem, especificação, referência e comprovante. Diferencie autodeclaração de evidência. Os alertas usam os limites que o responsável informou; o portal não inventa intervalos. Consultas documentais sem integração são registradas manualmente.",
    example:
      "Sem comprovação, o histórico permanece não comprovado; não preencha data fictícia para remover um alerta.",
    questions: [
      {
        prompt: "Histórico informado sem comprovante deve ficar:",
        options: [
          "Comprovado",
          "Autodeclarado/não comprovado",
          "Automaticamente em dia",
          "Com data fictícia recente",
        ],
      },
      {
        prompt: "Intervalo de troca deve vir:",
        options: [
          "Do plano aplicável à versão, uso e motorização",
          "De média genérica",
          "Da aparência da embalagem",
          "De outro combustível",
        ],
      },
      {
        prompt: "Sem integração oficial de recall, o portal permite:",
        options: [
          "Declarar consulta automática realizada",
          "Garantir ausência de campanhas",
          "Registro manual com origem, data e condição da consulta",
          "Inventar resposta positiva",
        ],
      },
      {
        prompt: "O alerta de revisão do módulo usa:",
        options: [
          "Intervalos universais inventados",
          "A cor do óleo apenas",
          "A idade média da frota",
          "Datas/km informados e comprovados pelo responsável",
        ],
      },
    ],
  },
  {
    id: "diagnostico",
    level: "Avançado",
    title: "Diagnóstico orientado por evidências",
    body: "Organize observação, possíveis causas, teste, resultado, critério de confirmação e recomendação. Evite saltar de um sintoma para uma substituição. Avalie alimentação, aterramento, conexões, condições de teste e documentação quando relevantes. Registre resultados que contrariem sua hipótese inicial.",
    example:
      "Na tensão de carga elevada, considere bateria, conexões, medições e estratégia de controle específica; não use uma tensão universal para todos os veículos.",
    questions: [
      {
        prompt: "Um resultado contradiz sua hipótese inicial. O que fazer?",
        options: [
          "Omitir o resultado",
          "Revisar a hipótese e registrar o teste",
          "Trocar a peça mesmo assim",
          "Alterar a medição",
        ],
      },
      {
        prompt: "Qual sequência é adequada?",
        options: [
          "Observar, formular hipóteses, testar e confrontar referência",
          "Trocar, cobrar e testar",
          "Apagar falhas e aprovar",
          "Escolher a causa mais barata",
        ],
      },
      {
        prompt: "Tensão de carga deve ser interpretada considerando:",
        options: [
          "Valor fixo para todos os modelos",
          "Somente a rotação",
          "Estratégia de controle, condições e referência da aplicação",
          "Somente o ano",
        ],
      },
      {
        prompt: "O assistente técnico pode:",
        options: [
          "Aprovar automaticamente",
          "Substituir o responsável",
          "Transformar hipótese em laudo oficial",
          "Sugerir investigação sujeita à confirmação",
        ],
      },
    ],
  },
  {
    id: "estrutura",
    level: "Avançado",
    title: "Estrutura, carroceria e pintura",
    body: "Inspecione regiões com contexto visual e registre reparos, corrosão, desalinhamento e deformações. Diferenças de pintura e soldagem orientam investigação especializada. Não conclua segurança estrutural por fotografias ou espessura isoladas. O mapa é esquemático e não substitui medidas dimensionais.",
    example:
      "Suspeita em longarina, coluna ou ponto de suspensão precisa de avaliação qualificada e referência da carroceria antes de qualquer liberação.",
    questions: [
      {
        prompt: "Diferença na pintura permite concluir segurança estrutural?",
        options: [
          "Sim",
          "Não; exige contexto e avaliação apropriada",
          "Sim, se a nota for alta",
          "Sim, se não houver ferrugem",
        ],
      },
      {
        prompt: "Suspeita em longarina ou ponto de suspensão pede:",
        options: [
          "Avaliação qualificada e referência dimensional da carroceria",
          "Teste dinâmico imediato",
          "Somente polimento",
          "Marcar conforme pela foto",
        ],
      },
      {
        prompt: "Mapa esquemático de carroceria substitui medição dimensional?",
        options: [
          "Sempre",
          "Se houver seis vistas",
          "Não; localiza registros e suas limitações",
          "Se estiver impresso",
        ],
      },
      {
        prompt: "Como documentar suspeita de reparo?",
        options: [
          "Concluir colisão sem evidências",
          "Omitir localização",
          "Registrar apenas preço",
          "Local, observação, fotos, gravidade e recomendação de investigação",
        ],
      },
    ],
  },
  {
    id: "custos",
    level: "Avançado",
    title: "Custos e improdutividade",
    body: "Some peças, mão de obra e serviços dos itens uma única vez. Custos extras devem cobrir somente o que ainda não foi registrado. Improdutividade resulta dos dias parados multiplicados pelo custo diário informado. Impacto operacional e desconto na compra são conceitos diferentes.",
    example:
      "R$ 123,00 é apenas um exemplo editável de custo diário. Valor de mercado deve ter origem/data e não é preenchido como cotação automática.",
    questions: [
      {
        prompt: "Três dias parados a R$ 123/dia geram:",
        options: ["R$ 123", "R$ 369", "R$ 246", "R$ 492"],
      },
      {
        prompt: "Serviço já contabilizado em um item deve ser:",
        options: [
          "Excluído dos extras para evitar duplicidade",
          "Somado novamente no impacto",
          "Somado também como peça",
          "Sempre aplicado como desvalorização",
        ],
      },
      {
        prompt: "Impacto operacional corresponde a:",
        options: [
          "Valor de mercado mais nota",
          "Somente peças",
          "Reparação mais improdutividade",
          "Preço de venda automático",
        ],
      },
      {
        prompt: "O valor diário inicial de R$ 123 representa:",
        options: [
          "Tarifa oficial",
          "Valor obrigatório da empresa",
          "Cotação automática",
          "Exemplo editável que exige contexto da operação",
        ],
      },
    ],
  },
  {
    id: "parecer",
    level: "Avançado",
    title: "Decisão, cobertura e relatório",
    body: "Revise cobertura, limitações, fotos e pendências antes de emitir. Itens não aplicáveis precisam de justificativa. Falhas críticas impedem liberação mesmo com nota alta. O responsável registra seu parecer; a IA não aprova o veículo. Relatórios emitidos preservam a revisão original.",
    example:
      "Este é um relatório técnico interno, não um laudo cautelar oficial nem substituto de inspeção legal ou certificação de segurança.",
    questions: [
      {
        prompt: "Cobertura incompleta permite parecer conforme no módulo?",
        options: [
          "Sim",
          "Não; registrar limitações e parecer compatível",
          "Se a nota for 100",
          "Se houver QR Code",
        ],
      },
      {
        prompt: "Após emitir, uma correção na avaliação deve:",
        options: [
          "Gerar nova revisão, preservando o relatório emitido",
          "Apagar o relatório anterior",
          "Modificar silenciosamente o PDF antigo",
          "Remover a autoria",
        ],
      },
      {
        prompt: "O relatório deste módulo é:",
        options: [
          "Laudo cautelar oficial",
          "Certificação legal de segurança",
          "Registro técnico interno com limites e responsabilidade",
          "Autorização automática de circulação",
        ],
      },
      {
        prompt: "A função do QR Code é:",
        options: [
          "Publicar dados pessoais",
          "Dispensar autenticação",
          "Assinar pelo cliente",
          "Abrir a revisão para pessoas autenticadas e autorizadas",
        ],
      },
    ],
  },
] as const;
