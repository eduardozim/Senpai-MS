import { useQuery } from "@tanstack/react-query";
import { useId, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";

import {
  LIMITE_PAINEL,
  MEDIDAS_TREINO,
  medidos,
  MINIMO_PONTOS,
  montarPainel,
  topoDoEixo,
  trechos,
  VEREDITOS,
  type MedidaTreino,
  type PontoLuta,
  type PontoTreino,
} from "../../analise/painel";
import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Carregando, FalhaAoCarregar, SemFuncao } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { useDojo } from "../dojo/layout";
import { caminhoResultado } from "./caminhos";
import { useNomeLado } from "./lado";
import { FiltrosHistorico, inicioDoDia, lerFiltros, useMudarFiltro } from "./lista";

/** Cor de cada veredito: as quatro primeiras posições da paleta categórica, validadas nos dois temas. */
const COR: Record<(typeof VEREDITOS)[number], string> = {
  VALIDO: "var(--serie-1)",
  INVALIDO: "var(--serie-2)",
  INCONCLUSIVO: "var(--serie-3)",
  INDETERMINADO: "var(--serie-4)",
};
/** Espaço de 2 px, na cor da superfície, entre os segmentos empilhados. */
const VAO = 2;

/** Dia curto no idioma escolhido, para os rótulos do eixo. */
function useDiaCurto() {
  const { i18n } = useTranslation();
  const formato = new Intl.DateTimeFormat(i18n.resolvedLanguage ?? "pt-BR", { dateStyle: "short" });
  return (iso: string) => formato.format(new Date(iso));
}

/**
 * Painel de desempenho (F07-07c, #154; decisão FF6): até as 100 análises mais recentes do período, com os mesmos
 * filtros de período e de aluno do histórico. Contagens e notas como cada análise deu, sem média e sem placar.
 */
export function PainelDesempenho() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { dojo, papeis, pode, desligada } = useDojo();
  const [busca, setBusca] = useSearchParams();
  const mudar = useMudarFiltro();
  const filtros = { ...lerFiltros(busca), tipo: null };
  const kendoca = papeis.includes("kendoca");
  const ensina = pode("ver_analises");
  // Sem a permissão, o professor e o gestor ficam só com o próprio, se também forem kendocas (#281, etapa 4b).
  const semFuncao = desligada("ver_analises") && (!kendoca || filtros.aluno !== null);
  const periodoInvalido = filtros.desde !== null && filtros.ate !== null && filtros.desde > filtros.ate;
  const pronto = !periodoInvalido && (kendoca || filtros.aluno !== null) && !semFuncao;

  const consulta = useQuery({
    queryKey: ["painel", dojo.id, filtros],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/historico", {
          params: {
            path: { dojo_id: dojo.id },
            query: {
              limite: LIMITE_PAINEL,
              // A análise que uma correção de Aka e Shiro substituiu não conta de novo (#194).
              sem_substituidas: true,
              ...(filtros.desde === null ? {} : { desde: inicioDoDia(filtros.desde) }),
              ...(filtros.ate === null ? {} : { ate: inicioDoDia(filtros.ate, true) }),
              ...(filtros.aluno === null ? {} : { kendoca_id: filtros.aluno }),
            },
          },
          signal,
        }),
      ),
    enabled: pronto,
  });
  const dados = useMemo(() => (consulta.data === undefined ? null : montarPainel(consulta.data)), [consulta.data]);

  if (semFuncao) {
    return <SemFuncao desligada />;
  }

  let conteudo = null;
  if (pronto && consulta.isPending) {
    conteudo = <Carregando />;
  } else if (pronto && consulta.isError) {
    conteudo = <FalhaAoCarregar erro={consulta.error} tentar={() => void consulta.refetch()} />;
  } else if (pronto && dados !== null) {
    conteudo =
      dados.lutas.length === 0 && dados.totalTreinos === 0 ? (
        <p className="text-sm text-texto-suave">{t("painel.vazio")}</p>
      ) : (
        <>
          {dados.talvezMais && <p className="text-sm">{t("painel.talvez_mais", { n: LIMITE_PAINEL })}</p>}
          <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Indicador rotulo={t("painel.indicadores.lutas")} valor={dados.lutas.length} />
            <Indicador rotulo={t("painel.indicadores.treinos")} valor={dados.totalTreinos} />
            <Indicador rotulo={t("painel.indicadores.golpes")} valor={dados.golpesAvaliados} />
          </dl>
          <SecaoLutas pontos={dados.lutas} dojoId={dojo.id} />
          <SecaoTreinos series={dados.treinos} comUm={dados.treinosComUm} fora={dados.treinosFora} dojoId={dojo.id} />
        </>
      );
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-lg font-bold">{t("painel.titulo")}</h2>
      <FiltrosHistorico
        filtros={filtros}
        mudar={mudar}
        limpar={() => {
          setBusca(new URLSearchParams(), { replace: true });
        }}
        alunos={ensina}
        kendoca={kendoca}
        comTipo={false}
      />
      {periodoInvalido && <p role="alert">{t("resultado.lista.periodo_invalido")}</p>}
      {conteudo}
    </div>
  );
}

function Indicador({ rotulo, valor }: { rotulo: string; valor: number }) {
  return (
    <div className="flex flex-col gap-1 rounded-lg border border-borda border-t-4 border-t-madeira/60 bg-superficie p-4 shadow-xs">
      <dt className="text-sm text-texto-suave">{rotulo}</dt>
      <dd className="font-titulo text-3xl font-bold text-primaria tabular-nums">{String(valor)}</dd>
    </div>
  );
}

/** Retângulo com os cantos de cima arredondados (4 px), reto na base. */
function barra(x: number, y: number, largura: number, altura: number, arredondar: boolean): string {
  const r = arredondar ? Math.min(4, largura / 2, altura) : 0;
  return [
    `M${String(x)},${String(y + altura)}`,
    `V${String(y + r)}`,
    r > 0 ? `Q${String(x)},${String(y)} ${String(x + r)},${String(y)}` : "",
    `H${String(x + largura - r)}`,
    r > 0 ? `Q${String(x + largura)},${String(y)} ${String(x + largura)},${String(y + r)}` : "",
    `V${String(y + altura)}`,
    "Z",
  ].join(" ");
}

const LARGURA = 640;
const ALTURA = 220;
const MARGEM = { esquerda: 36, direita: 8, topo: 8, base: 24 };

function SecaoLutas({ pontos, dojoId }: { pontos: PontoLuta[]; dojoId: string }) {
  const { t } = useTranslation();
  const datas = useDatas();
  const curto = useDiaCurto();
  const idTitulo = useId();
  const [destaque, setDestaque] = useState<number | null>(null);
  const nomeLado = useNomeLado();
  const descrever = (ponto: PontoLuta) =>
    t("painel.lutas.descricao", {
      data: datas.instante(ponto.criadaEm),
      lados:
        ponto.lado === null
          ? t("painel.lutas.lado_somado")
          : t("painel.lutas.lado_ponto", { lado: nomeLado(ponto.lado) }),
      validos: ponto.contagem.VALIDO,
      invalidos: ponto.contagem.INVALIDO,
      inconclusivos: ponto.contagem.INCONCLUSIVO,
      indeterminados: ponto.contagem.INDETERMINADO,
    });
  const comLado = pontos.filter((p) => p.lado !== null).length;
  const lados =
    comLado === 0
      ? t("painel.lutas.lados_nenhum")
      : comLado === pontos.length
        ? t("painel.lutas.lados_todos")
        : t("painel.lutas.lados_misto", { doLado: comLado, total: pontos.length });

  const topo = topoDoEixo(Math.max(0, ...pontos.map((p) => p.total)));
  const larguraUtil = LARGURA - MARGEM.esquerda - MARGEM.direita;
  const alturaUtil = ALTURA - MARGEM.topo - MARGEM.base;
  const faixa = larguraUtil / Math.max(pontos.length, 1);
  const larguraBarra = Math.min(24, faixa * 0.7);
  const escala = (valor: number) => (valor / topo) * alturaUtil;
  const ticks = [0, topo / 2, topo].filter((v, i, todos) => Number.isInteger(v) && todos.indexOf(v) === i);
  const atual = destaque === null ? null : (pontos[destaque] ?? null);

  return (
    <section
      className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-5 shadow-xs"
      aria-labelledby={idTitulo}
    >
      <h3 id={idTitulo} className="text-base font-bold">
        {t("painel.lutas.titulo")}
      </h3>
      <p className="text-sm text-texto-suave">{lados}</p>
      <p className="text-sm text-texto-suave">{t("resultado.luta.nao_arbitragem")}</p>
      {pontos.length < MINIMO_PONTOS ? (
        <p className="text-sm">{t("painel.insuficiente_lutas", { n: MINIMO_PONTOS })}</p>
      ) : (
        <>
          <ul className="flex flex-wrap gap-3 text-sm" aria-label={t("painel.legenda")}>
            {VEREDITOS.map((veredito) => (
              <li key={veredito} className="flex items-center gap-1">
                <span aria-hidden className="inline-block size-3 rounded-sm" style={{ background: COR[veredito] }} />
                {t(`resultado.vereditos.${veredito}`)}
              </li>
            ))}
          </ul>
          <p className="min-h-5 text-sm" aria-live="polite">
            {atual === null ? "" : descrever(atual)}
          </p>
          <svg
            viewBox={`0 0 ${String(LARGURA)} ${String(ALTURA)}`}
            className="w-full max-w-3xl"
            role="img"
            aria-labelledby={idTitulo}
            onMouseLeave={() => {
              setDestaque(null);
            }}
          >
            {ticks.map((valor) => {
              const y = MARGEM.topo + alturaUtil - escala(valor);
              return (
                <g key={valor}>
                  <line
                    x1={MARGEM.esquerda}
                    x2={LARGURA - MARGEM.direita}
                    y1={y}
                    y2={y}
                    stroke="var(--borda)"
                    strokeWidth={1}
                  />
                  <text x={MARGEM.esquerda - 6} y={y + 4} textAnchor="end" fontSize={11} fill="var(--texto-suave)">
                    {String(valor)}
                  </text>
                </g>
              );
            })}
            {pontos.map((ponto, indice) => {
              const centro = MARGEM.esquerda + faixa * (indice + 0.5);
              const x = centro - larguraBarra / 2;
              let base = MARGEM.topo + alturaUtil;
              const visiveis = VEREDITOS.filter((v) => ponto.contagem[v] > 0);
              const ultimo = visiveis.at(-1);
              return (
                <g key={ponto.analiseId}>
                  {visiveis.map((veredito, posicao) => {
                    const altura = escala(ponto.contagem[veredito]);
                    const vao = posicao < visiveis.length - 1 ? VAO : 0;
                    base -= altura;
                    return (
                      <path
                        key={veredito}
                        d={barra(x, base + vao, larguraBarra, Math.max(altura - vao, 0.5), veredito === ultimo)}
                        fill={COR[veredito]}
                      />
                    );
                  })}
                  <rect
                    x={centro - faixa / 2}
                    y={MARGEM.topo}
                    width={faixa}
                    height={alturaUtil}
                    fill="transparent"
                    tabIndex={0}
                    aria-label={descrever(ponto)}
                    className="focus-visible:outline-2 focus-visible:outline-secundaria"
                    onMouseEnter={() => {
                      setDestaque(indice);
                    }}
                    onFocus={() => {
                      setDestaque(indice);
                    }}
                    onBlur={() => {
                      setDestaque(null);
                    }}
                  />
                </g>
              );
            })}
            <EixoDatas inicio={curto(pontos[0]?.criadaEm ?? "")} fim={curto(pontos.at(-1)?.criadaEm ?? "")} />
          </svg>
        </>
      )}
      {pontos.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm underline">{t("painel.tabela")}</summary>
          <table className="mt-2 w-full text-left text-sm" aria-labelledby={idTitulo}>
            <thead>
              <tr className="border-b border-borda">
                <th scope="col">{t("painel.data")}</th>
                {VEREDITOS.map((veredito) => (
                  <th key={veredito} scope="col">
                    {t(`resultado.vereditos.${veredito}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {pontos.map((ponto) => (
                <tr key={ponto.analiseId} className="border-b border-borda">
                  <th scope="row" className="font-normal">
                    <Link to={caminhoResultado(dojoId, ponto.analiseId)} className="underline">
                      {datas.instante(ponto.criadaEm)}
                    </Link>
                  </th>
                  {VEREDITOS.map((veredito) => (
                    <td key={veredito} className="tabular-nums">
                      {ponto.contagem[veredito]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </section>
  );
}

function EixoDatas({ inicio, fim }: { inicio: string; fim: string }) {
  return (
    <g fontSize={11} fill="var(--texto-suave)">
      <text x={MARGEM.esquerda} y={ALTURA - 6}>
        {inicio}
      </text>
      <text x={LARGURA - MARGEM.direita} y={ALTURA - 6} textAnchor="end">
        {fim}
      </text>
    </g>
  );
}

function SecaoTreinos({
  series,
  comUm,
  fora,
  dojoId,
}: {
  series: Record<MedidaTreino, PontoTreino[]>;
  comUm: number;
  fora: number;
  dojoId: string;
}) {
  const { t } = useTranslation();
  const datas = useDatas();
  const idTitulo = useId();
  const rotulo = (medida: MedidaTreino) =>
    medida === "geral" ? t("resultado.treino.geral") : t(`resultado.pilares_treino.${medida}`);
  return (
    <section
      className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-5 shadow-xs"
      aria-labelledby={idTitulo}
    >
      <h3 id={idTitulo} className="text-base font-bold">
        {t("painel.treinos.titulo")}
      </h3>
      <p className="text-sm text-texto-suave">{t("painel.treinos.nota")}</p>
      {fora > 0 && <p className="text-sm">{t("painel.treinos.fora", { count: fora })}</p>}
      {comUm === 0 ? (
        <p className="text-sm">{t("painel.treinos.nenhum")}</p>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {MEDIDAS_TREINO.map((medida) => (
              <PequenoMultiplo key={medida} titulo={rotulo(medida)} serie={series[medida]} />
            ))}
          </div>
          <details>
            <summary className="cursor-pointer text-sm underline">{t("painel.tabela")}</summary>
            <table className="mt-2 w-full text-left text-sm" aria-labelledby={idTitulo}>
              <thead>
                <tr className="border-b border-borda">
                  <th scope="col">{t("painel.data")}</th>
                  {MEDIDAS_TREINO.map((medida) => (
                    <th key={medida} scope="col">
                      {rotulo(medida)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {series.geral.map((ponto, indice) => (
                  <tr key={ponto.analiseId} className="border-b border-borda">
                    <th scope="row" className="font-normal">
                      <Link to={caminhoResultado(dojoId, ponto.analiseId)} className="underline">
                        {datas.instante(ponto.criadaEm)}
                      </Link>
                    </th>
                    {MEDIDAS_TREINO.map((medida) => {
                      const valor = series[medida][indice]?.valor ?? null;
                      return (
                        <td key={medida} className="tabular-nums">
                          {valor === null ? t("painel.sem_medida") : String(Math.round(valor))}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
    </section>
  );
}

const LARGURA_PM = 300;
const ALTURA_PM = 140;
const MARGEM_PM = { esquerda: 30, direita: 10, topo: 10, base: 22 };

/** Uma medida do treino, de 0 a 100, ao longo do tempo; ponto sem medida interrompe a linha. */
function PequenoMultiplo({ titulo, serie }: { titulo: string; serie: PontoTreino[] }) {
  const { t } = useTranslation();
  const datas = useDatas();
  const curto = useDiaCurto();
  const idTitulo = useId();
  const [destaque, setDestaque] = useState<number | null>(null);
  const larguraUtil = LARGURA_PM - MARGEM_PM.esquerda - MARGEM_PM.direita;
  const alturaUtil = ALTURA_PM - MARGEM_PM.topo - MARGEM_PM.base;
  const x = (indice: number) =>
    MARGEM_PM.esquerda + (serie.length === 1 ? larguraUtil / 2 : (indice / (serie.length - 1)) * larguraUtil);
  const y = (valor: number) => MARGEM_PM.topo + alturaUtil - (valor / 100) * alturaUtil;
  const descrever = (ponto: PontoTreino) =>
    t("painel.treinos.descricao", {
      medida: titulo,
      data: datas.instante(ponto.criadaEm),
      valor: ponto.valor === null ? t("painel.sem_medida") : String(Math.round(ponto.valor)),
    });
  const atual = destaque === null ? null : (serie[destaque] ?? null);

  return (
    <figure className="flex flex-col gap-1">
      <figcaption id={idTitulo} className="text-sm font-medium">
        {titulo}
      </figcaption>
      {medidos(serie) < MINIMO_PONTOS ? (
        <p className="text-sm text-texto-suave">{t("painel.insuficiente_treino", { n: MINIMO_PONTOS })}</p>
      ) : (
        <>
          <p className="min-h-5 text-xs" aria-live="polite">
            {atual === null ? "" : descrever(atual)}
          </p>
          <svg
            viewBox={`0 0 ${String(LARGURA_PM)} ${String(ALTURA_PM)}`}
            className="w-full"
            role="img"
            aria-labelledby={idTitulo}
            onMouseLeave={() => {
              setDestaque(null);
            }}
          >
            {[0, 50, 100].map((valor) => (
              <g key={valor}>
                <line
                  x1={MARGEM_PM.esquerda}
                  x2={LARGURA_PM - MARGEM_PM.direita}
                  y1={y(valor)}
                  y2={y(valor)}
                  stroke="var(--borda)"
                  strokeWidth={1}
                />
                <text
                  x={MARGEM_PM.esquerda - 6}
                  y={y(valor) + 4}
                  textAnchor="end"
                  fontSize={11}
                  fill="var(--texto-suave)"
                >
                  {String(valor)}
                </text>
              </g>
            ))}
            {trechos(serie).map((trecho) => (
              <polyline
                key={trecho[0]?.indice}
                points={trecho.map((p) => `${String(x(p.indice))},${String(y(p.valor))}`).join(" ")}
                fill="none"
                stroke="var(--serie-1)"
                strokeWidth={2}
                strokeLinejoin="round"
                strokeLinecap="round"
              />
            ))}
            {serie.map((ponto, indice) =>
              ponto.valor === null ? null : (
                <circle
                  key={ponto.analiseId}
                  cx={x(indice)}
                  cy={y(ponto.valor)}
                  r={destaque === indice ? 5 : 4}
                  fill="var(--serie-1)"
                  stroke="var(--superficie)"
                  strokeWidth={2}
                />
              ),
            )}
            {serie.map((ponto, indice) => (
              <rect
                key={ponto.analiseId}
                x={x(indice) - Math.max(larguraUtil / Math.max(serie.length - 1, 1) / 2, 8)}
                y={MARGEM_PM.topo}
                width={Math.max(larguraUtil / Math.max(serie.length - 1, 1), 16)}
                height={alturaUtil}
                fill="transparent"
                tabIndex={0}
                aria-label={descrever(ponto)}
                className="focus-visible:outline-2 focus-visible:outline-secundaria"
                onMouseEnter={() => {
                  setDestaque(indice);
                }}
                onFocus={() => {
                  setDestaque(indice);
                }}
                onBlur={() => {
                  setDestaque(null);
                }}
              />
            ))}
            <g fontSize={11} fill="var(--texto-suave)">
              <text x={MARGEM_PM.esquerda} y={ALTURA_PM - 6}>
                {curto(serie[0]?.criadaEm ?? "")}
              </text>
              <text x={LARGURA_PM - MARGEM_PM.direita} y={ALTURA_PM - 6} textAnchor="end">
                {curto(serie.at(-1)?.criadaEm ?? "")}
              </text>
            </g>
          </svg>
        </>
      )}
    </figure>
  );
}
