"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  batteryParts,
  batteryImage,
  filterBatteryParts,
  initialBatteryState,
  type BatteryState,
} from "@/lib/battery-parts";
import type { BatteryRenderer } from "@/lib/battery-renderer";
import { ModelZoomControls } from "./model-zoom-controls";
import { usePartNarration } from "./use-part-narration";
import { PartNarrationControls } from "./part-narration-controls";
function BatteryPicture({
  id,
  className = "",
  thumbnail = false,
}: {
  id: number;
  className?: string;
  thumbnail?: boolean;
}) {
  const part = batteryParts[id - 1];
  // Native images keep each component's original render available without an image service.
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      className={className}
      src={batteryImage(id)}
      width={512}
      height={512}
      alt={thumbnail ? "" : `Renderização 3D: ${part.name}`}
      loading="lazy"
      decoding="async"
    />
  );
}
export function BatteryExplorer() {
  const [state, setState] = useState(initialBatteryState),
    [paused, setPaused] = useState(false),
    [status, setStatus] = useState<"loading" | "ready" | "fallback">("loading"),
    [query, setQuery] = useState(""),
    [system, setSystem] = useState("Todos");
  const host = useRef<HTMLDivElement>(null),
    controller = useRef<BatteryRenderer | null>(null),
    latest = useRef({ state, paused });
  const narration = usePartNarration(),
    { speak } = narration;
  const select = useCallback(
    (id: number) => {
      const part = batteryParts.find((p) => p.id === id);
      if (!part) return;
      setState((s) => ({ ...s, selected: id }));
      speak(part);
    },
    [speak],
  );
  useEffect(() => {
    latest.current = { state, paused };
  }, [state, paused]);
  useEffect(() => {
    let cancelled = false;
    const fallback = () => {
      if (!cancelled) {
        setStatus("fallback");
        setPaused(true);
      }
    };
    import("@/lib/battery-renderer")
      .then(({ createBatteryRenderer }) => {
        if (cancelled || !host.current) return;
        try {
          controller.current = createBatteryRenderer(
            host.current,
            latest.current.state,
            select,
            fallback,
          );
          controller.current.setPaused(latest.current.paused);
          setStatus("ready");
        } catch {
          fallback();
        }
      })
      .catch(fallback);
    return () => {
      cancelled = true;
      controller.current?.dispose();
      controller.current = null;
    };
  }, [select]);
  useEffect(() => {
    controller.current?.setState(state);
  }, [state]);
  useEffect(() => {
    controller.current?.setPaused(paused);
  }, [paused]);
  const selected = batteryParts[state.selected - 1],
    filtered = filterBatteryParts(query, system);
  function selectFromCard(id: number) {
    select(id);
    document.getElementById("battery-interactive")?.scrollIntoView({
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "auto"
        : "smooth",
      block: "start",
    });
  }
  return (
    <>
      <section
        id="battery-interactive"
        className="suspension-explorer battery-explorer"
        aria-labelledby="battery-title"
        data-renderer={status}
      >
        <div className="suspension-heading">
          <div>
            <span className="eyebrow">EXPLORE / BATERIA CHUMBO-ÁCIDO</span>
            <h2 id="battery-title">Por dentro da energia da partida.</h2>
            <p>
              Gire, separe as camadas e selecione cada componente para ouvir seu
              nome e sua função.
            </p>
          </div>
          <span className="suspension-count">12 componentes</span>
        </div>
        <div className="suspension-layout">
          <div>
            <div
              className="suspension-toolbar"
              role="group"
              aria-label="Visualização da bateria"
            >
              <button
                type="button"
                aria-pressed={
                  state.explosion === 0 && !state.cutaway && !state.automatic
                }
                onClick={() =>
                  setState((s) => ({
                    ...s,
                    explosion: 0,
                    cutaway: false,
                    automatic: false,
                  }))
                }
              >
                Montada
              </button>
              <button
                type="button"
                aria-pressed={state.explosion === 1 && !state.automatic}
                onClick={() =>
                  setState((s) => ({
                    ...s,
                    explosion: 1,
                    cutaway: true,
                    automatic: false,
                  }))
                }
              >
                Vista explodida
              </button>
              <button
                type="button"
                aria-pressed={
                  state.cutaway && state.explosion === 0 && !state.automatic
                }
                onClick={() =>
                  setState((s) => ({
                    ...s,
                    cutaway: !(s.cutaway && s.explosion === 0),
                    explosion: 0,
                    automatic: false,
                  }))
                }
              >
                Corte didático
              </button>
              <button
                type="button"
                aria-pressed={state.automatic}
                disabled={status !== "ready"}
                onClick={() => {
                  setState((s) => ({
                    ...s,
                    automatic: !s.automatic,
                    cutaway: true,
                  }));
                  setPaused(false);
                }}
              >
                Animar montagem
              </button>
              <button
                type="button"
                aria-pressed={paused}
                disabled={status !== "ready"}
                onClick={() => setPaused((p) => !p)}
              >
                {paused ? "Reproduzir animação" : "Pausar animação"}
              </button>
              <ModelZoomControls
                disabled={status !== "ready"}
                onZoom={(factor) => controller.current?.zoomView(factor)}
              />
              <button
                type="button"
                disabled={status !== "ready"}
                onClick={() => controller.current?.resetView()}
              >
                Restaurar câmera
              </button>
            </div>
            <PartNarrationControls narration={narration} part={selected} />
            <div className="suspension-stage">
              <div
                ref={host}
                className="suspension-canvas"
                role="group"
                aria-label="Bateria 3D: peças selecionáveis também disponíveis na lista"
              />
              {status !== "ready" && (
                <div className="suspension-fallback">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src="/images/battery/overview.png"
                    width={1200}
                    height={800}
                    alt="Vista explodida ilustrada da bateria com placas, separadores e cobertura"
                    style={{
                      objectFit: "contain",
                      width: "100%",
                      maxHeight: "85%",
                    }}
                  />
                  <p>
                    {status === "loading"
                      ? "Carregando bateria 3D…"
                      : "Visualização 3D indisponível: use as imagens e a lista interativa abaixo."}
                  </p>
                </div>
              )}
              <span className="suspension-stage-label">
                SEIS ELEMENTOS / EXEMPLO DIDÁTICO 12 V
              </span>
            </div>
            <p className="suspension-hint">
              Arraste para girar; clique nas peças, nos números ou na lista. As
              placas não se movimentam durante o funcionamento real.
            </p>
            <div className="suspension-controls">
              <label>
                Separação das peças{" "}
                <output>
                  {state.automatic
                    ? "Animação automática"
                    : Math.round(state.explosion * 100) + "%"}
                </output>
                <input
                  type="range"
                  aria-label="Separação das peças da bateria"
                  min={0}
                  max={100}
                  value={Math.round(state.explosion * 100)}
                  disabled={status !== "ready" || state.automatic}
                  onChange={(e) =>
                    setState((s) => ({
                      ...s,
                      explosion: Number(e.target.value) / 100,
                      automatic: false,
                    }))
                  }
                />
              </label>
              <label>
                Fluxo de energia{" "}
                <output>
                  {state.mode === "charge" ? "Recarga" : "Descarga"}
                </output>
                <select
                  aria-label="Modo de energia da bateria"
                  value={state.mode}
                  onChange={(e) =>
                    setState((s) => ({
                      ...s,
                      mode: e.target.value as BatteryState["mode"],
                    }))
                  }
                >
                  <option value="discharge">
                    Descarga: alimentando o circuito
                  </option>
                  <option value="charge">Recarga: recebendo energia</option>
                </select>
              </label>
            </div>
            <div
              className="suspension-detail"
              aria-live="polite"
              aria-atomic="true"
            >
              <BatteryPicture
                id={selected.id}
                className="battery-detail-image"
              />
              <div>
                <span className="suspension-number">{selected.id}</span>
                <h3>{selected.name}</h3>
                <p>{selected.description}</p>
                <small>{selected.detail}</small>
                <small>Imagem individual: renderização 3D didática.</small>
              </div>
            </div>
            <BatteryFlow mode={state.mode} />
          </div>
          <aside
            className="suspension-parts"
            aria-label="Componentes da bateria"
          >
            <h3>Uma peça de cada vez.</h3>
            <p>Selecione para destacar e ouvir.</p>
            <ol>
              {batteryParts.map((p) => (
                <li key={p.id}>
                  <button
                    type="button"
                    aria-pressed={p.id === state.selected}
                    aria-label={`${p.id} · ${p.name}`}
                    onClick={() => select(p.id)}
                  >
                    <BatteryPicture id={p.id} thumbnail />
                    <span className="suspension-number">{p.id}</span>
                    <span>{p.name}</span>
                  </button>
                </li>
              ))}
            </ol>
          </aside>
        </div>
        <p className="suspension-note">
          Explosão virtual para estudo, inspirada na referência enviada. Não
          abra uma bateria real: há ácido corrosivo, chumbo e gases inflamáveis.
          Posições, materiais, válvulas e componentes variam conforme o
          fabricante e a tecnologia.
        </p>
      </section>
      <section
        className="battery-parts-catalog"
        aria-labelledby="battery-library-title"
      >
        <span className="eyebrow">IDENTIFICAÇÃO / IMAGENS INDIVIDUAIS</span>
        <h2 id="battery-library-title">Conheça cada componente.</h2>
        <p>
          Uma imagem própria para cada número, com função e limites da inspeção.
          As imagens são renderizações do modelo, não fotografias de uma bateria
          desmontada.
        </p>
        <div className="battery-card-search">
          <label>
            Pesquisar componente
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Número, nome ou função…"
            />
          </label>
          <label>
            Conjunto
            <select value={system} onChange={(e) => setSystem(e.target.value)}>
              {["Todos", ...new Set(batteryParts.map((p) => p.system))].map(
                (s) => (
                  <option key={s}>{s}</option>
                ),
              )}
            </select>
          </label>
          <button
            type="button"
            onClick={() => {
              setQuery("");
              setSystem("Todos");
            }}
          >
            Limpar pesquisa
          </button>
        </div>
        <p role="status">{filtered.length} de 12 componentes</p>
        <div className="battery-card-grid">
          {filtered.map((p) => (
            <article
              className="battery-card"
              key={p.id}
              data-selected={state.selected === p.id}
            >
              <button
                className="battery-photo-button"
                type="button"
                aria-label={"Selecionar imagem: " + p.name}
                onClick={() => select(p.id)}
              >
                <BatteryPicture id={p.id} />
              </button>
              <small>Renderização 3D · componente {p.id}</small>
              <h3>
                <button
                  type="button"
                  className="battery-part-title"
                  onClick={() => select(p.id)}
                  aria-label={"Selecionar peça: " + p.name}
                >
                  {p.id}. {p.name}
                </button>
              </h3>
              <p>{p.description}</p>
              <details>
                <summary>Detalhes e inspeção</summary>
                <p>{p.detail}</p>
                <p>{p.inspection}</p>
              </details>
              <div className="battery-card-actions">
                <button type="button" onClick={() => selectFromCard(p.id)}>
                  Destacar no modelo
                </button>
                <button type="button" onClick={() => select(p.id)}>
                  Ouvir nome e função
                </button>
              </div>
            </article>
          ))}
        </div>
        {!filtered.length && (
          <p className="battery-empty">
            Nenhum componente encontrado. Tente outro nome ou limpe a pesquisa.
          </p>
        )}
      </section>
      <BatteryTechnicalNotes />
    </>
  );
}
function BatteryFlow({ mode }: { mode: BatteryState["mode"] }) {
  const charge = mode === "charge";
  return (
    <section className="battery-flow" aria-label="Funcionamento eletroquímico">
      <h3>
        {charge
          ? "Recarga: energia elétrica volta a ser armazenada"
          : "Descarga: energia química alimenta o circuito"}
      </h3>
      <svg
        viewBox="0 0 610 145"
        role="img"
        aria-label={
          charge
            ? "No circuito externo da bateria, o carregamento inverte o sentido do fluxo de elétrons da descarga"
            : "Na descarga, elétrons percorrem o circuito externo do terminal negativo ao positivo"
        }
      >
        <rect x="25" y="49" width="118" height="73" rx="13" fill="#526878" />
        <text x="57" y="91">
          Negativo −
        </text>
        <rect x="468" y="49" width="118" height="73" rx="13" fill="#963b2e" />
        <text x="494" y="91">
          Positivo +
        </text>
        <path className="flow-wire" d="M84 49V24H525V49" />
        <path className="flow-wire" d="M143 95H468" strokeDasharray="7 7" />
        <circle cx="305" cy="24" r="20" />
        <text x="296" y="29" style={{ fill: "#192c3e" }}>
          e⁻
        </text>
        <path
          d={
            charge
              ? "M240 17L228 24L240 31M382 17L370 24L382 31"
              : "M228 17L240 24L228 31M370 17L382 24L370 31"
          }
          fill="none"
          stroke="#ffd36a"
          strokeWidth="4"
        />
        <text x="193" y="125">
          Eletrólito: transporte de íons
        </text>
        <text x="198" y="69">
          {charge
            ? "Alternador / carregador adequado"
            : "Consumidores do veículo"}
        </text>
      </svg>
      <p>
        {charge
          ? "Uma fonte externa adequada fornece energia e favorece a reversão das reações. A estratégia de carga depende da bateria, da temperatura, do estado de carga e do controle do veículo."
          : "No estado carregado, chumbo na placa negativa, dióxido de chumbo na positiva e eletrólito de ácido sulfúrico participam das reações. Na descarga, forma-se sulfato de chumbo em ambas as placas e aumenta a proporção de água no eletrólito."}{" "}
        As setas mostram elétrons no circuito externo; no eletrólito, a condução
        é iônica. A animação não mede corrente, tensão ou capacidade.
      </p>
    </section>
  );
}
function BatteryTechnicalNotes() {
  return (
    <>
      <div className="battery-notice">
        A vista é de uma bateria de partida chumbo-ácido inundada genérica. EFB
        e AGM têm diferenças construtivas; em AGM, o eletrólito é absorvido em
        manta de fibra de vidro. Bateria de tração de veículo elétrico é outro
        sistema.
      </div>
      <section
        className="battery-theory"
        aria-label="Inspeção, manutenção e funcionamento da bateria"
      >
        <article>
          <h3>Convencional, EFB e AGM</h3>
          <p>
            <strong>Convencional:</strong> construção inundada, com necessidades
            de manutenção definidas pelo fabricante.
          </p>
          <p>
            <strong>EFB:</strong> bateria inundada aprimorada, projetada para
            maior exigência de ciclos em aplicações previstas.
          </p>
          <p>
            <strong>AGM:</strong> eletrólito retido em manta de fibra de vidro e
            construção regulada por válvula. Não é o mesmo conjunto interno
            ilustrado aqui.
          </p>
          <p>
            A escolha deve respeitar tecnologia, dimensões, capacidade, corrente
            de partida, polaridade, ventilação e eventuais procedimentos de
            registro da bateria no veículo.
          </p>
        </article>
        <article>
          <h3>Inspeção externa</h3>
          <ul>
            <li>
              Observe fixação, trincas, estufamento, umidade e sinais de
              aquecimento.
            </li>
            <li>
              Verifique terminais e cabos: corrosão, folga, oxidação e
              integridade das proteções.
            </li>
            <li>
              Consulte o manual para medir tensão, capacidade e funcionamento do
              sistema de carga.
            </li>
            <li>
              Uma medição isolada de tensão ou a cor do olho mágico não comprova
              a capacidade de partida.
            </li>
          </ul>
        </article>
        <article>
          <h3>Como interpretar as medições</h3>
          <p>
            Condição de repouso, temperatura, estado de carga, tempo após
            carregamento e demanda elétrica influenciam a leitura. Em sistemas
            inteligentes, a tensão com o motor funcionando pode variar conforme
            a estratégia de controle.
          </p>
          <p>
            Compare resultados com o procedimento da aplicação e com o
            equipamento de teste. Este material não impõe tensão universal de
            aprovação, intervalo de troca ou valor único de corrente de partida.
          </p>
        </article>
        <article>
          <h3>Sintomas e investigação</h3>
          <ul>
            <li>
              <strong>Dificuldade na partida:</strong> investigue bateria,
              conexões, motor de partida e condições do motor.
            </li>
            <li>
              <strong>Descarga recorrente:</strong> considere uso, estado da
              bateria, consumo parasita e sistema de carga.
            </li>
            <li>
              <strong>Luz de bateria no painel:</strong> pode indicar falha no
              sistema de carga; não confirma sozinha uma bateria defeituosa.
            </li>
            <li>
              <strong>Estufamento ou vazamento:</strong> interrompa a utilização
              e providencie avaliação profissional.
            </li>
          </ul>
        </article>
        <article>
          <h3>Manuseio e manutenção</h3>
          <p>
            Use proteção apropriada para olhos e mãos, ambiente ventilado e
            procedimento específico. Afaste chamas, cigarros, faíscas e objetos
            metálicos dos polos. Nunca abra bateria selada, improvise pontes ou
            aplique substâncias dentro da bateria.
          </p>
          <p>
            A limpeza externa, proteção dos terminais, remoção/instalação e
            carregamento devem seguir o fabricante. Sistemas eletrônicos podem
            exigir sequência e procedimentos próprios. Não desconecte a bateria
            com o motor funcionando.
          </p>
        </article>
        <article>
          <h3>Descarte e fontes</h3>
          <p>
            Chumbo e eletrólito exigem coleta adequada. Entregue a bateria usada
            a um ponto autorizado ou ao estabelecimento participante da
            logística reversa. Não descarte no lixo comum e não despeje o
            conteúdo no ambiente.
          </p>
          <p>
            Imagem enviada pelo usuário usada como referência visual; modelo e
            imagens individuais produzidos para o portal. Confirme procedimentos
            na documentação da aplicação.
          </p>
          <p className="battery-reference-links">
            <a
              href="https://www.moura.com.br/pdf/EFB_AGM.pdf"
              target="_blank"
              rel="noopener noreferrer"
            >
              Moura — informações do fabricante ↗
            </a>
            <br />
            <a
              href="https://www.heliar.com/a-heliar/tecnologia"
              target="_blank"
              rel="noopener noreferrer"
            >
              Heliar — informações do fabricante ↗
            </a>
          </p>
        </article>
      </section>
    </>
  );
}
