import type { TFunction } from "i18next";

import type { Analise } from "./envio";
import {
  contagemPorLado,
  logoAposInterrupcao,
  PILARES_GOLPE,
  PILARES_TREINO,
  type Documento,
  type DocumentoLuta,
  type DocumentoTreino,
  type Interrupcao,
  type Lado,
} from "./documento";
import type { Decimal } from "../numeros";

/**
 * Exportação do resultado no navegador (F07-07b, #154; decisão FF4, que altera a Y9): o JSON com o documento como a
 * API o entregou e um Markdown no idioma da pessoa. Nada sai do navegador; não vão o vídeo nem os keypoints.
 */

const COLUNAS = ["VALIDO", "INVALIDO", "INCONCLUSIVO", "INDETERMINADO"] as const;
const LADOS: Lado[] = ["AKA", "SHIRO"];

const porcento = (valor: number) => `${String(Math.round(valor * 100))}%`;
const nota100 = (valor: number) => `${String(Math.round(valor))}/100`;
/** Uma linha de texto vindo do documento: sem quebras, para não virar outro bloco do Markdown. */
const linha = (texto: string) => texto.replace(/\s*\n\s*/g, " ");

/** Nome do arquivo: tipo, dia da análise e o começo do ID, sem dados da pessoa. */
export function nomeArquivo(analise: Pick<Analise, "id" | "esquema" | "criada_em">, extensao: "json" | "md"): string {
  const tipo = analise.esquema === "match-analysis.v1" ? "luta" : "treino";
  return `senpai-${tipo}-${analise.criada_em.slice(0, 10)}-${analise.id.slice(0, 8)}.${extensao}`;
}

/** O JSON: a análise como a API devolveu, com o documento sem mudança. */
export function paraJson(analise: Analise): string {
  const { id, sessao_id, esquema, perfil, criada_em, substitui_id, lados_invertidos, modelo_sha256, documento } =
    analise;
  return `${JSON.stringify(
    { id, sessao_id, esquema, perfil, criada_em, substitui_id, lados_invertidos, modelo_sha256, documento },
    null,
    2,
  )}\n`;
}

interface Contexto {
  t: TFunction;
  /** Data e hora no idioma da pessoa. */
  instante: (iso: string) => string;
  /** Momento da exportação, em ISO. */
  agora: string;
  /** Decimais no idioma da pessoa (#189, D2). */
  decimal: Decimal;
}

function motivo(t: TFunction, codigo: string): string {
  return t(`resultado.motivos.${codigo}`, { defaultValue: t("resultado.motivo_codigo", { codigo }) });
}

/** Os trechos sem imagem, na luta (#252) e no treino (#272). */
function interrupcoes(lista: Interrupcao[] | undefined, { t, decimal }: Contexto): string[] {
  if (lista === undefined || lista.length === 0) {
    return [];
  }
  const saida = [`## ${t("resultado.interrupcao.titulo")}`, ""];
  for (const i of lista) {
    const tempos = { inicio: decimal(i.start_ms / 1000, 1), fim: decimal(i.end_ms / 1000, 1) };
    saida.push(`- ${t("resultado.interrupcao.trecho", tempos)}`);
  }
  saida.push("", t("resultado.interrupcao.explicacao"), "");
  return saida;
}

function luta(documento: DocumentoLuta, { t, decimal }: Contexto): string[] {
  const segundos = (ms: number) => decimal(ms / 1000, 2);
  const saida: string[] = [];
  const contagem = contagemPorLado(documento);
  saida.push(`## ${t("resultado.luta.contagem")}`, "");
  saida.push(`| ${[t("resultado.luta.lado"), ...COLUNAS.map((c) => t(`resultado.vereditos.${c}`))].join(" | ")} |`);
  saida.push(`|${" --- |".repeat(COLUNAS.length + 1)}`);
  for (const lado of LADOS) {
    const numeros = COLUNAS.map((c) => String(contagem[lado][c]));
    saida.push(`| ${[t(`resultado.lados.${lado}`), ...numeros].join(" | ")} |`);
  }
  saida.push("", `*${t("resultado.luta.nao_arbitragem")}*`, "", `## ${t("resultado.luta.golpes")}`, "");
  if (documento.strikes.length === 0) {
    saida.push(t("resultado.luta.sem_golpes"), "");
  }
  documento.strikes.forEach((golpe, indice) => {
    const avaliacao = golpe.evaluation;
    const decisao = avaliacao.decision;
    saida.push(
      `### ${t("resultado.exportar.md.golpe", {
        golpe: t("resultado.luta.golpe", { n: indice + 1, tipo: t(`resultado.tipos.${avaliacao.strike_type}`) }),
        lado: t(`resultado.lados.${avaliacao.attacker_id}`, { defaultValue: avaliacao.attacker_id }),
        veredito: t(`resultado.vereditos.${decisao.status}`),
        tempo: segundos(avaliacao.timestamps_ms.impact),
      })}`,
      "",
    );
    for (const pilar of PILARES_GOLPE) {
      const nota = avaliacao.pillars[pilar];
      let valor =
        nota === null
          ? t("resultado.nao_medido", { motivo: motivo(t, avaliacao.unmeasured[pilar] ?? "nao_informado") })
          : porcento(nota);
      if (avaliacao.approximated.includes(pilar)) {
        valor = t("resultado.exportar.md.com_aproximacao", { valor, aproximado: t("resultado.aproximado") });
      }
      saida.push(`- ${t("resultado.treino.item", { rotulo: t(`resultado.pilares.${pilar}`), texto: valor })}`);
    }
    if (decisao.total_score !== null) {
      saida.push(
        `- ${t("resultado.luta.total", { total: decimal(decisao.total_score, 2), minimo: decimal(decisao.min_total, 2) })}`,
      );
    }
    if (decisao.failed.length > 0) {
      const falhas = decisao.failed.map((f) => t(`resultado.falhas.${f}`, { defaultValue: f })).join("; ");
      saida.push(`- ${t("resultado.luta.falhas")} ${falhas}`);
    }
    if (golpe.context.simultaneous) {
      saida.push(`- ${t("resultado.contexto.simultaneo")}`);
    }
    if (logoAposInterrupcao(documento.interruptions, avaliacao.timestamps_ms.impact)) {
      saida.push(`- ${t("resultado.interrupcao.logo_apos")}`);
    }
    saida.push("");
  });
  if (documento.undetermined.length > 0) {
    saida.push(`## ${t("resultado.luta.indeterminados")}`, "");
    for (const golpe of documento.undetermined) {
      saida.push(
        `- ${t("resultado.exportar.md.indeterminado", {
          lado: t(`resultado.lados.${golpe.attacker_id}`, { defaultValue: golpe.attacker_id }),
          tempo: segundos(golpe.timestamps_ms.impact),
          motivo: motivo(t, golpe.reason),
        })}`,
      );
    }
    saida.push("");
  }
  return saida;
}

function treino(documento: DocumentoTreino, { t, decimal }: Contexto): string[] {
  const saida: string[] = [];
  if (documento.kenshis.length === 0) {
    return [t("resultado.treino.sem_praticantes"), ""];
  }
  documento.kenshis.forEach((kenshi, indice) => {
    saida.push(`## ${t("resultado.treino.praticante", { n: indice + 1 })}`, "");
    saida.push(
      t("resultado.treino.resumo", {
        presenca: decimal(kenshi.presence_s, 1),
        cadencia: decimal(kenshi.cadence_cpm, 1),
        repeticoes: kenshi.repetitions.length,
      }),
      "",
    );
    const geral = kenshi.overall === null ? t("resultado.treino.sem_nota") : nota100(kenshi.overall);
    saida.push(`- ${t("resultado.treino.item", { rotulo: t("resultado.treino.geral"), texto: geral })}`);
    for (const pilar of PILARES_TREINO) {
      const valor = kenshi.pillars[pilar];
      const texto =
        valor.score === null
          ? t("resultado.nao_medido", { motivo: valor.reason ?? t("resultado.motivos.nao_informado") })
          : nota100(valor.score);
      saida.push(`- ${t("resultado.treino.item", { rotulo: t(`resultado.pilares_treino.${pilar}`), texto })}`);
    }
    saida.push("");
    const diagnostico = kenshi.diagnosis ?? null;
    if (diagnostico === null) {
      saida.push(t("resultado.treino.sem_diagnostico"), "");
      return;
    }
    saida.push(`### ${t("resultado.treino.diagnostico")}`, "");
    for (const achado of diagnostico.findings) {
      const titulo = t("resultado.treino.achado", {
        rotulo: achado.label,
        severidade: t(`resultado.treino.severidades.${achado.severity}`, { defaultValue: achado.severity }),
      });
      const valor = t("resultado.treino.valor", {
        valor: nota100(achado.value),
        referencia: nota100(achado.reference),
      });
      saida.push(`- **${linha(titulo)}**: ${valor}. ${linha(achado.what)} ${linha(achado.why)}`);
    }
    const listas: [string, { label: string; text: string }[]][] = [
      [t("resultado.treino.pontos_fortes"), diagnostico.strengths],
      [t("resultado.treino.nao_medidos"), diagnostico.unmeasured.map((i) => ({ label: i.label, text: i.reason }))],
      [t("resultado.treino.metas"), diagnostico.goals],
    ];
    if (diagnostico.findings.length > 0) {
      saida.push("");
    }
    for (const [titulo, itens] of listas) {
      if (itens.length > 0) {
        saida.push(`#### ${titulo}`, "");
        for (const item of itens) {
          saida.push(`- ${linha(t("resultado.treino.item", { rotulo: item.label, texto: item.text }))}`);
        }
        saida.push("");
      }
    }
    saida.push(`#### ${t("resultado.treino.exercicios")}`, "");
    if (diagnostico.exercises.length === 0) {
      saida.push(linha(diagnostico.exercises_reason ?? t("resultado.treino.sem_exercicios")), "");
    } else {
      for (const e of diagnostico.exercises) {
        saida.push(`- ${linha(t("resultado.treino.exercicio", { alvo: e.target, dose: e.dose, motivo: e.reason }))}`);
      }
      saida.push("");
    }
    saida.push(`*${t("resultado.treino.catalogo")}*`, "");
  });
  return saida;
}

/** O Markdown: o mesmo conteúdo da tela, nos textos do idioma escolhido, sem placar (V10). */
export function paraMarkdown(analise: Analise, documento: Documento, contexto: Contexto): string {
  const { t, instante } = contexto;
  const tipo = documento.schema_version === "match-analysis.v1" ? "luta" : "treino";
  const saida = [`# ${t(`resultado.titulo_${tipo}`)}`, ""];
  saida.push(`- ${t("resultado.criada_em", { data: instante(analise.criada_em) })}`);
  if (analise.perfil !== null) {
    saida.push(`- ${t("resultado.perfil", { nome: analise.perfil.nome, versao: analise.perfil.versao })}`);
  }
  if (analise.lados_invertidos) {
    saida.push(`- ${t("resultado.lados_invertidos")}`);
  }
  saida.push(`- ${t("resultado.exportar.md.identificador", { id: analise.id })}`, "");
  if (documento.flags.length > 0) {
    saida.push(`## ${t("analise.resumo.ressalvas")}`, "");
    for (const flag of documento.flags) {
      saida.push(`- ${t(`analise.resumo.flags.${flag}`, { defaultValue: flag })}`);
    }
    saida.push("");
  }
  saida.push(...interrupcoes(documento.interruptions, contexto));
  saida.push(
    ...(documento.schema_version === "match-analysis.v1" ? luta(documento, contexto) : treino(documento, contexto)),
  );
  saida.push("---", "", t("resultado.exportar.md.rodape", { data: instante(contexto.agora) }), "");
  return saida.join("\n");
}

/** Baixa o texto como arquivo, por um link temporário; o endereço é liberado logo depois. */
export function baixar(nome: string, conteudo: string, tipo: string): void {
  const url = URL.createObjectURL(new Blob([conteudo], { type: `${tipo};charset=utf-8` }));
  const link = document.createElement("a");
  link.href = url;
  link.download = nome;
  link.rel = "noopener";
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
