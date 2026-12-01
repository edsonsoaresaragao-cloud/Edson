import Link from "next/link";
import { evaluationReturnPath } from "@/lib/vehicle-evaluation/return-path";
import { ActionForm, Field } from "@/components/forms";
import { PageHeading } from "@/components/content";
export const metadata = { title: "Entrar" };
export default async function Login({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const next = evaluationReturnPath((await searchParams).next);
  return (
    <div className="container auth-wrap">
      <PageHeading
        title="Bom ter você por aqui."
        description="Entre para acessar os treinamentos e acompanhar seu aprendizado."
      />
      <ActionForm action="login" className="card" submitLabel="Entrar">
        {next && <input type="hidden" name="next" value={next} />}
        <Field label="E-mail" name="email" type="email" required />
        <Field label="Senha" name="password" type="password" required />
      </ActionForm>
      <div className="auth-links">
        <Link href="/cadastro">Criar conta</Link>
        <Link href="/recuperar-senha">Esqueci minha senha</Link>
      </div>
    </div>
  );
}
