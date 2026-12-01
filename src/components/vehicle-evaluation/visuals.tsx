"use client";
import { useState } from "react";
import {
  AlertTriangle,
  BatteryCharging,
  Droplets,
  Thermometer,
  CircleAlert,
  ShieldAlert,
  Gauge,
  Car,
} from "lucide-react";
import { bodyRegions, views } from "@/lib/vehicle-evaluation/catalog";
export function BodyMap({
  view,
  selected,
  onSelect,
  marked = [],
}: {
  view: keyof typeof views;
  selected: string;
  onSelect: (v: string) => void;
  marked?: string[];
}) {
  const regions = bodyRegions[view];
  const side = view === "left" || view === "right";
  return (
    <div className="ve-bodymap">
      <svg
        viewBox="0 0 620 270"
        role="group"
        aria-label={"Mapa esquemático: " + views[view]}
      >
        <rect
          x="8"
          y="8"
          width="604"
          height="254"
          rx="20"
          fill="none"
          stroke="currentColor"
          opacity=".2"
        />
        <path
          d={
            side
              ? "M65 170 L90 110 L185 95 L235 55 L420 55 L480 108 L550 130 L560 185 L65 185 Z"
              : view === "top" || view === "bottom"
                ? "M190 30 Q310 5 430 30 L455 205 Q310 260 165 205 Z"
                : "M130 60 Q310 5 490 60 L525 185 L95 185 Z"
          }
          fill="currentColor"
          opacity=".12"
          stroke="currentColor"
          strokeWidth="3"
        />
        {side ? (
          <>
            <circle cx="170" cy="187" r="29" />
            <circle cx="470" cy="187" r="29" />
          </>
        ) : (
          <>
            <rect x="140" y="158" width="30" height="60" rx="10" />
            <rect x="450" y="158" width="30" height="60" rx="10" />
          </>
        )}
        {regions.map((region, i) => {
          const x = 70 + (i % 4) * 125,
            y = 83 + Math.floor(i / 4) * 59,
            active = selected === region,
            flag = marked.includes(region);
          return (
            <g
              key={region}
              role="button"
              tabIndex={0}
              aria-label={"Selecionar " + region}
              aria-pressed={active}
              onClick={() => onSelect(region)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelect(region);
                }
              }}
            >
              <title>{region}</title>
              <rect
                x={x}
                y={y}
                width="110"
                height="43"
                rx="8"
                fill={active ? "#ff8625" : flag ? "#7b2939" : "#183149"}
                stroke={active ? "#ffcd9e" : "#97b8cd"}
                strokeWidth="2"
              />
              <text
                x={x + 55}
                y={y + 26}
                textAnchor="middle"
                fill={active ? "#102035" : "#f5f8fa"}
                fontSize="14"
              >
                {i + 1}
                {flag ? " !" : ""}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="ve-map-legend">
        {regions.map((region, i) => (
          <button
            key={region}
            type="button"
            aria-pressed={selected === region}
            onClick={() => onSelect(region)}
          >
            {i + 1}. {region}
          </button>
        ))}
      </div>
      <small>
        Representação esquemática para localizar registros; não corresponde a
        uma fotografia nem a medidas da carroceria.
      </small>
    </div>
  );
}
const lamps = [
  {
    id: "oil",
    name: "Pressão de óleo",
    Icon: Droplets,
    function: "Alerta do sistema de lubrificação conforme o manual.",
    meaning:
      "Se permanecer acesa com o motor em funcionamento, pare em local seguro e interrompa o funcionamento conforme o manual.",
    causes:
      "Nível/condição, pressão, circuito de indicação ou falha mecânica precisam de investigação.",
    action:
      "Não continue rodando para testar; providencie avaliação e verificação por profissional.",
  },
  {
    id: "temperature",
    name: "Temperatura do motor",
    Icon: Thermometer,
    function: "Indicação de condição térmica do motor.",
    meaning:
      "Aviso de superaquecimento exige interromper a utilização em segurança conforme o manual.",
    causes:
      "Vazamento, circulação, ventilação, controle ou indicação são hipóteses a confirmar.",
    action:
      "Não abra o reservatório quente. Aguarde assistência e avaliação segura.",
  },
  {
    id: "brakes",
    name: "Freios",
    Icon: CircleAlert,
    function:
      "Aviso de freio de estacionamento ou falha do sistema, conforme aplicação.",
    meaning:
      "Diferencie acionamento normal de aviso persistente. Falha crítica de frenagem impede liberação.",
    causes:
      "Condições hidráulicas, de nível, estacionamento ou monitoramento devem ser verificadas.",
    action:
      "Não conduza se houver perda de eficiência, vazamento ou pedal anormal; peça assistência.",
  },
  {
    id: "battery",
    name: "Sistema de carga",
    Icon: BatteryCharging,
    function:
      "Monitoramento do sistema de carga; não identifica sozinho uma bateria defeituosa.",
    meaning:
      "Aviso durante funcionamento requer verificação do sistema específico.",
    causes:
      "Acionamento, conexões, controle, geração ou circuito de indicação.",
    action:
      "Registre a condição e consulte o manual; interrompa se houver aquecimento, odor, fumaça ou comprometimento de sistemas.",
  },
  {
    id: "engine",
    name: "Injeção / motor",
    Icon: Gauge,
    function: "Indicação do gerenciamento do motor e emissões.",
    meaning: "Luz fixa e piscante têm orientações específicas por veículo.",
    causes:
      "Há várias causas possíveis; leitura de DTC e testes são necessários.",
    action:
      "Consulte o manual. Falha intensa, perda de potência ou funcionamento inseguro exige interromper a utilização.",
  },
  {
    id: "airbag",
    name: "Airbag",
    Icon: ShieldAlert,
    function: "Autoteste e monitoramento do sistema de proteção suplementar.",
    meaning: "Aviso persistente pode indicar indisponibilidade da proteção.",
    causes:
      "Falha de alimentação, conexão ou sistema precisa de procedimento específico.",
    action:
      "Não faça ensaios elétricos em disparadores. Encaminhe a profissional habilitado.",
  },
  {
    id: "abs",
    name: "ABS / estabilidade",
    Icon: AlertTriangle,
    function:
      "Monitoramento dos controles eletrônicos de frenagem/estabilidade.",
    meaning: "Não presuma disponibilidade do recurso com aviso ativo.",
    causes:
      "Sensores, alimentação, conexões ou sistema precisam ser investigados.",
    action:
      "Siga o manual; combinação com falha de frenagem impede condução e liberação.",
  },
  {
    id: "tpms",
    name: "TPMS",
    Icon: Car,
    function:
      "Monitoramento de pressão ou condição do sistema conforme a aplicação.",
    meaning: "Aviso pode envolver pressão ou o próprio monitoramento.",
    causes:
      "Pressão, dano, identificação de sensores ou condições específicas.",
    action:
      "Inspecione os pneus em segurança e use a pressão da etiqueta/manual; não adote valor universal.",
  },
];
export function InstrumentPanel() {
  const [active, setActive] = useState(lamps[0]);
  return (
    <section className="ve-box">
      <h3>Painel de advertências</h3>
      <p>
        Representações educativas. Símbolos, cores e procedimentos variam por
        veículo; confirme no manual.
      </p>
      <div className="ve-lamps">
        {lamps.map((l) => (
          <button
            key={l.id}
            type="button"
            aria-pressed={active.id === l.id}
            onClick={() => setActive(l)}
          >
            <l.Icon size={27} />
            <span>{l.name}</span>
          </button>
        ))}
      </div>
      <article className="ve-warning-detail">
        <h4>{active.name}</h4>
        <p>
          <strong>Função: </strong>
          {active.function}
        </p>
        <p>
          <strong>Significado e gravidade: </strong>
          {active.meaning}
        </p>
        <p>
          <strong>Possíveis causas: </strong>
          {active.causes}
        </p>
        <p>
          <strong>Procedimento inicial: </strong>
          {active.action}
        </p>
      </article>
    </section>
  );
}
export function TireWearGuide() {
  return (
    <section className="ve-box">
      <h3>Como descrever o desgaste</h3>
      <div className="ve-wear-grid">
        {["Central", "Lateral", "Irregular"].map((type, i) => (
          <figure key={type}>
            <svg
              viewBox="0 0 160 150"
              role="img"
              aria-label={"Ilustração: desgaste " + type.toLowerCase()}
            >
              <rect
                x="32"
                y="10"
                width="96"
                height="125"
                rx="20"
                fill="#20394d"
                stroke="#b2c5d5"
              />
              {[0, 1, 2, 3, 4].map((n) => (
                <rect
                  key={n}
                  x={42 + n * 15}
                  y={20 + (i === 2 ? (n % 2) * 20 : 0)}
                  width="8"
                  height={i === 2 ? 90 - (n % 2) * 20 : 100}
                  rx="3"
                  fill={
                    (i === 0 && n === 2) ||
                    (i === 1 && (n === 0 || n === 4)) ||
                    (i === 2 && n % 2 === 0)
                      ? "#ff8625"
                      : "#abc7d8"
                  }
                />
              ))}
            </svg>
            <figcaption>
              {type}: descreva posições e medidas. A figura é ilustrativa, não
              confirma a causa.
            </figcaption>
          </figure>
        ))}
      </div>
      <p>
        Investigue pressão, carga, geometria e suspensão conforme as evidências.
        Use pressão e especificação da aplicação correta.
      </p>
    </section>
  );
}

export function EngineEvidenceGuide() {
  const signals = [
    [
      "Fumaça azulada",
      "#8ba9df",
      "Pode envolver óleo na combustão. Registre duração e consumo; investigue vedação, ventilação do cárter e demais hipóteses conforme a aplicação.",
    ],
    [
      "Fumaça preta",
      "#727b8c",
      "Pode envolver mistura/combustão e admissão. Compare parâmetros, condições de carga e testes do sistema de alimentação.",
    ],
    [
      "Branca persistente",
      "#e3e8ee",
      "Diferencie vapor em condições normais de emissão persistente. Correlacione níveis, temperatura e testes apropriados antes de concluir.",
    ],
    [
      "Condensação",
      "#b9dbe4",
      "Vapor que dissipa na partida fria pode ser condensação. Observe ambiente e duração; a aparência isolada não aprova nem condena o motor.",
    ],
  ];
  return (
    <div className="ve-form-grid">
      {signals.map(([name, color, text]) => (
        <article className="ve-item" key={name}>
          <svg
            viewBox="0 0 260 95"
            role="img"
            aria-label={"Ilustração esquemática: " + name}
          >
            <path
              d="M15 60H85V50H105V70H15Z"
              fill="none"
              stroke="currentColor"
              strokeWidth="5"
            />
            {[0, 1, 2, 3].map((i) => (
              <ellipse
                key={i}
                cx={125 + i * 27}
                cy={58 - i * 8}
                rx={14 + i * 4}
                ry={9 + i * 4}
                fill={color}
                opacity={0.75 - i * 0.12}
              />
            ))}
          </svg>
          <h4>{name}</h4>
          <p>{text}</p>
          <small>
            Ilustração educativa. Não representa diagnóstico ou fotografia real.
          </small>
        </article>
      ))}
    </div>
  );
}
export function ComponentComparison() {
  return (
    <div className="ve-form-grid">
      {[false, true].map((damaged) => (
        <article className="ve-item" key={String(damaged)}>
          <svg
            viewBox="0 0 260 110"
            role="img"
            aria-label={
              damaged
                ? "Coifa com rasgo ilustrado"
                : "Coifa sem dano externo aparente na ilustração"
            }
          >
            <path
              d="M10 55H60M200 55H250"
              stroke="currentColor"
              strokeWidth="12"
            />
            <path
              d="M60 38L78 20L95 85L113 20L131 85L149 20L167 85L185 20L200 38V72H60Z"
              fill="none"
              stroke={damaged ? "#f18b68" : "#67b997"}
              strokeWidth="5"
            />
            {damaged && (
              <path
                d="M117 35L135 49L119 64L140 78"
                fill="none"
                stroke="#ff7a45"
                strokeWidth="8"
              />
            )}
          </svg>
          <h4>{damaged ? "Rasgo ilustrado" : "Sem dano externo aparente"}</h4>
          <p>
            {damaged
              ? "Abertura pode permitir saída de lubrificante e entrada de contaminantes. Inspecione a articulação, fixações e condição de funcionamento antes de definir o reparo."
              : "Aparência íntegra é apenas uma evidência visual. Confirme fixações, vedação, folgas e condições do conjunto com procedimento seguro."}
          </p>
          <small>
            Comparação esquemática de coifa; não é uma fotografia nem
            comprovação de conformidade.
          </small>
        </article>
      ))}
    </div>
  );
}
