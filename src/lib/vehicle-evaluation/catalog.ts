// Educational inspection template, versioned with each assessment. No universal
// tolerances, service intervals, vehicle compatibility or definitive diagnosis.
export const templateVersion = "2026-12-01.1";
export const systems = [
  {
    id: "engine",
    name: "Motor",
    weight: 20,
    safety:
      "Mantenha distância de correias, ventiladores e superfícies quentes. Não abra o sistema de arrefecimento quente. Não toque em circuitos de alta tensão de híbridos/elétricos.",
    how: "Identifique o motor e obtenha o procedimento do fabricante. Observe o funcionamento a frio e a quente quando seguro, registre duração e condição do sintoma e compare medições com a especificação da aplicação.",
    tools:
      "Lanterna, proteção individual, scanner compatível e instrumentos calibrados conforme o ensaio; manômetro somente por profissional e procedimento adequado.",
    causes:
      "Partida difícil, falha de combustão, ruído, vibração, fumaça ou perda de potência podem ter causas distintas. Investigue alimentação, gerenciamento, lubrificação, vedação e periféricos conforme evidência.",
    effects:
      "Funcionamento instável, dano progressivo, aquecimento ou risco de incêndio conforme a ocorrência.",
  },
  {
    id: "transmission",
    name: "Transmissão",
    weight: 15,
    safety:
      "Imobilize o veículo antes da inspeção. Não execute testes de carga, stall test ou adaptação sem procedimento e condições profissionais.",
    how: "Identifique manual, automática convencional, automatizada, CVT ou dupla embreagem. Registre condições de engate, temperatura e ruídos sem provocar a falha. Fluido e nível dependem da transmissão e do procedimento específico.",
    tools:
      "Scanner com cobertura do módulo, lanterna e equipamento de elevação aprovado quando necessário.",
    causes:
      "Trancos, demora de engate ou patinação podem envolver controle eletrônico, atuadores, embreagens, fluido ou componentes mecânicos; um DTC isolado não condena a transmissão.",
    effects: "Perda de tração, imobilização e desgaste progressivo.",
  },
  {
    id: "structure",
    name: "Estrutura e carroceria",
    weight: 20,
    safety:
      "Não remova revestimentos de sistemas de segurança nem conclua integridade estrutural somente por fotografia. Suspeitas exigem especialista e documentação da carroceria.",
    how: "Observe simetria, alinhamento, vedações, corrosão e sinais de intervenção com iluminação adequada. Registre localização no mapa e fotos com contexto. Compare medições de pintura em superfícies equivalentes, registrando material e equipamento.",
    tools:
      "Lanterna, câmera, medidor de espessura adequado ao substrato, referências dimensionais e profissional especializado quando houver suspeita.",
    causes:
      "Desalinhamento, solda não original, corrosão ou diferenças de pintura são indícios a investigar, não confirmação isolada de colisão ou repintura.",
    effects:
      "Comprometimento de fixações, proteção de ocupantes, vedação e durabilidade.",
  },
  {
    id: "brakes",
    name: "Freios e estabilidade",
    weight: 15,
    safety:
      "Falhas críticas de frenagem impedem teste dinâmico e liberação. Não conduza para confirmar perda de eficiência. Encaminhe para inspeção estática e reparação profissional.",
    how: "Imobilize o veículo e avalie avisos, nível/condição conforme manual, vazamentos, integridade e medições quando houver acesso seguro. Desmontagem, espessuras e ensaios obedecem ao fabricante. Não presuma eficiência por aparência.",
    tools:
      "Lanterna, instrumentos de medição calibrados, scanner compatível e elevador/cavaletes adequados usados por profissional.",
    causes:
      "Pedal anormal, vazamento, desvio ou vibração exigem investigação de circuito hidráulico, atrito, montagem, assistência e controle eletrônico.",
    effects: "Perda de capacidade de frenagem e estabilidade.",
  },
  {
    id: "steering",
    name: "Direção e suspensão",
    weight: 10,
    safety:
      "Folgas perigosas, fixações comprometidas ou falha crítica de direção impedem condução. Não trabalhe sob veículo sustentado somente por macaco.",
    how: "Observe integridade, fixações, folgas e vazamentos em condição segura. Registre lado e condição em que ocorre o sintoma. Compare geometria e altura somente com especificação e equipamento apropriado.",
    tools:
      "Lanterna, elevador aprovado, instrumentos de geometria e scanner compatível quando necessário.",
    causes:
      "Desvio, ruído, vibração e desgaste podem envolver pneus, alinhamento, articulações, amortecimento ou assistência; não atribua causa única sem testes.",
    effects: "Instabilidade, perda de dirigibilidade e desgaste acelerado.",
  },
  {
    id: "electrical",
    name: "Elétrica e eletrônica",
    weight: 10,
    safety:
      "Não meça resistência nem aplique tensão em circuitos de airbag/pretensionadores. Alta tensão e ADAS exigem pessoal capacitado e procedimento específico.",
    how: "Confira equipamentos instalados e sequência de autoteste prevista no manual. Acione consumidores em segurança, registre avisos e leia módulos com scanner autorizado. Meça alimentação e queda de tensão conforme circuito identificado.",
    tools:
      "Multímetro adequado e calibrado, diagrama correto, scanner compatível e proteção individual.",
    causes:
      "Aviso no painel, falha intermitente ou falta de carga pode envolver alimentação, aterramento, comunicação, periféricos ou programação; não condene módulo por DTC isolado.",
    effects:
      "Indisponibilidade de sistemas, falha de partida ou comprometimento de recursos de segurança.",
  },
  {
    id: "tires",
    name: "Pneus e rodas",
    weight: 5,
    safety:
      "Bolhas, cortes profundos, deformação ou fixação comprometida exigem avaliação profissional antes de conduzir. Não use pressão universal.",
    how: "Registre marca, medida, DOT e estado individual. Meça sulcos em mais de uma posição, observe TWI e desgaste, e compare pressão a frio e especificação com a etiqueta/manual do veículo.",
    tools: "Profundímetro, calibrador verificado, lanterna e câmera.",
    causes:
      "Desgaste central, lateral ou irregular é indício para investigar pressão, carga, geometria e componentes da suspensão, sem concluir a causa apenas pela imagem.",
    effects:
      "Redução de aderência, vibração, perda de pressão e risco de falha.",
  },
  {
    id: "maintenance",
    name: "Manutenção",
    weight: 5,
    safety:
      "Não invente intervalos, torques, capacidades ou especificações. Ausência de comprovante não demonstra que o serviço foi realizado.",
    how: "Confira plano específico do ano-modelo e motorização. Registre comprovante, data, quilometragem, oficina e próxima revisão somente quando sustentados por informação identificada.",
    tools:
      "Manual de manutenção da aplicação, comprovantes e registros da oficina.",
    causes:
      "Histórico incompleto e material sem identificação exigem verificação adicional. Diferencie declaração do proprietário e comprovante de serviço.",
    effects:
      "Manutenção vencida ou incompatível pode reduzir confiabilidade e vida útil.",
  },
  {
    id: "documents",
    name: "Documentação",
    weight: 0,
    safety:
      "Consultas documentais são manuais neste módulo; não há acesso automático a bases de restrições, leilão, sinistro ou recall.",
    how: "Compare os identificadores disponíveis sem expor documentos a terceiros. Registre fonte, data e se a informação foi verificada, declarada ou não consultada.",
    tools: "Documentos autorizados pelo responsável e fonte oficial aplicável.",
    causes:
      "Divergências ou ausência de documentos exigem confirmação em fonte competente; não conclua regularidade apenas pelo relato.",
    effects: "Impedimentos documentais ou necessidade de regularização.",
  },
  {
    id: "dynamic",
    name: "Teste dinâmico",
    weight: 0,
    safety:
      "Só realize em local e condições permitidos, com autorização e condições mínimas de segurança verificadas. Falha crítica bloqueia esta etapa.",
    how: "Planeje percurso controlado, registre condições e observe sem provocar situações de risco. Interrompa ao surgir condição insegura. Registre limitações do ensaio.",
    tools:
      "Condutor habilitado, autorização, local adequado e instrumentos apenas se seu uso não distrair a condução.",
    causes:
      "Ruídos, desvio ou vibração devem ser correlacionados com velocidade, carga e condições; o ensaio não substitui inspeção técnica.",
    effects: "Exposição a risco operacional se houver condição impeditiva.",
  },
] as const;
export const components = [
  {
    id: "engine-1",
    system: "engine",
    name: "Partida a frio",
    safety: false,
  },
  {
    id: "engine-2",
    system: "engine",
    name: "Partida a quente",
    safety: false,
  },
  {
    id: "engine-3",
    system: "engine",
    name: "Marcha lenta",
    safety: false,
  },
  {
    id: "engine-4",
    system: "engine",
    name: "Oscilação de rotação",
    safety: false,
  },
  {
    id: "engine-5",
    system: "engine",
    name: "Ruídos metálicos e batidas internas",
    safety: false,
  },
  {
    id: "engine-6",
    system: "engine",
    name: "Vibração excessiva",
    safety: false,
  },
  {
    id: "engine-7",
    system: "engine",
    name: "Coxins do motor",
    safety: false,
  },
  {
    id: "engine-8",
    system: "engine",
    name: "Vazamento de óleo",
    safety: false,
  },
  {
    id: "engine-9",
    system: "engine",
    name: "Vazamento de combustível",
    safety: true,
  },
  {
    id: "engine-10",
    system: "engine",
    name: "Vazamento de arrefecimento",
    safety: false,
  },
  {
    id: "engine-11",
    system: "engine",
    name: "Correias",
    safety: false,
  },
  {
    id: "engine-12",
    system: "engine",
    name: "Admissão",
    safety: false,
  },
  {
    id: "engine-13",
    system: "engine",
    name: "Injeção eletrônica",
    safety: false,
  },
  {
    id: "engine-14",
    system: "engine",
    name: "Ignição",
    safety: false,
  },
  {
    id: "engine-15",
    system: "engine",
    name: "Escapamento",
    safety: false,
  },
  {
    id: "engine-16",
    system: "engine",
    name: "Pressão de óleo",
    safety: false,
  },
  {
    id: "engine-17",
    system: "engine",
    name: "Temperatura de funcionamento",
    safety: false,
  },
  {
    id: "engine-18",
    system: "engine",
    name: "Consumo de óleo",
    safety: false,
  },
  {
    id: "engine-19",
    system: "engine",
    name: "Indícios de superaquecimento",
    safety: false,
  },
  {
    id: "engine-20",
    system: "engine",
    name: "Fumaça do escapamento",
    safety: false,
  },
  {
    id: "transmission-1",
    system: "transmission",
    name: "Engate das marchas",
    safety: false,
  },
  {
    id: "transmission-2",
    system: "transmission",
    name: "Trancos",
    safety: false,
  },
  {
    id: "transmission-3",
    system: "transmission",
    name: "Patinação",
    safety: false,
  },
  {
    id: "transmission-4",
    system: "transmission",
    name: "Vibração",
    safety: false,
  },
  {
    id: "transmission-5",
    system: "transmission",
    name: "Ruídos",
    safety: false,
  },
  {
    id: "transmission-6",
    system: "transmission",
    name: "Vazamentos",
    safety: false,
  },
  {
    id: "transmission-7",
    system: "transmission",
    name: "Embreagem",
    safety: false,
  },
  {
    id: "transmission-8",
    system: "transmission",
    name: "Coxins da transmissão",
    safety: false,
  },
  {
    id: "transmission-9",
    system: "transmission",
    name: "Juntas homocinéticas",
    safety: false,
  },
  {
    id: "transmission-10",
    system: "transmission",
    name: "Coifas",
    safety: false,
  },
  {
    id: "transmission-11",
    system: "transmission",
    name: "Semieixos",
    safety: false,
  },
  {
    id: "transmission-12",
    system: "transmission",
    name: "Marcha a ré",
    safety: false,
  },
  {
    id: "transmission-13",
    system: "transmission",
    name: "Resposta em aceleração",
    safety: false,
  },
  {
    id: "transmission-14",
    system: "transmission",
    name: "Códigos da transmissão",
    safety: false,
  },
  {
    id: "structure-1",
    system: "structure",
    name: "Capô",
    safety: false,
  },
  {
    id: "structure-2",
    system: "structure",
    name: "Para-choque dianteiro",
    safety: false,
  },
  {
    id: "structure-3",
    system: "structure",
    name: "Para-choque traseiro",
    safety: false,
  },
  {
    id: "structure-4",
    system: "structure",
    name: "Para-lamas",
    safety: false,
  },
  {
    id: "structure-5",
    system: "structure",
    name: "Portas",
    safety: false,
  },
  {
    id: "structure-6",
    system: "structure",
    name: "Teto",
    safety: false,
  },
  {
    id: "structure-7",
    system: "structure",
    name: "Tampa do porta-malas",
    safety: false,
  },
  {
    id: "structure-8",
    system: "structure",
    name: "Colunas A",
    safety: true,
  },
  {
    id: "structure-9",
    system: "structure",
    name: "Colunas B",
    safety: true,
  },
  {
    id: "structure-10",
    system: "structure",
    name: "Colunas C",
    safety: true,
  },
  {
    id: "structure-11",
    system: "structure",
    name: "Longarinas dianteiras",
    safety: true,
  },
  {
    id: "structure-12",
    system: "structure",
    name: "Longarinas traseiras",
    safety: true,
  },
  {
    id: "structure-13",
    system: "structure",
    name: "Travessas",
    safety: true,
  },
  {
    id: "structure-14",
    system: "structure",
    name: "Assoalho",
    safety: true,
  },
  {
    id: "structure-15",
    system: "structure",
    name: "Caixas de rodas",
    safety: true,
  },
  {
    id: "structure-16",
    system: "structure",
    name: "Painel frontal",
    safety: true,
  },
  {
    id: "structure-17",
    system: "structure",
    name: "Painel traseiro",
    safety: true,
  },
  {
    id: "structure-18",
    system: "structure",
    name: "Fixações da suspensão",
    safety: true,
  },
  {
    id: "structure-19",
    system: "structure",
    name: "Soldagens estruturais",
    safety: true,
  },
  {
    id: "brakes-1",
    system: "brakes",
    name: "Pastilhas",
    safety: true,
  },
  {
    id: "brakes-2",
    system: "brakes",
    name: "Discos",
    safety: true,
  },
  {
    id: "brakes-3",
    system: "brakes",
    name: "Tambores",
    safety: true,
  },
  {
    id: "brakes-4",
    system: "brakes",
    name: "Lonas",
    safety: true,
  },
  {
    id: "brakes-5",
    system: "brakes",
    name: "Pinças",
    safety: true,
  },
  {
    id: "brakes-6",
    system: "brakes",
    name: "Cilindro mestre",
    safety: true,
  },
  {
    id: "brakes-7",
    system: "brakes",
    name: "Servo-freio",
    safety: true,
  },
  {
    id: "brakes-8",
    system: "brakes",
    name: "Mangueiras",
    safety: true,
  },
  {
    id: "brakes-9",
    system: "brakes",
    name: "Tubulações",
    safety: true,
  },
  {
    id: "brakes-10",
    system: "brakes",
    name: "Fluido de freio",
    safety: true,
  },
  {
    id: "brakes-11",
    system: "brakes",
    name: "Freio de estacionamento",
    safety: true,
  },
  {
    id: "brakes-12",
    system: "brakes",
    name: "ABS",
    safety: true,
  },
  {
    id: "brakes-13",
    system: "brakes",
    name: "Controle de estabilidade",
    safety: true,
  },
  {
    id: "brakes-14",
    system: "brakes",
    name: "Sensores de velocidade",
    safety: true,
  },
  {
    id: "brakes-15",
    system: "brakes",
    name: "Vibração na frenagem",
    safety: true,
  },
  {
    id: "brakes-16",
    system: "brakes",
    name: "Curso e resistência do pedal",
    safety: true,
  },
  {
    id: "steering-1",
    system: "steering",
    name: "Folga no volante",
    safety: true,
  },
  {
    id: "steering-2",
    system: "steering",
    name: "Caixa de direção",
    safety: true,
  },
  {
    id: "steering-3",
    system: "steering",
    name: "Terminais",
    safety: true,
  },
  {
    id: "steering-4",
    system: "steering",
    name: "Barras axiais",
    safety: true,
  },
  {
    id: "steering-5",
    system: "steering",
    name: "Coifas da direção",
    safety: true,
  },
  {
    id: "steering-6",
    system: "steering",
    name: "Coluna de direção",
    safety: true,
  },
  {
    id: "steering-7",
    system: "steering",
    name: "Direção hidráulica",
    safety: true,
  },
  {
    id: "steering-8",
    system: "steering",
    name: "Direção elétrica",
    safety: true,
  },
  {
    id: "steering-9",
    system: "steering",
    name: "Vazamento da direção",
    safety: true,
  },
  {
    id: "steering-10",
    system: "steering",
    name: "Ruído no esterçamento",
    safety: true,
  },
  {
    id: "steering-11",
    system: "steering",
    name: "Retorno do volante",
    safety: true,
  },
  {
    id: "steering-12",
    system: "steering",
    name: "Deslocamento lateral",
    safety: true,
  },
  {
    id: "steering-13",
    system: "steering",
    name: "Amortecedores",
    safety: true,
  },
  {
    id: "steering-14",
    system: "steering",
    name: "Molas",
    safety: true,
  },
  {
    id: "steering-15",
    system: "steering",
    name: "Batentes",
    safety: true,
  },
  {
    id: "steering-16",
    system: "steering",
    name: "Coxins da suspensão",
    safety: true,
  },
  {
    id: "steering-17",
    system: "steering",
    name: "Bandejas",
    safety: true,
  },
  {
    id: "steering-18",
    system: "steering",
    name: "Buchas",
    safety: true,
  },
  {
    id: "steering-19",
    system: "steering",
    name: "Pivôs",
    safety: true,
  },
  {
    id: "steering-20",
    system: "steering",
    name: "Bieletas",
    safety: true,
  },
  {
    id: "steering-21",
    system: "steering",
    name: "Barra estabilizadora",
    safety: true,
  },
  {
    id: "steering-22",
    system: "steering",
    name: "Rolamentos",
    safety: true,
  },
  {
    id: "steering-23",
    system: "steering",
    name: "Altura da carroceria",
    safety: true,
  },
  {
    id: "steering-24",
    system: "steering",
    name: "Desgaste irregular dos pneus",
    safety: true,
  },
  {
    id: "steering-25",
    system: "steering",
    name: "Ruído em piso irregular",
    safety: true,
  },
  {
    id: "electrical-1",
    system: "electrical",
    name: "Bateria",
    safety: false,
  },
  {
    id: "electrical-2",
    system: "electrical",
    name: "Alternador",
    safety: false,
  },
  {
    id: "electrical-3",
    system: "electrical",
    name: "Motor de partida",
    safety: false,
  },
  {
    id: "electrical-4",
    system: "electrical",
    name: "Chicotes",
    safety: false,
  },
  {
    id: "electrical-5",
    system: "electrical",
    name: "Fusíveis",
    safety: false,
  },
  {
    id: "electrical-6",
    system: "electrical",
    name: "Relés",
    safety: false,
  },
  {
    id: "electrical-7",
    system: "electrical",
    name: "Faróis",
    safety: false,
  },
  {
    id: "electrical-8",
    system: "electrical",
    name: "Lanternas",
    safety: false,
  },
  {
    id: "electrical-9",
    system: "electrical",
    name: "Luzes de freio",
    safety: false,
  },
  {
    id: "electrical-10",
    system: "electrical",
    name: "Indicadores de direção",
    safety: false,
  },
  {
    id: "electrical-11",
    system: "electrical",
    name: "Iluminação interna",
    safety: false,
  },
  {
    id: "electrical-12",
    system: "electrical",
    name: "Vidros elétricos",
    safety: false,
  },
  {
    id: "electrical-13",
    system: "electrical",
    name: "Travas",
    safety: false,
  },
  {
    id: "electrical-14",
    system: "electrical",
    name: "Retrovisores",
    safety: false,
  },
  {
    id: "electrical-15",
    system: "electrical",
    name: "Ar-condicionado",
    safety: false,
  },
  {
    id: "electrical-16",
    system: "electrical",
    name: "Multimídia",
    safety: false,
  },
  {
    id: "electrical-17",
    system: "electrical",
    name: "Sensores de estacionamento",
    safety: false,
  },
  {
    id: "electrical-18",
    system: "electrical",
    name: "Câmera de ré",
    safety: false,
  },
  {
    id: "electrical-19",
    system: "electrical",
    name: "Imobilizador",
    safety: false,
  },
  {
    id: "electrical-20",
    system: "electrical",
    name: "Airbags",
    safety: false,
  },
  {
    id: "electrical-21",
    system: "electrical",
    name: "ABS e avisos eletrônicos",
    safety: false,
  },
  {
    id: "electrical-22",
    system: "electrical",
    name: "Painel de instrumentos",
    safety: false,
  },
  {
    id: "electrical-23",
    system: "electrical",
    name: "TPMS",
    safety: false,
  },
  {
    id: "electrical-24",
    system: "electrical",
    name: "ADAS",
    safety: false,
  },
  {
    id: "tires-1",
    system: "tires",
    name: "Dianteiro esquerdo",
    safety: true,
  },
  {
    id: "tires-2",
    system: "tires",
    name: "Dianteiro direito",
    safety: true,
  },
  {
    id: "tires-3",
    system: "tires",
    name: "Traseiro esquerdo",
    safety: true,
  },
  {
    id: "tires-4",
    system: "tires",
    name: "Traseiro direito",
    safety: true,
  },
  {
    id: "tires-5",
    system: "tires",
    name: "Estepe",
    safety: false,
  },
  {
    id: "maintenance-1",
    system: "maintenance",
    name: "Óleo do motor",
    safety: false,
  },
  {
    id: "maintenance-2",
    system: "maintenance",
    name: "Filtro de óleo",
    safety: false,
  },
  {
    id: "maintenance-3",
    system: "maintenance",
    name: "Filtro de combustível",
    safety: false,
  },
  {
    id: "maintenance-4",
    system: "maintenance",
    name: "Filtro de ar",
    safety: false,
  },
  {
    id: "maintenance-5",
    system: "maintenance",
    name: "Filtro de cabine",
    safety: false,
  },
  {
    id: "maintenance-6",
    system: "maintenance",
    name: "Velas de ignição",
    safety: false,
  },
  {
    id: "maintenance-7",
    system: "maintenance",
    name: "Correia dentada",
    safety: false,
  },
  {
    id: "maintenance-8",
    system: "maintenance",
    name: "Corrente de distribuição",
    safety: false,
  },
  {
    id: "maintenance-9",
    system: "maintenance",
    name: "Correia de acessórios",
    safety: false,
  },
  {
    id: "maintenance-10",
    system: "maintenance",
    name: "Fluido de freio",
    safety: false,
  },
  {
    id: "maintenance-11",
    system: "maintenance",
    name: "Líquido de arrefecimento",
    safety: false,
  },
  {
    id: "maintenance-12",
    system: "maintenance",
    name: "Fluido da transmissão",
    safety: false,
  },
  {
    id: "maintenance-13",
    system: "maintenance",
    name: "Bateria",
    safety: false,
  },
  {
    id: "maintenance-14",
    system: "maintenance",
    name: "Pneus",
    safety: false,
  },
  {
    id: "maintenance-15",
    system: "maintenance",
    name: "Manutenção dos freios",
    safety: false,
  },
  {
    id: "documents-1",
    system: "documents",
    name: "CRLV-e",
    safety: false,
  },
  {
    id: "documents-2",
    system: "documents",
    name: "Chassi",
    safety: true,
  },
  {
    id: "documents-3",
    system: "documents",
    name: "Identificação do motor",
    safety: false,
  },
  {
    id: "documents-4",
    system: "documents",
    name: "Identificação dos vidros",
    safety: false,
  },
  {
    id: "documents-5",
    system: "documents",
    name: "Placa",
    safety: false,
  },
  {
    id: "documents-6",
    system: "documents",
    name: "Restrições administrativas",
    safety: false,
  },
  {
    id: "documents-7",
    system: "documents",
    name: "Histórico de sinistro",
    safety: false,
  },
  {
    id: "documents-8",
    system: "documents",
    name: "Histórico de leilão",
    safety: false,
  },
  {
    id: "documents-9",
    system: "documents",
    name: "Histórico de manutenção documental",
    safety: false,
  },
  {
    id: "documents-10",
    system: "documents",
    name: "Recall",
    safety: false,
  },
  {
    id: "documents-11",
    system: "documents",
    name: "Manual do proprietário",
    safety: false,
  },
  {
    id: "documents-12",
    system: "documents",
    name: "Chave reserva",
    safety: false,
  },
  {
    id: "documents-13",
    system: "documents",
    name: "Notas fiscais",
    safety: false,
  },
  {
    id: "dynamic-1",
    system: "dynamic",
    name: "Partida",
    safety: false,
  },
  {
    id: "dynamic-2",
    system: "dynamic",
    name: "Aceleração",
    safety: false,
  },
  {
    id: "dynamic-3",
    system: "dynamic",
    name: "Retomada",
    safety: false,
  },
  {
    id: "dynamic-4",
    system: "dynamic",
    name: "Desaceleração",
    safety: false,
  },
  {
    id: "dynamic-5",
    system: "dynamic",
    name: "Engates",
    safety: false,
  },
  {
    id: "dynamic-6",
    system: "dynamic",
    name: "Estabilidade",
    safety: false,
  },
  {
    id: "dynamic-7",
    system: "dynamic",
    name: "Direção",
    safety: false,
  },
  {
    id: "dynamic-8",
    system: "dynamic",
    name: "Frenagem",
    safety: false,
  },
  {
    id: "dynamic-9",
    system: "dynamic",
    name: "Ruídos em movimento",
    safety: false,
  },
  {
    id: "dynamic-10",
    system: "dynamic",
    name: "Vibração em movimento",
    safety: false,
  },
  {
    id: "dynamic-11",
    system: "dynamic",
    name: "Temperatura em movimento",
    safety: false,
  },
  {
    id: "dynamic-12",
    system: "dynamic",
    name: "Suspensão em movimento",
    safety: false,
  },
  {
    id: "dynamic-13",
    system: "dynamic",
    name: "Instrumentos em movimento",
    safety: false,
  },
] as const;
export const bodyRegions = {
  front: ["Capô", "Para-choque dianteiro", "Painel frontal", "Para-lamas"],
  rear: ["Tampa do porta-malas", "Para-choque traseiro", "Painel traseiro"],
  left: [
    "Portas esquerdas",
    "Para-lamas esquerdos",
    "Coluna A esquerda",
    "Coluna B esquerda",
    "Coluna C esquerda",
    "Caixa de roda esquerda",
  ],
  right: [
    "Portas direitas",
    "Para-lamas direitos",
    "Coluna A direita",
    "Coluna B direita",
    "Coluna C direita",
    "Caixa de roda direita",
  ],
  top: ["Capô", "Teto", "Tampa do porta-malas"],
  bottom: [
    "Longarina dianteira esquerda",
    "Longarina dianteira direita",
    "Longarinas traseiras",
    "Travessas",
    "Assoalho",
    "Fixações da suspensão",
    "Soldagens estruturais",
  ],
} as const;
export const views = {
  front: "Frontal",
  rear: "Traseira",
  left: "Lateral esquerda",
  right: "Lateral direita",
  top: "Superior",
  bottom: "Inferior",
} as const;
export const occurrences = [
  "Arranhão",
  "Amassado",
  "Trinca",
  "Corrosão",
  "Repintura",
  "Desalinhamento",
  "Solda não original",
  "Deformação estrutural",
  "Peça substituída",
  "Ausência de componente",
  "Reparo inadequado",
  "Indício de colisão",
] as const;
export const wheelNames = [
  "Dianteiro esquerdo",
  "Dianteiro direito",
  "Traseiro esquerdo",
  "Traseiro direito",
  "Estepe",
] as const;
export const references = [
  {
    name: "Manuais do proprietário — Hyundai (exemplo de fonte por aplicação)",
    href: "https://www.hyundai.com.br/proprietarios.html",
  },
  { name: "Catálogo técnico do portal", href: "/artigos" },
  {
    name: "Inspeção e desgaste dos pneus — Michelin",
    href: "https://www.michelin.com.br/auto/conselhos/troca-de-pneus/desgaste-de-pneu",
  },
  {
    name: "Consulta oficial de recall — Senatran",
    href: "https://www.gov.br/pt-br/servicos/realizar-consulta-sobre-recall-de-veiculos",
  },
  {
    name: "Educação para o trânsito — Senatran",
    href: "https://www.gov.br/transportes/pt-br/assuntos/transito",
  },
];
// Educational observations only; specifications must come from the exact application.
const focusedGuidance: Partial<
  Record<
    string,
    {
      function: string;
      how: string;
      tools: string;
      symptoms: string;
      causes: string;
      consequences: string;
    }
  >
> = {
  "Vazamento de combustível": {
    function: "Verificar a estanqueidade do circuito de combustível.",
    how: "Com motor desligado e ambiente seguro, registre odor, umidade e localização sem provocar faíscas. Não dê partida ou conduza com vazamento suspeito; encaminhe para procedimento seguro.",
    tools:
      "Iluminação apropriada e procedimento de segurança da aplicação; teste de estanqueidade somente por profissional equipado.",
    symptoms: "Odor, umidade, gotejamento ou perda de pressão documentada.",
    causes:
      "Conexões, mangueiras, vedações, linhas ou componentes do circuito; confirmar a origem.",
    consequences: "Risco de incêndio, exposição e perda de alimentação.",
  },
  "Pressão de óleo, quando aplicável": {
    function: "Avaliar a condição de lubrificação sob condições especificadas.",
    how: "Registre condição da luz, nível e temperatura. Medição requer instrumento, ponto de conexão e limites específicos de rotação/temperatura. Aviso de pressão exige interromper a utilização conforme o manual.",
    tools:
      "Manômetro/adaptador apropriado, proteção e documentação da aplicação.",
    symptoms:
      "Advertência persistente, ruído ou resultado de medição fora da referência.",
    causes:
      "Nível, captação, desgaste, válvulas, bomba, sensor ou circuito; não concluir apenas pela luz.",
    consequences: "Lubrificação insuficiente pode causar dano grave ao motor.",
  },
  Pastilhas: {
    function: "Gerar atrito para desaceleração nos freios a disco.",
    how: "Inspecione acesso seguro, material, desgaste por posição, contaminação e montagem. Compare espessura e condições com a documentação; não estime pelo ruído isolado.",
    tools:
      "Elevador/cavaletes adequados, iluminação e instrumento de medição compatível.",
    symptoms:
      "Desgaste desigual, ruído, contaminação, dano ou perda de eficiência.",
    causes:
      "Uso, travamento, montagem, contaminação ou componentes relacionados; verificar o conjunto.",
    consequences: "Perda de eficiência e dano aos demais componentes de freio.",
  },
  Discos: {
    function: "Superfície de atrito e dissipação de energia do freio.",
    how: "Inspecione trincas, superfície e espessura em pontos apropriados. Investigue variação e empenamento com método e limites da aplicação; evite medições em rebarbas.",
    tools: "Micrômetro, relógio comparador e apoio seguro quando necessários.",
    symptoms: "Sulcos, trincas, vibração ou medida fora da referência.",
    causes:
      "Desgaste, temperatura, montagem, corrosão ou componentes relacionados.",
    consequences: "Frenagem prejudicada, vibração e risco operacional.",
  },
  Mangueiras: {
    function:
      "Transmitir pressão hidráulica de frenagem permitindo movimento relativo.",
    how: "Observe fissuras, bolhas, atrito, vazamentos e roteamento em condições seguras. Suspeita de dano exige avaliação antes de condução; não improvise reparos.",
    tools: "Iluminação, apoio seguro e procedimento de inspeção do fabricante.",
    symptoms: "Umidade, bolha, fissura, abrasão ou resposta anormal do freio.",
    causes: "Envelhecimento, contaminação, montagem, atrito ou dano externo.",
    consequences: "Perda de pressão e frenagem.",
  },
  "Curso e resistência do pedal": {
    function: "Permitir comando e transmissão da solicitação de frenagem.",
    how: "Registre condição estática conforme procedimento e assistência prevista. Pedal com comportamento anormal impede teste dinâmico até investigação; não faça ensaio em via para confirmar falha.",
    tools:
      "Procedimento do fabricante, ambiente controlado e equipamento de diagnóstico quando indicado.",
    symptoms: "Curso excessivo, afundamento, dureza ou resposta inconsistente.",
    causes:
      "Circuito hidráulico, ar, vazamentos, assistência ou ajuste; confirmar com testes adequados.",
    consequences: "Comando de frenagem comprometido.",
  },
  Pivôs: {
    function:
      "Articular a suspensão mantendo posicionamento e ligação do conjunto.",
    how: "Use apoio e método de carga específicos para avaliar folga, fixações e proteção. Não entre sob veículo sustentado apenas pelo macaco; folga perigosa impede condução.",
    tools:
      "Elevador/cavaletes e ferramentas de inspeção indicadas para a aplicação.",
    symptoms: "Folga, proteção rompida, ruídos ou fixação comprometida.",
    causes: "Desgaste, contaminação, impacto ou montagem inadequada.",
    consequences:
      "Perda de controle e separação de componentes em falhas graves.",
  },
  Bateria: {
    function:
      "Fornecer energia à partida e estabilizar o sistema elétrico conforme a arquitetura.",
    how: "Observe fixação, terminais, integridade e tipo. Registre condição de carga e teste apropriado; tensão em repouso sozinha não comprova capacidade. Não abra baterias seladas.",
    tools:
      "Multímetro, testador compatível e procedimento com proteção adequada.",
    symptoms:
      "Partida lenta, baixa reserva, oxidação, deformação ou falha registrada.",
    causes:
      "Descarga, envelhecimento, consumo anormal, conexões ou sistema de carga.",
    consequences: "Falha de partida e instabilidade elétrica.",
  },
  Alternador: {
    function: "Fornecer energia e participar do gerenciamento de carga.",
    how: "Verifique correia, conexões e parâmetros com procedimento específico. Compare estratégia comandada e resultado sob condições registradas; não desconecte bateria com motor funcionando.",
    tools:
      "Multímetro, alicate amperímetro/scanner quando previstos e referência do veículo.",
    symptoms:
      "Advertência, descarga recorrente, ruído ou carga fora da estratégia esperada.",
    causes:
      "Acionamento, conexões, comando, regulador ou unidade; confirmar antes de substituir.",
    consequences:
      "Imobilização e funcionamento inadequado de sistemas elétricos.",
  },
  Airbags: {
    function: "Parte do sistema suplementar de retenção dos ocupantes.",
    how: "Registre autoteste, luz persistente e códigos com ferramenta compatível. Não aplique tensão nem teste resistência em disparadores. Intervenção somente com procedimento e capacitação específicos.",
    tools:
      "Scanner compatível e documentação SRS da aplicação; sem testes improvisados.",
    symptoms: "Luz persistente, mensagens, códigos ou sinais de intervenção.",
    causes:
      "Circuitos, conectores, sensores ou módulos; DTC não confirma sozinho a peça.",
    consequences: "Proteção suplementar pode ficar comprometida.",
  },
  Coifas: {
    function:
      "Proteger articulações contra contaminantes e preservar lubrificação.",
    how: "Inspecione rasgos, fixações, vazamento de graxa e contato indevido com acesso seguro. Avalie a articulação associada antes de definir o reparo.",
    tools: "Iluminação e meio de acesso/apoio seguro.",
    symptoms: "Rasgo, graxa projetada, abraçadeira solta ou contaminação.",
    causes: "Envelhecimento, montagem, atrito ou dano externo.",
    consequences:
      "Contaminação, desgaste da articulação e possível falha do conjunto.",
  },
};

export function componentGuide(id: string) {
  const item = components.find((c) => c.id === id);
  if (!item) return null;
  const system = systems.find((s) => s.id === item.system)!;
  return {
    ...item,
    ...{
      function:
        "Verificação de " +
        item.name.toLocaleLowerCase("pt-BR") +
        " no sistema de " +
        system.name.toLocaleLowerCase("pt-BR") +
        ".",
      how: system.how,
      tools: system.tools,
      symptoms: system.causes,
      causes: system.causes,
      consequences: system.effects,
      criteria:
        "Conforme somente após inspeção realizada e comparação com a documentação aplicável. Sem acesso, ferramenta ou referência, registre Não avaliado. Não aplicável exige justificativa.",
      ...focusedGuidance[item.name],
      safetyNote: system.safety,
    },
  };
}
