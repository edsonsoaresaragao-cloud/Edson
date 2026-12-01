import {
  PDFDocument,
  StandardFonts,
  rgb,
  type PDFPage,
  type PDFFont,
} from "pdf-lib";
import QRCode from "qrcode";
import { statusLabels, type EvaluationData, type Evidence } from "./model";
import { components, systems, views, bodyRegions } from "./catalog";
import {
  financialSummary,
  scoreEvaluation,
  maintenanceState,
  effectiveItems,
} from "./calculations";
const latin = (s: unknown) =>
  String(s ?? "")
    .normalize("NFC")
    .replace(/[–—]/g, "-")
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/[^\x20-\x7e\xa0-\xff\n]/g, "?");
const money = (n: number | null) =>
  n === null
    ? "Não informado"
    : n.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const stamp = (v: string) =>
  new Date(v).toLocaleString("pt-BR", { timeZone: "America/Fortaleza" });
class Writer {
  page!: PDFPage;
  y = 0;
  constructor(
    public pdf: PDFDocument,
    public font: PDFFont,
    public bold: PDFFont,
    public title: string,
  ) {
    this.newPage();
  }
  newPage() {
    this.page = this.pdf.addPage([595.28, 841.89]);
    this.y = 779;
    this.page.drawRectangle({
      x: 38,
      y: 791,
      width: 4,
      height: 28,
      color: rgb(1, 0.43, 0.04),
    });
    this.page.drawText("EDSON OFICINA", {
      x: 51,
      y: 807,
      size: 16,
      font: this.bold,
      color: rgb(0.07, 0.15, 0.23),
    });
    this.page.drawText(latin(this.title), {
      x: 51,
      y: 790,
      size: 9,
      font: this.font,
      color: rgb(0.25, 0.3, 0.36),
    });
  }
  space(height: number) {
    if (this.y - height < 48) this.newPage();
  }
  line(value: unknown, size = 10, bold = false, color = rgb(0.1, 0.15, 0.2)) {
    const words = latin(value).split(/\s+/);
    let line = "";
    const font = bold ? this.bold : this.font;
    const flush = () => {
      this.space(size + 5);
      this.page.drawText(line || " ", { x: 42, y: this.y, size, font, color });
      this.y -= size + 5;
      line = "";
    };
    for (let word of words) {
      while (font.widthOfTextAtSize(word, size) > 505) {
        if (line) flush();
        let length = Math.min(word.length, 85);
        while (
          length > 1 &&
          font.widthOfTextAtSize(word.slice(0, length), size) > 505
        )
          length--;
        const chunk = word.slice(0, length);
        line = chunk;
        word = word.slice(chunk.length);
        flush();
      }
      const next = line ? line + " " + word : word;
      if (font.widthOfTextAtSize(next, size) > 505) flush();
      line = line ? line + " " + word : word;
    }
    if (line) flush();
  }
  section(name: string) {
    this.space(42);
    this.y -= 12;
    this.line(name, 13, true, rgb(0.78, 0.28, 0.01));
    this.y -= 4;
  }
  finish() {
    const pages = this.pdf.getPages();
    pages.forEach((p, i) =>
      p.drawText(
        "EDSON OFICINA | Uso interno autorizado | " +
          (i + 1) +
          " / " +
          pages.length,
        { x: 42, y: 25, size: 8, font: this.font, color: rgb(0.35, 0.4, 0.45) },
      ),
    );
  }
}
async function writer(title: string) {
  const pdf = await PDFDocument.create(),
    font = await pdf.embedFont(StandardFonts.Helvetica),
    bold = await pdf.embedFont(StandardFonts.HelveticaBold);
  pdf.setTitle(title);
  pdf.setAuthor("EDSON OFICINA");
  return new Writer(pdf, font, bold, title);
}
export async function evaluationPDF(
  report: {
    id: string;
    evaluationId: string;
    revision: number;
    hash: string;
    createdAt: string;
    snapshot: {
      data: EvaluationData;
      issuedByName?: string;
      summary?: ReturnType<typeof scoreEvaluation> & {
        finance: ReturnType<typeof financialSummary>;
      };
      checklist?: ReturnType<typeof effectiveItems>;
      systems?: { id: string; name: string }[];
    };
    photos: Evidence[];
  },
  files: { id: string; mime: string; bytes: Uint8Array }[],
  appUrl: string,
) {
  const d = report.snapshot.data,
    s = report.snapshot.summary || scoreEvaluation(d),
    f = report.snapshot.summary?.finance || financialSummary(d),
    w = await writer("Avaliação técnica veicular - relatório interno"),
    v = d.identification;
  w.line("Avaliação: " + report.evaluationId, 10, true);
  w.line(
    "Relatório: " + report.id + " | revisão inspecionada: " + report.revision,
  );
  w.line("Emitido em " + stamp(report.createdAt));
  w.section("Identificação do veículo e responsável");
  for (const [label, value] of [
    ["Placa", v.plate],
    ["Marca / modelo", v.brand + " / " + v.model],
    ["Versão / motor", v.version + " / " + v.engine],
    ["Fabricação / modelo", [v.manufactureYear, v.modelYear].join(" / ")],
    ["Transmissão / combustível", v.transmission + " / " + v.fuel],
    ["Quilometragem", v.mileage === null ? "Não informada" : v.mileage + " km"],
    ["Chassi", v.vin],
    ["Cor", v.color],
    ["Data da avaliação", v.date],
    ["Avaliador", v.evaluator],
    ["Empresa / filial", v.company + " / " + v.branch],
    ["Oficina", v.workshop],
    ["Finalidade", v.purpose],
  ])
    w.line(label + ": " + (value || "Não informado"));
  w.section("Síntese técnica e cobertura");
  w.line(
    "Índice interno: " +
      (s.score === null ? "Inconclusivo" : s.score + " / 100") +
      " | " +
      s.classification,
    12,
    true,
  );
  w.line(
    "Cobertura: " +
      (s.coverage === null ? "Não definida" : s.coverage + "%") +
      " | Avaliados: " +
      s.assessed +
      " / " +
      s.applicable +
      " aplicáveis | Não aplicáveis: " +
      s.notApplicable,
  );
  w.line(
    "Nota não representa certificação. Item não avaliado não é considerado aprovado.",
  );
  for (const row of s.bySystem)
    w.line(
      row.name +
        ": " +
        (row.score === null ? "Sem item aplicável" : row.score + " / 100") +
        " | peso " +
        row.weight +
        " | cobertura " +
        row.assessed +
        " / " +
        row.applicable,
    );
  w.section("Condições impeditivas");
  if (s.blockers.length)
    for (const b of s.blockers)
      w.line("IMPEDITIVO: " + b, 10, true, rgb(0.7, 0.05, 0.05));
  else
    w.line(
      "Nenhuma condição impeditiva registrada. Isso não comprova ausência de falhas não avaliadas.",
    );
  w.section("Checklist completo");
  for (const system of report.snapshot.systems || systems) {
    w.line(system.name, 11, true);
    for (const item of (report.snapshot.checklist || effectiveItems(d)).filter(
      (c) => c.system === system.id,
    )) {
      w.line(item.name + ": " + statusLabels[item.status], 10, true);
      if (item.notes) w.line("Observações: " + item.notes);
      if (item.recommendation) w.line("Recomendação: " + item.recommendation);
      const costs = d.items[item.id];
      if (costs.parts || costs.labor || costs.services)
        w.line(
          "Estimativa - peças: " +
            money(costs.parts) +
            " | mão de obra: " +
            money(costs.labor) +
            " | serviços: " +
            money(costs.services),
        );
    }
  }
  w.section("Mapa esquemático de carroceria");
  for (const key of Object.keys(views) as (keyof typeof views)[]) {
    w.line(views[key], 10, true);
    w.space(45);
    const regions = bodyRegions[key];
    regions.forEach((region, i) => {
      const x = 42 + i * (505 / regions.length),
        hits = d.findings.filter(
          (f) => !f.resolved && f.view === key && f.region === region,
        ).length;
      w.page.drawRectangle({
        x,
        y: w.y - 22,
        width: 505 / regions.length - 3,
        height: 23,
        color: hits ? rgb(1, 0.78, 0.55) : rgb(0.88, 0.92, 0.95),
        borderWidth: 0.5,
        borderColor: rgb(0.5, 0.6, 0.65),
      });
      w.page.drawText(String(i + 1) + (hits ? " !" : ""), {
        x: x + 5,
        y: w.y - 15,
        size: 8,
        font: w.bold,
      });
    });
    w.y -= 34;
    regions.forEach((region, i) => w.line(i + 1 + ". " + region, 8));
  }
  w.line(
    "Mapa ilustrativo de localização; não representa medição dimensional nem fotografia do veículo.",
    9,
  );
  w.section("Avarias e medições de pintura");
  for (const row of d.findings)
    w.line(
      views[row.view] +
        " / " +
        row.region +
        ": " +
        row.type +
        " | " +
        statusLabels[row.severity] +
        (row.resolved ? " | resolução informada" : "") +
        ". " +
        row.notes +
        " Recomendação: " +
        row.recommendation,
    );
  if (!d.findings.length)
    w.line(
      "Nenhuma ocorrência registrada; não equivale a inspeção integral aprovada.",
    );
  for (const row of d.paint)
    w.line(
      row.region +
        " | " +
        row.material +
        " | aparelho: " +
        row.equipment +
        " | medições (micrômetros): " +
        row.values.join(", ") +
        " | média: " +
        (row.values.length
          ? (row.values.reduce((a, b) => a + b, 0) / row.values.length).toFixed(
              1,
            )
          : "não calculada") +
        " | suspeita registrada: " +
        (row.suspected ? "sim" : "não") +
        ". Referência: " +
        row.reference +
        ". " +
        row.notes,
    );
  w.line(
    "Espessura isolada não confirma repintura; considerar material, fabricante, processo e instrumento.",
  );
  w.section("Diagnóstico eletrônico registrado manualmente");
  for (const row of d.scanner) {
    w.line(row.code + " / " + row.module + " / " + row.condition, 10, true);
    w.line(row.description);
    w.line(
      "Freeze frame: " + row.freezeFrame + " | Parâmetros: " + row.parameters,
    );
    w.line(
      "Hipóteses: " +
        row.causes +
        " | Testes: " +
        row.tests +
        " | Resultado: " +
        row.result,
    );
  }
  if (!d.scanner.length)
    w.line(
      "Nenhum resultado de scanner registrado. Não houve conexão automática com hardware.",
    );
  w.section("Pneus e rodas");
  for (const t of d.tires) {
    w.line(t.position + ": " + statusLabels[t.status], 10, true);
    w.line(
      [
        t.brand,
        t.model,
        t.size,
        "DOT " + t.dot,
        "Sulco " + (t.groove ?? "não medido") + " mm",
        "Pressão " + (t.pressure ?? "não medida") + " " + t.pressureUnit,
        "TWI " + t.twi,
      ].join(" | "),
    );
    w.line(
      "Ocorrências: " +
        t.wear.join(", ") +
        " | Referência: " +
        t.reference +
        " | " +
        t.notes,
    );
  }
  w.section("Histórico de manutenção");
  for (const row of d.maintenance) {
    w.line(
      row.component + ": " + maintenanceState(row, v.mileage, v.date),
      10,
      true,
    );
    w.line(
      "Última: " +
        (row.lastDate || "não informada") +
        " / " +
        (row.lastMileage ?? "não informado") +
        " km. Próxima: " +
        (row.nextDate || "não informada") +
        " / " +
        (row.nextMileage ?? "não informado") +
        " km.",
    );
    w.line(
      "Especificação: " +
        row.specification +
        " | Fonte: " +
        row.reference +
        " | Evidência: " +
        row.proof +
        " | Oficina: " +
        row.workshop +
        " | " +
        row.condition,
    );
  }
  w.section("Verificação documental");
  for (const row of d.documents)
    w.line(
      (components.find((c) => c.id === row.itemId)?.name || row.itemId) +
        ": " +
        row.state +
        " | " +
        row.date +
        " | Fonte: " +
        row.source +
        " | " +
        row.notes,
    );
  w.line(
    "Restrições, recall, leilão e sinistro não foram consultados automaticamente pelo portal.",
  );
  w.section("Teste dinâmico");
  w.line(
    "Autorização: " +
      (d.dynamic.authorized ? "registrada" : "não registrada") +
      " | Checagem mínima de segurança: " +
      (d.dynamic.safetyChecked ? "registrada" : "não registrada") +
      " | Realização declarada: " +
      (d.dynamic.performed ? "sim" : "não"),
  );
  w.line("Condições: " + d.dynamic.conditions + " | " + d.dynamic.notes);
  w.section("Estimativas financeiras informadas");
  for (const [label, value] of Object.entries({
    "Referência de mercado": d.finance.reference,
    "Valor de mercado informado": d.finance.marketValue,
    "Peças dos itens": f.parts,
    "Mão de obra dos itens": f.labor,
    "Serviços dos itens": f.services,
    Extras: f.extra,
    "Reparação total": f.repair,
    Improdutividade: f.downtime,
    "Impacto operacional": f.impact,
    "Descontos selecionados": f.discounts,
    "Valor líquido estimado": f.net,
  }))
    w.line(label + ": " + money(value));
  w.line(
    "Origem da referência: " +
      d.finance.origin +
      " | Data: " +
      d.finance.referenceDate,
  );
  w.line(
    "Dias parados: " +
      d.finance.days +
      " | Custo diário: " +
      money(d.finance.daily) +
      " (informado pelo responsável)",
  );
  for (const extra of d.finance.extras)
    w.line(extra.kind + " / " + extra.description + ": " + money(extra.amount));
  w.line(
    "Descontos: reparação " +
      (d.finance.deductRepair ? "incluída" : "não incluída") +
      ", improdutividade " +
      (d.finance.deductDowntime ? "incluída" : "não incluída") +
      ". Outros: " +
      money(d.finance.otherDiscount) +
      " / " +
      d.finance.discountReason,
  );
  w.line(
    "Estimativas não são preços garantidos. Não somar novamente custos já registrados nos itens.",
  );
  w.section("Evidências fotográficas e anexos");
  for (const photo of report.photos) {
    const file = files.find((f) => f.id === photo.id);
    w.line(photo.name + " | " + photo.target + " | " + photo.caption, 9, true);
    if (file && ["image/jpeg", "image/png"].includes(file.mime)) {
      try {
        const image =
          file.mime === "image/png"
            ? await w.pdf.embedPng(file.bytes)
            : await w.pdf.embedJpg(file.bytes);
        const scale = Math.min(495 / image.width, 220 / image.height);
        w.space(image.height * scale + 15);
        w.page.drawImage(image, {
          x: 42,
          y: w.y - image.height * scale,
          width: image.width * scale,
          height: image.height * scale,
        });
        w.y -= image.height * scale + 15;
      } catch {
        w.line("Imagem não pôde ser incluída; consulte o anexo autorizado.");
      }
    } else
      w.line("Arquivo disponível apenas na consulta autenticada da avaliação.");
  }
  w.section("Parecer e identificação do responsável");
  w.line(d.opinion, 12, true);
  w.line(d.conclusion);
  w.line("Responsável declarado: " + d.responsible);
  if (report.snapshot.issuedByName)
    w.line("Emissão autenticada pela conta: " + report.snapshot.issuedByName);
  w.line(
    "Identificação registrada no sistema; não representa assinatura digital certificada.",
  );
  w.line(
    "Este relatório interno não substitui laudo cautelar oficial, certificação de segurança ou inspeção legal obrigatória.",
    10,
    true,
  );
  w.line("Integridade da revisão registrada (SHA-256): " + report.hash, 8);
  const url = new URL(
    "/avaliacao-veicular/avaliacoes/" + report.evaluationId,
    appUrl,
  );
  url.searchParams.set("report", report.id);
  const qr = await w.pdf.embedPng(
    await QRCode.toBuffer(url.href, { width: 180, margin: 1 }),
  );
  w.space(120);
  w.page.drawImage(qr, { x: 42, y: w.y - 90, width: 90, height: 90 });
  w.y -= 105;
  w.line("QR Code: consulta exige login e permissão na empresa.", 9);
  w.finish();
  return w.pdf.save();
}
export async function tablePDF(
  title: string,
  headers: string[],
  rows: (string | number | null)[][],
) {
  const w = await writer(title);
  w.line(headers.join(" | "), 9, true);
  for (const row of rows) w.line(row.map((v) => v ?? "").join(" | "), 9);
  w.finish();
  return w.pdf.save();
}
export async function trainingCertificatePDF(
  name: string,
  id: string,
  createdAt: string,
) {
  const w = await writer("Certificado interno de conclusão");
  w.section("Avaliação Técnica Veicular");
  w.line(name, 20, true);
  w.line(
    "Concluiu os módulos internos de aprendizagem e os questionários de avaliação técnica veicular com aproveitamento mínimo de 75% por módulo.",
    13,
  );
  w.line("Emitido em " + stamp(createdAt));
  w.line("Código: " + id);
  w.section("Natureza do certificado");
  w.line(
    "Comprovação interna de aprendizagem no EDSON OFICINA. Não constitui habilitação profissional oficial, registro em conselho, laudo cautelar ou certificação de segurança.",
    12,
  );
  w.finish();
  return w.pdf.save();
}
