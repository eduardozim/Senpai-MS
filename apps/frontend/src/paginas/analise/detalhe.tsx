import { cn, Estado, type TipoEstado } from "@senpai/ui";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import {
  contagemPorLado,
  logoAposInterrupcao,
  PILARES_GOLPE,
  PILARES_TREINO,
  type DocumentoLuta,
  type DocumentoTreino,
  type Golpe,
  type Kenshi,
  type Lado,
} from "../../analise/documento";
import { useNumeros } from "../../numeros";

export type IrPara = (tempoMs: number) => void;

export const porcento = (valor: number) => `${String(Math.round(valor * 100))}%`;
const COLUNAS = ["VALIDO", "INVALIDO", "INCONCLUSIVO", "INDETERMINADO"] as const;
type Coluna = (typeof COLUNAS)[number];
const ORIGENS = ["observed", "persisted", "interpolated", "absent"] as const;

/** Botão que leva o player ao instante. */
export function Momento({ tempoMs, irPara, rotulo }: { tempoMs: number; irPara: IrPara; rotulo?: string }) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const segundos = decimal(tempoMs / 1000, 2);
  return (
    <button
      type="button"
      className="rounded border border-borda px-1.5 text-xs tabular-nums underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-secundaria"
      onClick={() => {
        irPara(tempoMs);
      }}
      aria-label={t("resultado.ir_para", { tempo: segundos })}
    >
      {rotulo ?? `${segundos} s`}
    </button>
  );
}

export function MarcaLado({ lado }: { lado: string }) {
  const { t } = useTranslation();
  return (
    <span
      className={cn(
        "rounded border px-1.5 text-xs font-medium",
        lado === "AKA" ? "border-aka bg-aka text-aka-texto" : "border-texto bg-superficie text-texto",
      )}
    >
      {t(`resultado.lados.${lado}`, { defaultValue: lado })}
    </span>
  );
}

/** Motivo de um pilar não medido: traduzido quando conhecido, senão o código como veio (nunca uma nota). */
export function useMotivo() {
  const { t } = useTranslation();
  return (codigo: string) =>
    t(`resultado.motivos.${codigo}`, { defaultValue: t("resultado.motivo_codigo", { codigo }) });
}

/** Conteúdo a mais de cada golpe, como as revisões (F07-06c). */
type ExtraDoGolpe = (golpe: Golpe) => ReactNode;

const ESTADO_VEREDITO: Record<string, TipoEstado> = {
  VALIDO: "sucesso",
  INVALIDO: "erro",
  INCONCLUSIVO: "atencao",
  INDETERMINADO: "neutro",
};

function GolpeAvaliado({
  golpe,
  numero,
  irPara,
  extra,
  aposInterrupcao,
}: {
  golpe: Golpe;
  numero: number;
  aposInterrupcao: boolean;
  irPara: IrPara;
  extra?: ExtraDoGolpe | undefined;
}) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const motivo = useMotivo();
  const { evaluation: avaliacao, context: contexto } = golpe;
  const decisao = avaliacao.decision;
  const tipoEstado = ESTADO_VEREDITO[decisao.status] ?? "neutro";
  return (
    <li className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-4 text-sm shadow-xs">
      <div className="flex flex-wrap items-center gap-2 border-b border-borda pb-2">
        <span className="font-titulo text-base font-semibold">
          {t("resultado.luta.golpe", { n: numero, tipo: t(`resultado.tipos.${avaliacao.strike_type}`) })}
        </span>
        <MarcaLado lado={avaliacao.attacker_id} />
        <Estado tipo={tipoEstado}>{t(`resultado.vereditos.${decisao.status}`)}</Estado>
        <Momento tempoMs={avaliacao.timestamps_ms.impact} irPara={irPara} />
      </div>
      {aposInterrupcao && <p>{t("resultado.interrupcao.logo_apos")}</p>}
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
        {PILARES_GOLPE.map((pilar) => {
          const nota = avaliacao.pillars[pilar];
          const semMedida = avaliacao.unmeasured[pilar];
          return (
            <div key={pilar} className="contents">
              <dt className="text-texto-suave">{t(`resultado.pilares.${pilar}`)}</dt>
              <dd className="flex flex-wrap items-center gap-2 tabular-nums">
                {nota === null ? (
                  <span className="text-texto-suave">
                    {t("resultado.nao_medido", { motivo: motivo(semMedida ?? "nao_informado") })}
                  </span>
                ) : (
                  <>
                    <span className="font-medium">{porcento(nota)}</span>
                    <span aria-hidden="true" className="inline-block h-1.5 w-20 overflow-hidden rounded-full bg-fundo">
                      <span
                        className="block h-full rounded-full bg-primaria"
                        style={{ width: `${String(Math.min(100, Math.max(0, Math.round(nota * 100))))}%` }}
                      />
                    </span>
                  </>
                )}
                {avaliacao.approximated.includes(pilar) && (
                  <span className="text-xs text-texto-suave">{` · ${t("resultado.aproximado")}`}</span>
                )}
              </dd>
            </div>
          );
        })}
      </dl>
      {decisao.total_score !== null && (
        <p>
          {t("resultado.luta.total", { total: decimal(decisao.total_score, 2), minimo: decimal(decisao.min_total, 2) })}
        </p>
      )}
      {decisao.failed.length > 0 && (
        <p>
          {t("resultado.luta.falhas")}{" "}
          {decisao.failed.map((falha) => t(`resultado.falhas.${falha}`, { defaultValue: falha })).join("; ")}
        </p>
      )}
      <ul className="list-disc pl-5 text-texto-suave">
        {contexto.simultaneous && <li>{t("resultado.contexto.simultaneo")}</li>}
        {contexto.counterattack.is_counterattack === true && (
          <li>
            {t("resultado.contexto.contra_ataque", {
              waza:
                contexto.counterattack.waza_type === null
                  ? t("resultado.contexto.sem_nome")
                  : t(`resultado.waza.${contexto.counterattack.waza_type}`, {
                      defaultValue: contexto.counterattack.waza_type,
                    }),
            })}
          </li>
        )}
        {contexto.seme.status !== null && (
          <li>
            {t("resultado.contexto.seme", {
              status: t(`resultado.seme.${contexto.seme.status}`, { defaultValue: contexto.seme.status }),
            })}
          </li>
        )}
        <li>
          {contexto.camera.category === null
            ? t("resultado.contexto.camera_sem_medida")
            : t("resultado.contexto.camera", {
                categoria: t(`resultado.cameras.${contexto.camera.category}`),
                angulo: contexto.camera.angle_deg === null ? "—" : decimal(contexto.camera.angle_deg, 0),
              })}
        </li>
        {contexto.fumikomi_offset_ms !== null && (
          <li>{t("resultado.contexto.fumikomi", { ms: decimal(contexto.fumikomi_offset_ms, 0) })}</li>
        )}
      </ul>
      {extra?.(golpe)}
    </li>
  );
}

/** Tabela dos golpes por lado e veredito (V10: não é placar), com o aviso de que não é arbitragem. */
export function TabelaContagem({
  contagem,
  colunas,
}: {
  contagem: Record<Lado, Partial<Record<Coluna, number>>>;
  colunas: readonly Coluna[];
}) {
  const { t } = useTranslation();
  const lados: Lado[] = ["AKA", "SHIRO"];
  return (
    <section className="flex flex-col gap-2" aria-labelledby="resultado-contagem">
      <h3 id="resultado-contagem" className="font-medium">
        {t("resultado.luta.contagem")}
      </h3>
      <table className="w-full text-left text-sm" aria-labelledby="resultado-contagem">
        <thead>
          <tr className="border-b border-borda">
            <th scope="col">{t("resultado.luta.lado")}</th>
            {colunas.map((coluna) => (
              <th key={coluna} scope="col">
                {t(`resultado.vereditos.${coluna}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {lados.map((lado) => (
            <tr key={lado} className="border-b border-borda">
              <th scope="row">
                <MarcaLado lado={lado} />
              </th>
              {colunas.map((coluna) => (
                <td key={coluna} className="tabular-nums">
                  {contagem[lado][coluna] ?? 0}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-sm text-texto-suave">{t("resultado.luta.nao_arbitragem")}</p>
    </section>
  );
}

/** Luta (decisão EE8): contagens por lado e veredito (V10: não é placar), golpes com os 6 pilares e o contexto. */
export function DetalheLuta({
  documento,
  irPara,
  extra,
}: {
  documento: DocumentoLuta;
  irPara: IrPara;
  extra?: ExtraDoGolpe;
}) {
  const { t } = useTranslation();
  const motivo = useMotivo();
  const contagem = contagemPorLado(documento);
  const lados: Lado[] = ["AKA", "SHIRO"];
  return (
    <div className="flex flex-col gap-4">
      <TabelaContagem contagem={contagem} colunas={COLUNAS} />

      <section className="flex flex-col gap-2" aria-labelledby="resultado-golpes">
        <h3 id="resultado-golpes" className="font-medium">
          {t("resultado.luta.golpes")}
        </h3>
        {documento.strikes.length === 0 ? (
          <p className="text-sm text-texto-suave">{t("resultado.luta.sem_golpes")}</p>
        ) : (
          <ol className="flex flex-col gap-2">
            {documento.strikes.map((golpe, indice) => (
              <GolpeAvaliado
                key={golpe.evaluation.evaluation_id}
                golpe={golpe}
                numero={indice + 1}
                irPara={irPara}
                extra={extra}
                aposInterrupcao={logoAposInterrupcao(documento.interruptions, golpe.evaluation.timestamps_ms.impact)}
              />
            ))}
          </ol>
        )}
        {documento.undetermined.length > 0 && (
          <>
            <h4 className="text-sm font-medium">{t("resultado.luta.indeterminados")}</h4>
            <ul className="flex flex-col gap-1 text-sm">
              {documento.undetermined.map((golpe) => (
                <li key={`${golpe.attacker_id}-${String(golpe.frames.impact)}`} className="flex flex-wrap gap-2">
                  <MarcaLado lado={golpe.attacker_id} />
                  <Momento tempoMs={golpe.timestamps_ms.impact} irPara={irPara} />
                  <span>{motivo(golpe.reason)}</span>
                  {logoAposInterrupcao(documento.interruptions, golpe.timestamps_ms.impact) && (
                    <span>{t("resultado.interrupcao.logo_apos")}</span>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <section className="flex flex-col gap-2" aria-labelledby="resultado-rastreio">
        <h3 id="resultado-rastreio" className="font-medium">
          {t("resultado.luta.rastreio")}
        </h3>
        <p className="text-sm">{t("resultado.luta.quadros", { n: documento.tracking.frames })}</p>
        <table className="w-full text-left text-sm" aria-labelledby="resultado-rastreio">
          <thead>
            <tr className="border-b border-borda">
              <th scope="col">{t("resultado.luta.lado")}</th>
              {ORIGENS.map((origem) => (
                <th key={origem} scope="col">
                  {t(`resultado.origens.${origem}`)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {lados.map((lado) => (
              <tr key={lado} className="border-b border-borda">
                <th scope="row">
                  <MarcaLado lado={lado} />
                </th>
                {ORIGENS.map((origem) => (
                  <td key={origem} className="tabular-nums">
                    {documento.tracking[lado === "AKA" ? "aka" : "shiro"][origem]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-sm">{t(`resultado.limites.${documento.bounds.status}`)}</p>
      </section>
    </div>
  );
}

const nota100 = (valor: number) => `${String(Math.round(valor))}/100`;

function DetalheKenshi({ kenshi, numero, irPara }: { kenshi: Kenshi; numero: number; irPara: IrPara }) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const diagnostico = kenshi.diagnosis ?? null;
  return (
    <li className="flex flex-col gap-3 rounded-md border border-borda p-3 text-sm">
      <h3 className="font-medium">{t("resultado.treino.praticante", { n: numero })}</h3>
      <p>
        {t("resultado.treino.resumo", {
          presenca: decimal(kenshi.presence_s, 1),
          cadencia: decimal(kenshi.cadence_cpm, 1),
          repeticoes: kenshi.repetitions.length,
        })}
      </p>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        <dt className="text-texto-suave">{t("resultado.treino.geral")}</dt>
        <dd>{kenshi.overall === null ? t("resultado.treino.sem_nota") : nota100(kenshi.overall)}</dd>
        {PILARES_TREINO.map((pilar) => {
          const valor = kenshi.pillars[pilar];
          return (
            <div key={pilar} className="contents">
              <dt className="text-texto-suave">{t(`resultado.pilares_treino.${pilar}`)}</dt>
              <dd>
                {valor.score === null
                  ? t("resultado.nao_medido", { motivo: valor.reason ?? t("resultado.motivos.nao_informado") })
                  : nota100(valor.score)}
              </dd>
            </div>
          );
        })}
      </dl>
      {kenshi.repetitions.length > 0 && (
        <div className="flex flex-col gap-1">
          <h4 className="font-medium">{t("resultado.treino.repeticoes")}</h4>
          <div className="flex flex-wrap gap-1">
            {kenshi.repetitions.map((repeticao) => (
              <Momento
                key={repeticao.frame}
                tempoMs={repeticao.timestamp_ms}
                irPara={irPara}
                rotulo={`${decimal(repeticao.timestamp_ms / 1000, 2)} s${
                  repeticao.strike_type === null ? "" : ` · ${t(`resultado.tipos.${repeticao.strike_type}`)}`
                }`}
              />
            ))}
          </div>
        </div>
      )}
      {diagnostico === null ? (
        <p className="text-texto-suave">{t("resultado.treino.sem_diagnostico")}</p>
      ) : (
        <div className="flex flex-col gap-2">
          <h4 className="font-medium">{t("resultado.treino.diagnostico")}</h4>
          {diagnostico.findings.length > 0 && (
            <ul className="flex flex-col gap-2">
              {diagnostico.findings.map((achado) => (
                <li key={achado.metric} className="flex flex-col gap-1 border-l-2 border-secundaria pl-2">
                  <p className="font-medium">
                    {t("resultado.treino.achado", {
                      rotulo: achado.label,
                      severidade: t(`resultado.treino.severidades.${achado.severity}`, {
                        defaultValue: achado.severity,
                      }),
                    })}
                  </p>
                  <p>
                    {t("resultado.treino.valor", {
                      valor: nota100(achado.value),
                      referencia: nota100(achado.reference),
                    })}
                  </p>
                  <p>{achado.what}</p>
                  <p className="text-texto-suave">{achado.where}</p>
                  <p className="text-texto-suave">{achado.why}</p>
                  {achado.moments.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {achado.moments.map((momento) => (
                        <Momento key={momento.at.frame} tempoMs={momento.at.timestamp_ms} irPara={irPara} />
                      ))}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
          {diagnostico.strengths.length > 0 && (
            <>
              <h5 className="font-medium">{t("resultado.treino.pontos_fortes")}</h5>
              <ul className="list-disc pl-5">
                {diagnostico.strengths.map((forte) => (
                  <li key={forte.metric}>{t("resultado.treino.item", { rotulo: forte.label, texto: forte.text })}</li>
                ))}
              </ul>
            </>
          )}
          {diagnostico.unmeasured.length > 0 && (
            <>
              <h5 className="font-medium">{t("resultado.treino.nao_medidos")}</h5>
              <ul className="list-disc pl-5">
                {diagnostico.unmeasured.map((item) => (
                  <li key={item.metric}>{t("resultado.treino.item", { rotulo: item.label, texto: item.reason })}</li>
                ))}
              </ul>
            </>
          )}
          <h5 className="font-medium">{t("resultado.treino.exercicios")}</h5>
          {diagnostico.exercises.length === 0 ? (
            <p className="text-texto-suave">{diagnostico.exercises_reason ?? t("resultado.treino.sem_exercicios")}</p>
          ) : (
            <ul className="list-disc pl-5">
              {diagnostico.exercises.map((exercicio) => (
                <li key={exercicio.id}>
                  {t("resultado.treino.exercicio", {
                    alvo: exercicio.target,
                    dose: exercicio.dose,
                    motivo: exercicio.reason,
                  })}
                </li>
              ))}
            </ul>
          )}
          {diagnostico.goals.length > 0 && (
            <>
              <h5 className="font-medium">{t("resultado.treino.metas")}</h5>
              <ul className="list-disc pl-5">
                {diagnostico.goals.map((meta) => (
                  <li key={meta.metric}>{t("resultado.treino.item", { rotulo: meta.label, texto: meta.text })}</li>
                ))}
              </ul>
            </>
          )}
          <p className="text-xs text-texto-suave">{t("resultado.treino.catalogo")}</p>
        </div>
      )}
    </li>
  );
}

/** Treino (decisão EE9): por praticante, pilares (nota ou motivo), cadência, repetições e o diagnóstico estruturado. */
export function DetalheTreino({ documento, irPara }: { documento: DocumentoTreino; irPara: IrPara }) {
  const { t } = useTranslation();
  if (documento.kenshis.length === 0) {
    return <p className="text-sm text-texto-suave">{t("resultado.treino.sem_praticantes")}</p>;
  }
  return (
    <ul className="flex flex-col gap-3">
      {documento.kenshis.map((kenshi, indice) => (
        <DetalheKenshi key={kenshi.kenshi_id} kenshi={kenshi} numero={indice + 1} irPara={irPara} />
      ))}
    </ul>
  );
}
