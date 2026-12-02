export const batteryParts = [
  {
    id: 1,
    name: "Tampas dos elementos",
    description:
      "Vedam os acessos aos elementos e integram a gestão de gases conforme o projeto. Em baterias seladas, não são pontos de abertura ou reposição de água pelo usuário.",
    detail:
      "O modelo mostra seis tampões sob a cobertura. Sistemas de ventilação e fechamento variam entre baterias inundadas, EFB e AGM.",
    inspection:
      "Observe a integridade externa sem remover tampas seladas. Não introduza objetos nem improvise vedação.",
    system: "Fechamento",
  },
  {
    id: 2,
    name: "Indicador de carga (olho mágico)",
    description:
      "Oferece uma indicação visual das condições do eletrólito de um único elemento, quando instalado. Não comprova sozinho a capacidade nem a saúde de toda a bateria.",
    detail:
      "O visor e seu elemento óptico aparecem em verde apenas como representação. A interpretação das cores depende da legenda do fabricante.",
    inspection:
      "Compare a indicação com a legenda da bateria e complemente a avaliação com testes apropriados.",
    system: "Indicação",
  },
  {
    id: 3,
    name: "Polos terminais positivo e negativo",
    description:
      "Conectam eletricamente a bateria ao circuito do veículo. A polaridade correta é essencial para alimentar a partida e os demais sistemas sem danificar os equipamentos.",
    detail:
      "Polos cônicos de chumbo, bases de vedação e sinais de polaridade. Forma, diâmetro e posição dependem da aplicação.",
    inspection:
      "Inspecione fixação, corrosão e sinais de aquecimento com procedimento seguro. Não provoque curto entre os polos.",
    system: "Ligações",
  },
  {
    id: 4,
    name: "Tampa com respiros e pastilhas de segurança",
    description:
      "Fecha a carcaça e conduz os gases pelos respiros previstos no projeto. Elementos de segurança podem limitar a passagem de chama, sem eliminar o risco de ignição dos gases.",
    detail:
      "Cobertura moldada, canais de ventilação, saídas laterais e elementos porosos. O desenho é genérico e não representa válvulas VRLA de todos os modelos.",
    inspection:
      "Observe obstruções e danos externos. Mantenha fontes de ignição afastadas e não altere o sistema de ventilação.",
    system: "Fechamento",
  },
  {
    id: 5,
    name: "Caixa e divisórias dos elementos",
    description:
      "Contêm os conjuntos internos e o eletrólito, isolando os seis elementos entre si e sustentando sua fixação. A associação dos elementos em série forma a bateria de tensão nominal de doze volts deste exemplo.",
    detail:
      "Carcaça de polímero moldado com cantos arredondados, nervuras, base de retenção e seis compartimentos. O corte é virtual para revelar o interior.",
    inspection:
      "Trincas, vazamento, estufamento ou aquecimento anormal exigem interromper o uso e encaminhar para avaliação profissional.",
    system: "Estrutura",
  },
  {
    id: 6,
    name: "Bloco de placas positivas e negativas",
    description:
      "Reúne placas de polaridades alternadas, separadores e ligações de cada elemento. A interação eletroquímica das placas com o eletrólito armazena e fornece energia.",
    detail:
      "Pacotes verticais repetidos nos seis elementos. A quantidade, dimensões e composição das placas variam com o projeto e a capacidade.",
    inspection:
      "O conjunto interno não é acessível para inspeção comum. A condição da bateria deve ser investigada por testes externos compatíveis.",
    system: "Elementos",
  },
  {
    id: 7,
    name: "Conexões internas e barramentos",
    description:
      "Reúnem placas da mesma polaridade em cada elemento e realizam as ligações em série entre elementos. Conduzem a corrente até os polos terminais.",
    detail:
      "Barramentos fundidos, pontes sobre as divisórias e ligações aos polos. Placas de polaridades opostas não são conectadas diretamente dentro do mesmo elemento.",
    inspection:
      "Defeitos internos podem orientar investigação, mas sintomas externos não confirmam uma conexão rompida sem testes apropriados.",
    system: "Ligações",
  },
  {
    id: 8,
    name: "Separador isolante microporoso",
    description:
      "Evita contato elétrico direto entre placas positivas e negativas e permite o transporte iônico pelo eletrólito. Ajuda a impedir curtos internos entre placas.",
    detail:
      "Lâmina clara com nervuras e estrutura porosa ilustrada. Polietileno em envelope é um exemplo; AGM usa uma manta de fibra de vidro e não o mesmo separador deste modelo.",
    inspection:
      "Não tente acessar o separador. Danos e curtos internos são hipóteses investigadas por testes e avaliação especializada.",
    system: "Elementos",
  },
  {
    id: 9,
    name: "Grade negativa expandida",
    description:
      "Sustenta o material ativo da placa negativa e participa da condução da corrente. A malha proporciona suporte e distribuição elétrica dentro da placa.",
    detail:
      "Grade vazada em padrão de losangos, com moldura e ligação superior. A construção expandida é um exemplo; existem outras tecnologias de fabricação de grades.",
    inspection:
      "A grade só é exibida separadamente para estudo. Corrosão, perda de material e falhas internas não devem ser diagnosticadas apenas pela aparência externa da bateria.",
    system: "Placas",
  },
  {
    id: 10,
    name: "Bandeira ou lingueta de ligação",
    description:
      "É a extensão condutora da placa que permite sua ligação ao barramento da polaridade correspondente. Faz parte do caminho elétrico entre a grade e o conjunto de ligação.",
    detail:
      "Apresentada ampliada e separada na explosão virtual para identificação. Na bateria real, normalmente integra a placa e a união ao barramento; não é uma peça de manutenção avulsa.",
    inspection:
      "Não há inspeção rotineira direta desta região. Falhas de ligação exigem diagnóstico especializado.",
    system: "Ligações",
  },
  {
    id: 11,
    name: "Placa negativa com material ativo",
    description:
      "Combina a grade condutora com o material ativo à base de chumbo esponjoso no estado carregado. Participa das reações reversíveis de descarga e recarga.",
    detail:
      "Superfície cinza porosa sobre a grade. Um recorte didático permite reconhecer o suporte metálico, sem representar uma placa realmente quebrada.",
    inspection:
      "Não abra a bateria para observar placas. Sulfatação ou perda de capacidade precisam de investigação adequada, não de conclusão por um sintoma isolado.",
    system: "Placas",
  },
  {
    id: 12,
    name: "Placa positiva com material ativo",
    description:
      "Combina a grade condutora com material ativo à base de dióxido de chumbo no estado carregado. Atua em conjunto com a placa negativa e o eletrólito para fornecer energia.",
    detail:
      "Material ativo em tom castanho, moldura e lingueta. Cores são didáticas e não constituem critério de diagnóstico ou indicação de carga.",
    inspection:
      "O interior contém materiais perigosos. Avalie capacidade, alimentação e carregamento pelos procedimentos externos previstos para a aplicação.",
    system: "Placas",
  },
] as const;
export type BatteryPart = (typeof batteryParts)[number];
export type BatteryState = {
  explosion: number;
  cutaway: boolean;
  selected: number;
  mode: "discharge" | "charge";
  automatic: boolean;
};
export const initialBatteryState: BatteryState = {
  explosion: 0.7,
  cutaway: true,
  selected: 6,
  mode: "discharge",
  automatic: false,
};
export const batteryImage = (id: number) =>
  `/images/battery/component-${String(id).padStart(2, "0")}.png`;
export function filterBatteryParts(query: string, system = "Todos") {
  const normalized = (v: string) =>
    v
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  const q = normalized(query);
  return batteryParts.filter(
    (p) =>
      (system === "Todos" || p.system === system) &&
      (!q ||
        (/^\d+$/.test(q)
          ? p.id === Number(q)
          : normalized(p.name + " " + p.description + " " + p.detail).includes(
              q,
            ))),
  );
}
