import Link from "next/link";
import {
  ClipboardCheck,
  GraduationCap,
  ShieldCheck,
  Camera,
  ChartNoAxesCombined,
  FileCheck2,
  ArrowUpRight,
} from "lucide-react";
import { components } from "@/lib/vehicle-evaluation/catalog";
import "./evaluation.css";
export const evaluationLinks = [
  ["", "Visão geral"],
  ["nova", "Nova avaliação"],
  ["historico", "Histórico"],
  ["checklist", "Checklist"],
  ["treinamento", "Treinamento"],
  ["diagnostico", "Diagnóstico"],
  ["manutencao", "Manutenção"],
  ["relatorios", "Relatórios"],
  ["dashboard", "Dashboard"],
] as const;
export function EvaluationNavigation({ active = "" }: { active?: string }) {
  return (
    <nav className="ve-nav" aria-label="Avaliação veicular">
      {evaluationLinks.map(([slug, label]) => (
        <Link
          key={slug}
          href={"/avaliacao-veicular" + (slug ? "/" + slug : "")}
          aria-current={slug === active ? "page" : undefined}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}
export function EvaluationLanding({
  initial = {},
}: {
  initial?: Record<string, string | undefined>;
}) {
  const params = new URLSearchParams();
  for (const key of ["brand", "model", "year"])
    if (initial[key]) params.set(key, initial[key]!.slice(0, 150));
  return (
    <section className="ve ve-landing" aria-label="Avaliação técnica veicular">
      <EvaluationNavigation />
      <div className="ve-hero">
        <div>
          <span className="ve-eyebrow">DO CONHECIMENTO À INSPEÇÃO</span>
          <h2>
            Uma avaliação começa
            <br />
            com boas evidências.
          </h2>
          <p>
            Inspecione, registre e acompanhe o veículo. Reúna checklist,
            avarias, fotografias e custos em um relatório técnico interno, com
            responsabilidade profissional.
          </p>
          <div className="ve-actions">
            <Link
              className="ve-button"
              href={
                "/avaliacao-veicular/nova" + (params.size ? "?" + params : "")
              }
            >
              <ClipboardCheck size={19} />
              Iniciar avaliação
              <ArrowUpRight size={16} />
            </Link>
            <Link
              className="ve-button ve-secondary"
              href="/avaliacao-veicular/treinamento"
            >
              Aprender a avaliar
            </Link>
          </div>
          <div className="ve-hero-facts">
            <span>{components.length} itens no modelo inicial</span>
            <span>Fotos privadas</span>
            <span>Nota e cobertura separadas</span>
          </div>
        </div>
        <div className="ve-hero-mark" aria-hidden="true">
          <CarSketch />
          <span>OBSERVAR · MEDIR · REGISTRAR</span>
        </div>
      </div>
      <div className="ve-mode-grid">
        <Link className="ve-mode" href="/avaliacao-veicular/treinamento">
          <GraduationCap size={28} />
          <span className="ve-eyebrow">MODO APRENDIZADO</span>
          <h3>Aprenda o que observar.</h3>
          <p>
            Estude sistemas, sinais de falha, ferramentas e critérios. Explore
            ilustrações, casos e questionários nos níveis básico, intermediário
            e avançado.
          </p>
          <strong>Explorar treinamento →</strong>
        </Link>
        <Link className="ve-mode" href="/avaliacao-veicular/nova">
          <ClipboardCheck size={28} />
          <span className="ve-eyebrow">MODO AVALIAÇÃO</span>
          <h3>Registre uma inspeção real.</h3>
          <p>
            Identifique o veículo, documente condições e anexos, acompanhe
            pendências e emita uma revisão do relatório com acesso autorizado.
          </p>
          <strong>Começar inspeção →</strong>
        </Link>
      </div>
      <div className="ve-features">
        {[
          [
            ShieldCheck,
            "Segurança antes da nota",
            "Condições críticas impedem condução e liberação.",
          ],
          [
            Camera,
            "Evidências organizadas",
            "Fotografias e documentos vinculados à avaliação.",
          ],
          [
            ChartNoAxesCombined,
            "Gestão por empresa",
            "Cobertura, custos, filiais e histórico de avaliações.",
          ],
          [
            FileCheck2,
            "Relatório rastreável",
            "Revisões preservadas e QR Code para consulta autorizada.",
          ],
        ].map(([Icon, title, body]) => {
          const I = Icon as typeof ShieldCheck;
          return (
            <article key={String(title)}>
              <I size={22} />
              <h3>{String(title)}</h3>
              <p>{String(body)}</p>
            </article>
          );
        })}
      </div>
      <p className="ve-disclaimer">
        O módulo apoia registros e decisões profissionais. Não substitui laudo
        cautelar oficial, certificação de segurança ou inspeção legal
        obrigatória.
      </p>
    </section>
  );
}
function CarSketch() {
  return (
    <svg viewBox="0 0 480 300">
      <path
        d="M55 190L85 132L164 117L215 70H333L379 124L427 148L438 206H48Z"
        fill="#1b3a52"
        stroke="#9ab9cb"
        strokeWidth="3"
      />
      <path
        d="M178 118L222 82H322L355 124Z"
        fill="#101e30"
        stroke="#ff8625"
        strokeWidth="2"
      />
      <circle
        cx="144"
        cy="205"
        r="34"
        fill="#0d1826"
        stroke="#9ab9cb"
        strokeWidth="4"
      />
      <circle
        cx="356"
        cy="205"
        r="34"
        fill="#0d1826"
        stroke="#9ab9cb"
        strokeWidth="4"
      />
      <path
        d="M70 168H416M267 83V188M376 137L399 142"
        stroke="#9ab9cb"
        strokeWidth="2"
      />
      {[
        [105, 138],
        [270, 140],
        [390, 170],
      ].map(([x, y]) => (
        <g key={x}>
          <circle cx={x} cy={y} r="9" fill="#ff8625" />
          <circle
            cx={x}
            cy={y}
            r="17"
            fill="none"
            stroke="#ff8625"
            opacity=".4"
          />
        </g>
      ))}
    </svg>
  );
}
