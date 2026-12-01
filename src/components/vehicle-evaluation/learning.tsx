"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { trainingLessons } from "@/lib/vehicle-evaluation/training";
import {
  components,
  systems,
  componentGuide,
  references,
} from "@/lib/vehicle-evaluation/catalog";
import {
  newEvaluation,
  type InspectionStatus,
} from "@/lib/vehicle-evaluation/model";
import {
  scoreEvaluation,
  financialSummary,
} from "@/lib/vehicle-evaluation/calculations";
import { useWorkspace } from "./workspace";
import { api, Box, Notice, StatusSelect, money } from "./primitives";
import {
  InstrumentPanel,
  TireWearGuide,
  EngineEvidenceGuide,
  ComponentComparison,
} from "./visuals";
type Progress = {
  progress: {
    moduleId: string;
    score: number;
    passed: boolean;
    attempts: number;
  }[];
  certificate: { id: string; createdAt: string } | null;
};
export function Training() {
  const { session } = useWorkspace();
  const [active, setActive] = useState<string>(trainingLessons[0].id),
    [level, setLevel] = useState("Todos"),
    [progress, setProgress] = useState<Progress>({
      progress: [],
      certificate: null,
    }),
    [notice, setNotice] = useState("");
  useEffect(() => {
    if (!session) return;
    const abort = new AbortController();
    api<Progress>("training", { signal: abort.signal })
      .then(setProgress)
      .catch((e) => {
        if (!abort.signal.aborted) setNotice(e.message);
      });
    return () => abort.abort();
  }, [session]);
  const lesson = trainingLessons.find((l) => l.id === active)!;
  const completed = progress.progress.filter((p) => p.passed).length;
  return (
    <>
      <Box title="Formação interna em avaliação técnica veicular">
        <p>
          Aprenda a observar, medir e registrar. Os exemplos são educativos e
          não substituem treinamento prático, documentação da aplicação ou
          habilitação profissional exigida.
        </p>
        <div className="ve-actions">
          <label className="ve-field">
            <span>Nível de aprendizagem</span>
            <select
              value={level}
              onChange={(e) => {
                const value = e.target.value;
                setLevel(value);
                if (value !== "Todos" && lesson.level !== value)
                  setActive(trainingLessons.find((l) => l.level === value)!.id);
              }}
            >
              {["Todos", "Básico", "Intermediário", "Avançado"].map((l) => (
                <option key={l}>{l}</option>
              ))}
            </select>
          </label>
          <span>
            {completed} / {trainingLessons.length} módulos concluídos
          </span>
          <Link className="ve-button ve-secondary" href="/explodedview">
            Explorar o atlas 3D de motores ↗
          </Link>
          <Link
            className="ve-button ve-secondary"
            href="/videos?q=avalia%C3%A7%C3%A3o%20veicular"
          >
            Vídeos publicados no portal ↗
          </Link>
        </div>
        <progress
          className="ve-progress"
          value={completed}
          max={trainingLessons.length}
          aria-label="Progresso no treinamento"
        />
        {!session && (
          <Notice>
            O conteúdo é público.{" "}
            <Link href="/login?next=%2Favaliacao-veicular%2Ftreinamento">
              Entre na sua conta
            </Link>{" "}
            para registrar os questionários e o progresso.
          </Notice>
        )}
        {notice && <Notice>{notice}</Notice>}
        {progress.certificate && (
          <a
            className="ve-button"
            href="/api/vehicle-evaluation/training/certificate"
            download
          >
            Baixar certificado interno de conclusão
          </a>
        )}
      </Box>
      <div className="ve-learn-grid">
        <nav className="ve-lesson-list" aria-label="Módulos de aprendizagem">
          {trainingLessons
            .filter((l) => level === "Todos" || l.level === level)
            .map((l) => (
              <button
                type="button"
                key={l.id}
                aria-pressed={l.id === active}
                onClick={() => setActive(l.id)}
              >
                <small>
                  {l.level} ·{" "}
                  {progress.progress.find((p) => p.moduleId === l.id)?.passed
                    ? "Concluído"
                    : "Disponível"}
                </small>
                {l.title}
              </button>
            ))}
        </nav>
        <article className="ve-box">
          <span className="ve-eyebrow">{lesson.level}</span>
          <h2>{lesson.title}</h2>
          <p>{lesson.body}</p>
          <Notice>{lesson.example}</Notice>
          <h3>Aplicação na inspeção</h3>
          <ol>
            <li>Identifique sistema, versão e condição do ensaio.</li>
            <li>Registre o que foi observado e a referência consultada.</li>
            <li>
              Formule hipóteses, realize testes permitidos e documente
              resultados.
            </li>
            <li>
              Declare limitações e encaminhe o que não puder ser confirmado.
            </li>
          </ol>
          {lesson.id === "motor" && <EngineEvidenceGuide />}
          {lesson.id === "transmissao" && <ComponentComparison />}
          {lesson.id === "eletrica" && <InstrumentPanel />}
          {lesson.id === "pneus" && <TireWearGuide />}
          <Quiz
            key={lesson.id}
            lesson={lesson}
            enabled={!!session}
            onResult={(result) => {
              setProgress(result);
              setNotice(
                "Resultado registrado: " +
                  result.score +
                  "%. " +
                  (result.passed
                    ? "Módulo concluído."
                    : "Revise o conteúdo e tente novamente."),
              );
            }}
          />
          <p className="ve-disclaimer">
            O certificado comprova apenas a conclusão dos módulos internos. Não
            é habilitação profissional oficial, registro em conselho ou laudo de
            segurança.
          </p>
        </article>
      </div>
      <LearningSimulation />
      <Sources />
    </>
  );
}
function Quiz({
  lesson,
  enabled,
  onResult,
}: {
  lesson: (typeof trainingLessons)[number];
  enabled: boolean;
  onResult: (value: Progress & { score: number; passed: boolean }) => void;
}) {
  const [answers, setAnswers] = useState<number[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          const result = await api<
            Progress & { score: number; passed: boolean }
          >("training", {
            method: "POST",
            body: JSON.stringify({ moduleId: lesson.id, answers }),
          });
          onResult(result);
          setError("");
        } catch (e) {
          setError(e instanceof Error ? e.message : "Falha ao registrar.");
        } finally {
          setBusy(false);
        }
      }}
    >
      <h3>Verificação de aprendizagem</h3>
      {lesson.questions.map((q, index) => (
        <fieldset className="ve-quiz" key={q.prompt}>
          <legend>
            {index + 1}. {q.prompt}
          </legend>
          {q.options.map((option, i) => (
            <label key={option}>
              <input
                type="radio"
                name={lesson.id + "-" + index}
                value={i}
                checked={answers[index] === i}
                onChange={() =>
                  setAnswers((old) => {
                    const next = [...old];
                    next[index] = i;
                    return next;
                  })
                }
              />
              {option}
            </label>
          ))}
        </fieldset>
      ))}
      <button
        className="ve-button"
        disabled={
          !enabled ||
          busy ||
          lesson.questions.some((_, i) => answers[i] === undefined)
        }
      >
        Registrar respostas
      </button>
      {error && <Notice error>{error}</Notice>}
    </form>
  );
}
export function ChecklistReference() {
  const [group, setGroup] = useState("engine"),
    [q, setQ] = useState("");
  return (
    <>
      <Box title="Modelo de inspeção e critérios">
        <div className="ve-form-grid">
          <label className="ve-field">
            <span>Sistema do modelo</span>
            <select value={group} onChange={(e) => setGroup(e.target.value)}>
              {systems.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <label className="ve-field">
            <span>Buscar no checklist</span>
            <input value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
        </div>
        <p>
          Este é o modelo de referência. Para registrar uma inspeção com
          persistência e evidências, inicie uma avaliação na sua empresa.
        </p>
        {components
          .filter(
            (c) =>
              c.system === group &&
              c.name.toLowerCase().includes(q.toLowerCase()),
          )
          .map((c) => {
            const guide = componentGuide(c.id)!;
            return (
              <details className="ve-item" key={c.id}>
                <summary>{c.name}</summary>
                <p>
                  <strong>Função: </strong>
                  {guide.function}
                </p>
                <p>
                  <strong>Como inspecionar: </strong>
                  {guide.how}
                </p>
                <p>
                  <strong>Ferramentas: </strong>
                  {guide.tools}
                </p>
                <p>
                  <strong>Sintomas e possíveis causas: </strong>
                  {guide.causes}
                </p>
                <p>
                  <strong>Consequências: </strong>
                  {guide.consequences}
                </p>
                <p>
                  <strong>Critérios: </strong>
                  {guide.criteria}
                </p>
                <Notice>{guide.safetyNote}</Notice>
              </details>
            );
          })}
        <Link className="ve-button" href="/avaliacao-veicular/nova">
          Iniciar avaliação real
        </Link>
      </Box>
      <Sources />
    </>
  );
}
export function DiagnosticLearning({
  maintenance = false,
}: {
  maintenance?: boolean;
}) {
  const [stage, setStage] = useState(0);
  const steps = [
    {
      name: "Observação",
      text: "Descreva o sintoma, contexto, duração e condições sem atribuir causa antes dos testes.",
    },
    {
      name: "Hipóteses",
      text: "Liste causas possíveis e o que permitiria diferenciá-las. Sintoma ou DTC isolado não condena o componente.",
    },
    {
      name: "Teste",
      text: "Use procedimento, ferramenta e referência da aplicação. Se não houver condições seguras, interrompa e registre a limitação.",
    },
    {
      name: "Interpretação",
      text: "Compare com a especificação correta. Registre evidências favoráveis e contrárias à hipótese.",
    },
    {
      name: "Decisão",
      text: "Registre resultado, recomendação, pendências e necessidade de confirmação por profissional. Não libere com condição crítica.",
    },
  ];
  return (
    <>
      <Box
        title={
          maintenance
            ? "Manutenção com histórico comprovável"
            : "Diagnóstico por evidências"
        }
      >
        {maintenance ? (
          <>
            <p>
              O módulo não cria intervalos, torques ou especificações. Registre
              referência do fabricante, comprovante, data e quilometragem. O
              histórico real de cada veículo fica na sua avaliação.
            </p>
            <ul>
              {components
                .filter((c) => c.system === "maintenance")
                .map((c) => (
                  <li key={c.id}>{c.name}</li>
                ))}
            </ul>
            <Notice>
              Sem fonte ou comprovante, registre Especificação não confirmada ou
              Histórico não comprovado. A ausência de comprovação não equivale a
              serviço realizado.
            </Notice>
          </>
        ) : (
          <>
            <div className="ve-steps">
              {steps.map((s, i) => (
                <button
                  type="button"
                  key={s.name}
                  aria-pressed={stage === i}
                  onClick={() => setStage(i)}
                >
                  {i + 1}. {s.name}
                </button>
              ))}
            </div>
            <h3>{steps[stage].name}</h3>
            <p>{steps[stage].text}</p>
            <h4>Exemplo educativo: alternador com tensão elevada</h4>
            <p>
              Registre instrumento e condição da leitura. Investigue bateria,
              conexões, aterramento, controle e estratégia de carga da
              aplicação. Compare com o procedimento específico; não adote tensão
              universal nem recomende troca sem confirmação.
            </p>
            <Link
              className="ve-button ve-secondary"
              href="/pecas?auto=Alternador%20com%20tens%C3%A3o%20elevada"
            >
              Pesquisar fontes técnicas ↗
            </Link>
          </>
        )}
        <div className="ve-actions">
          <Link className="ve-button" href="/avaliacao-veicular/nova">
            Registrar avaliação
          </Link>
          <Link
            className="ve-button ve-secondary"
            href="/avaliacao-veicular/historico"
          >
            Retomar veículo do histórico
          </Link>
        </div>
      </Box>
      {!maintenance && <InstrumentPanel />}
      <Sources />
    </>
  );
}
function LearningSimulation() {
  const [engine, setEngine] = useState<InspectionStatus>("unassessed"),
    [brakes, setBrakes] = useState<InspectionStatus>("unassessed");
  const d = newEvaluation("Exemplo fictício", "Ambiente didático");
  d.items["engine-1"].status = engine;
  d.items["brakes-16"].status = brakes;
  d.finance.days = 2;
  const score = scoreEvaluation(d),
    finance = financialSummary(d);
  return (
    <Box title="Simulação didática — dados fictícios">
      <p>
        Este exemplo não cadastra veículo e não emite relatório real. Altere
        dois registros e observe nota, cobertura e regra impeditiva.
      </p>
      <div className="ve-form-grid">
        <StatusSelect
          label="Exemplo: partida a frio"
          value={engine}
          onChange={setEngine}
        />
        <StatusSelect
          label="Exemplo: pedal de freio"
          value={brakes}
          onChange={setBrakes}
        />
      </div>
      <div className="ve-stat-grid">
        <div className="ve-stat">
          <strong>{score.score ?? "—"}/100</strong>
          <span>Índice parcial do exemplo</span>
        </div>
        <div className="ve-stat">
          <strong>{score.coverage ?? "—"}%</strong>
          <span>Cobertura do exemplo</span>
        </div>
        <div className="ve-stat">
          <strong>{money(finance.downtime)}</strong>
          <span>Exemplo: 2 dias × R$ 123,00</span>
        </div>
      </div>
      <Notice error={score.blockers.length > 0}>
        {score.blockers.length
          ? "A condição de freio impede liberação, independentemente da nota."
          : "A simulação não aprova o veículo: itens não avaliados continuam pendentes."}
      </Notice>
    </Box>
  );
}
export function Sources() {
  return (
    <Box title="Referências e alcance">
      <p>
        Os textos são orientações educativas gerais. Medidas, especificações e
        decisões sobre uma aplicação exigem o manual correto e avaliação
        profissional. As ilustrações são esquemáticas; fotografias de inspeções
        são enviadas por responsáveis autorizados.
      </p>
      <ul>
        {references.map((r) => (
          <li key={r.href}>
            <a
              href={r.href}
              target={r.href.startsWith("http") ? "_blank" : undefined}
              rel="noopener noreferrer"
            >
              {r.name} ↗
            </a>
          </li>
        ))}
      </ul>
    </Box>
  );
}
