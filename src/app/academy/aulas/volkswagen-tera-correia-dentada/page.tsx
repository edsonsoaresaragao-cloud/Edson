import Link from "next/link";
import { PageHeading } from "@/components/content";
import styles from "./lesson.module.css";

const videoId = "nSep2nGm7Ok";
const sourceUrl =
  "https://oficinabrasil.com.br/skfvertevo/noticia/volkswagen-tera-parte-2-detalha-montagem-correia-dentada";

export const metadata = {
  title: "Volkswagen Tera | Correia dentada e bomba d’água",
  description:
    "Aula complementar sobre sincronismo e arrefecimento do Volkswagen Tera, com vídeo, vista explodida esquemática e ficha de conferência.",
};

const checks = [
  "Identificar o código do motor e consultar o procedimento e as especificações do fabricante.",
  "Registrar a conferência do sincronismo e da tensão da correia.",
  "Registrar os torques prescritos e os pontos de fixação conferidos.",
  "Conferir a vedação da bomba, o nível do fluido e a ausência de vazamentos conforme o procedimento do fabricante.",
];

export default function VolkswagenTeraLesson() {
  return (
    <article className="container page-content">
      <PageHeading
        eyebrow="EDSON OFICINA ACADEMY / MOTORES"
        title="Volkswagen Tera — correia dentada e bomba d’água"
        description="Aula complementar sobre sincronismo do motor e sistema de arrefecimento."
      />
      <Link href="/academy/aulas" className="text-link">
        ← Voltar às aulas
      </Link>

      <section className="section" aria-labelledby="video-aula">
        <h2 id="video-aula">Montagem — parte 2</h2>
        <p>
          No Oficina Sem Filtro, Roberto Donofre explica os cuidados com o
          tensionamento da correia, a montagem da bomba d’água e a conferência
          do arrefecimento. A Oficina Brasil publicou a cobertura em 9 de
          dezembro de 2026.
        </p>
        <iframe
          className={styles.video}
          src={`https://www.youtube-nocookie.com/embed/${videoId}`}
          title="Oficina Sem Filtro — Volkswagen Tera, montagem da correia dentada e bomba d’água"
          loading="lazy"
          allow="accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture"
          allowFullScreen
        />
        <p className={styles.links}>
          <a className="text-link" href={`https://www.youtube.com/watch?v=${videoId}`}>
            Assistir no YouTube
          </a>
          <a className="text-link" href={sourceUrl}>Ler a publicação original</a>
        </p>
      </section>

      <section className="card section" aria-labelledby="vista-explodida">
        <h2 id="vista-explodida">Vista explodida esquemática</h2>
        <p>Ilustração didática, sem escala. A disposição varia conforme a motorização.</p>
        <div className={styles.parts}>
          <div>
            <span className={styles.belt} aria-hidden="true" />
            <h3>Correia de distribuição</h3>
            <p>Sincroniza o virabrequim com o comando de válvulas.</p>
          </div>
          <div>
            <span className={styles.tensioner} aria-hidden="true" />
            <h3>Tensor</h3>
            <p>Mantém a tensão de trabalho da correia de distribuição.</p>
          </div>
          <div>
            <span className={styles.pump} aria-hidden="true" />
            <h3>Bomba d’água</h3>
            <p>Faz circular o fluido pelo sistema de arrefecimento.</p>
          </div>
        </div>
        <Link href="/explodedview" className="text-link">Explorar o catálogo de motores</Link>
      </section>

      <section className="card section" aria-labelledby="ficha-conferencia">
        <h2 id="ficha-conferencia">Ficha de conferência</h2>
        <p>Marque os itens durante a revisão da aula.</p>
        <ul className={styles.checks}>
          {checks.map((check) => (
            <li key={check}>
              <label><input type="checkbox" /> {check}</label>
            </li>
          ))}
        </ul>
      </section>
    </article>
  );
}
