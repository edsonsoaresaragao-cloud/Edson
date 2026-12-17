import Link from "next/link";
import { PageHeading } from "@/components/content";
export const metadata = {
  title: "OperaFrota",
  robots: { index: false, follow: false },
};
export default function OperaFrotaPending() {
  return (
    <div className="container auth-wrap">
      <PageHeading
        title="OperaFrota"
        description="Acesso à gestão de frota com e-mail @localiza.com confirmado."
      />
      <div className="card">
        <h2>Instalação em preparação</h2>
        <p>
          O acesso com e-mail e senha ficará disponível após a instalação do
          OperaFrota pelo responsável pelo site.
        </p>
        <p>Se você já usa o sistema, aguarde a liberação deste endereço.</p>
        <Link className="button" href="/contato">
          Falar com o responsável
        </Link>
      </div>
    </div>
  );
}
