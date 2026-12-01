import { PageHeading } from "@/components/content";
export const metadata = { title: "Política de privacidade" };
export default function Privacy() {
  return (
    <div className="container page-content">
      <PageHeading title="Política de privacidade" />
      <article className="card prose">
        <h2>Responsável e contato</h2>
        <p>
          Edson, responsável pela EDSON OFICINA, Fortaleza, Ceará, Brasil.
          Solicitações sobre dados pessoais: formulário de contato ou WhatsApp
          +55 85 98140-8606.
        </p>
        <h2>Dados e finalidades</h2>
        <p>
          Tratamos nome, e-mail e hash da senha para manter sua conta;
          matrículas, respostas avaliadas e progresso para fornecer os
          treinamentos; registros de emissão para validar certificados; e
          mensagens de contato para responder às solicitações. Não armazenamos a
          senha em texto aberto. A execução do serviço solicitado fundamenta o
          tratamento necessário à conta e aos cursos. Registros mínimos de
          segurança apoiam a proteção do portal.
        </p>
        <h2>Avaliação técnica veicular</h2>
        <p>
          Empresas cadastradas mantêm identificação dos veículos, inspeções,
          fotos, documentos, estimativas, histórico de alterações e relatórios
          internos. O acesso depende da associação à empresa e do perfil
          atribuído. Evidências e PDFs deste módulo ficam privados no PostgreSQL
          e nos backups do servidor. O QR Code exige autenticação e autorização.
          O responsável pela empresa deve definir o prazo de guarda e atender às
          solicitações dos titulares.
        </p>
        <p>
          O modo offline é opcional: rascunhos e anexos pendentes são
          criptografados no navegador, com chave limitada à sessão da aba.
          Encerrar a sessão remove as chaves e os dados locais; fechar a aba
          pode impedir a recuperação de alterações ainda não sincronizadas. Em
          equipamentos compartilhados, encerre a sessão ao terminar. O
          assistente externo, quando configurado, exige consentimento explícito
          por solicitação e recebe somente os nomes dos componentes selecionados
          e instruções do catálogo, sem placa, chassi, pessoas, observações
          livres, fotos ou documentos. O consentimento fica registrado na
          auditoria da empresa.
        </p>
        <h2>Cookies e terceiros</h2>
        <p>
          O cookie de sessão é necessário à autenticação e tem duração de até 12
          horas. A preferência visual fica no armazenamento local do navegador.
          Não incluímos rastreadores publicitários próprios. Ao abrir páginas
          com vídeos incorporados, o player YouTube pode transmitir dados ao
          Google segundo suas próprias políticas. Arquivos são armazenados no
          provedor S3 configurado pelo responsável. O envio de e-mails depende
          do provedor SMTP contratado.
        </p>
        <h2>Contador de acessos</h2>
        <p>
          Registramos totais de visitas por página pública e no site, sem
          associá-los à sua conta. Não enviamos os parâmetros de pesquisa ou
          fragmentos da URL ao contador e não contamos as áreas privadas. Um
          código aleatório por visita evita duplicação de solicitações e expira
          após 24 horas, sendo removido nas limpezas seguintes. O contador não
          usa cookies de análise nem serviços externos. A proteção contra
          excesso de solicitações usa um resumo temporário do endereço de rede
          somente em memória, sem gravar o IP no banco. Sinais de preferência
          DNT e GPC são respeitados.
        </p>
        <h2>Pesquisa de ofertas de peças</h2>
        <p>
          Os termos de peça, código e veículo informados são enviados aos
          provedores de busca configurados, como SerpApi (Google Shopping e
          busca web), Brave Search, Bing ou DuckDuckGo, para atender à pesquisa.
          Páginas públicas de produtos em lojas selecionadas também podem ser
          consultadas para obter imagem, descrição e preço informados pela loja.
          Resultados podem ser mantidos em cache local limitado para reduzir
          consultas repetidas. As fotos são carregadas dos endereços fornecidos
          pelas fontes. Ao abrir um anúncio ou atalho de pesquisa, você acessa
          um serviço externo, sujeito às políticas desse serviço.
        </p>
        <h2>Retenção, segurança e direitos</h2>
        <p>
          Os dados são mantidos enquanto necessários à prestação do serviço,
          segurança e comprovação do histórico solicitado. Prazos específicos e
          eventuais obrigações legais devem ser definidos pelo responsável antes
          do lançamento público. Você pode solicitar acesso, correção,
          portabilidade quando aplicável, informações sobre compartilhamento ou
          exclusão pelo contato. A exclusão de registros poderá afetar o acesso
          aos cursos e a validação dos certificados.
        </p>
        <h2>Antes da publicação</h2>
        <p>
          Esta política descreve a implementação atual. O responsável deve
          confirmar provedores, transferências internacionais, prazos de
          retenção, base legal e canal de atendimento conforme sua operação
          antes de abrir o portal ao público.
        </p>
      </article>
    </div>
  );
}
