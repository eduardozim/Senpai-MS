import { Building2, GraduationCap, ShieldCheck, Swords, UserCheck } from "lucide-react";
import { useTranslation } from "react-i18next";

import { CenaEditorial } from "../componentes/cena-editorial";
import { ChamadaFinal } from "../componentes/chamada-final";
import { Abertura, Pagina, SeloExemplo } from "../componentes/pagina";

/**
 * Números de demonstração do painel do dojo (exemplo ilustrativo; ADR 0015, decisão 9). Só critérios que o sistema
 * avalia: o handoff pedia "velocidade do suburi", que o sistema não mede, e ficou de fora.
 */
const RESUMO = [
  { chave: "sessoes", valor: 24, estilo: "inteiro" },
  { chave: "golpes", valor: 318, estilo: "inteiro" },
  { chave: "validos", valor: 0.71, estilo: "porcento" },
  { chave: "inconclusivos", valor: 0.09, estilo: "porcento" },
] as const;
const SEMANAS = [0.58, 0.61, 0.6, 0.66, 0.69, 0.71, 0.74, 0.78] as const;
const PRIVACIDADE = ["consentimento", "menores", "isolamento", "treino"] as const;
const PAPEIS = [
  { chave: "kendoca", Icone: Swords },
  { chave: "professor", Icone: GraduationCap },
  { chave: "gestor", Icone: Building2 },
  { chave: "responsavel", Icone: UserCheck },
] as const;

/** Geometria do gráfico, em unidades do viewBox. */
const G = { largura: 480, altura: 220, esquerda: 40, direita: 8, topo: 20, base: 26, vao: 20 } as const;
const AREA = { largura: G.largura - G.esquerda - G.direita, altura: G.altura - G.topo - G.base };
const LARGURA_BARRA = AREA.largura / SEMANAS.length - G.vao;
const yDe = (valor: number) => G.topo + AREA.altura * (1 - valor);
const xDe = (indice: number) => G.esquerda + indice * (LARGURA_BARRA + G.vao) + G.vao / 2;

/** Barra com só o topo arredondado (4 px), ancorada na linha de base. */
function caminhoBarra(x: number, y: number, largura: number): string {
  const base = G.topo + AREA.altura;
  const r = 4;
  const comandos = ["M", x, base, "V", y + r, "Q", x, y, x + r, y, "H", x + largura - r];
  comandos.push("Q", x + largura, y, x + largura, y + r, "V", base, "Z");
  return comandos.join(" ");
}

function GraficoSemanas() {
  const { t, i18n } = useTranslation();
  const porcento = new Intl.NumberFormat(i18n.language, { style: "percent" });
  const ultimo = SEMANAS.length - 1;
  return (
    <figure
      aria-labelledby="grafico"
      className="flex flex-col gap-4 rounded-lg border border-borda bg-superficie p-6 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="grafico" className="text-lg font-semibold">
          {t("dojo.grafico.titulo")}
        </h2>
        <SeloExemplo />
      </div>
      <div className="grid items-center gap-6 lg:grid-cols-[minmax(0,640px)_1fr]">
        <svg
          viewBox={`0 0 ${String(G.largura)} ${String(G.altura)}`}
          role="img"
          aria-label={t("dojo.grafico.descricao", {
            inicio: porcento.format(SEMANAS[0]),
            fim: porcento.format(SEMANAS[ultimo]),
          })}
          className="h-auto w-full"
        >
          {[0, 0.5, 1].map((marca) => (
            <g key={marca}>
              <line
                x1={G.esquerda}
                x2={G.largura - G.direita}
                y1={yDe(marca)}
                y2={yDe(marca)}
                stroke="var(--borda)"
                strokeWidth={marca === 0 ? 1.5 : 1}
              />
              <text
                x={G.esquerda - 8}
                y={yDe(marca) + 4}
                textAnchor="end"
                fontSize="12"
                fill="var(--texto-suave)"
                className="tabular-nums"
              >
                {porcento.format(marca)}
              </text>
            </g>
          ))}
          {SEMANAS.map((valor, indice) => {
            const x = xDe(indice);
            const semana = t("dojo.grafico.semana_curta", { numero: indice + 1 });
            return (
              <g key={semana}>
                <path d={caminhoBarra(x, yDe(valor), LARGURA_BARRA)} fill="var(--primaria)">
                  <title>{`${semana}: ${porcento.format(valor)}`}</title>
                </path>
                <text
                  x={x + LARGURA_BARRA / 2}
                  y={G.altura - 8}
                  textAnchor="middle"
                  fontSize="12"
                  fill="var(--texto-suave)"
                >
                  {semana}
                </text>
                {indice === ultimo && (
                  <text
                    x={x + LARGURA_BARRA / 2}
                    y={yDe(valor) - 6}
                    textAnchor="middle"
                    fontSize="13"
                    fontWeight="600"
                    fill="var(--texto)"
                    className="tabular-nums"
                  >
                    {porcento.format(valor)}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
        <p className="text-texto-suave">{t("dojo.grafico.leitura")}</p>
      </div>
      {/* Os mesmos números em tabela, para leitor de tela. */}
      <table className="sr-only">
        <caption>{t("dojo.grafico.titulo")}</caption>
        <thead>
          <tr>
            <th scope="col">{t("dojo.grafico.semana")}</th>
            <th scope="col">{t("dojo.grafico.valor")}</th>
          </tr>
        </thead>
        <tbody>
          {SEMANAS.map((valor, indice) => (
            <tr key={indice}>
              <th scope="row">{t("dojo.grafico.semana_curta", { numero: indice + 1 })}</th>
              <td>{porcento.format(valor)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}

/**
 * Página Dojo & Evolução (handoff v2.1, item 4.4; #184): cartões de resumo com números tabulares, o gráfico semanal,
 * papéis de governança no dojo e a faixa de privacidade e consentimento.
 */
export function Dojo({ carregarEntrada }: { carregarEntrada?: () => Promise<string | null> }) {
  const { t, i18n } = useTranslation();
  const formatos = {
    inteiro: new Intl.NumberFormat(i18n.language),
    porcento: new Intl.NumberFormat(i18n.language, { style: "percent" }),
  };

  return (
    <Pagina atual="dojo" titulo="dojo.titulo_aba" carregarEntrada={carregarEntrada}>
      {(acesso) => (
        <>
          <div className="grid items-center gap-8 lg:grid-cols-[1.1fr_0.9fr]">
            <Abertura prefixo="dojo" />
            <CenaEditorial imagem="sensei" rotulo="dojo.imagem" />
          </div>

          <section aria-labelledby="resumo" className="flex flex-col gap-6">
            <div className="flex flex-wrap items-center gap-3">
              <h2 id="resumo" className="text-[1.75rem] font-semibold">
                {t("dojo.resumo.titulo")}
              </h2>
              <SeloExemplo />
            </div>
            <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
              {RESUMO.map(({ chave, valor, estilo }) => (
                <div
                  key={chave}
                  className="flex flex-col gap-1 rounded-lg border border-borda border-t-4 border-t-madeira/60 bg-superficie p-5 shadow-xs"
                >
                  <dt className="text-sm text-texto-suave">{t(`dojo.resumo.${chave}`)}</dt>
                  <dd className="font-titulo text-3xl font-bold text-primaria tabular-nums">
                    {formatos[estilo].format(valor)}
                  </dd>
                </div>
              ))}
            </dl>
          </section>

          <GraficoSemanas />

          <section aria-labelledby="papeis-dojo" className="flex flex-col gap-6">
            <h2 id="papeis-dojo" className="text-[1.75rem] font-semibold">
              {t("dojo.papeis.titulo")}
            </h2>
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {PAPEIS.map(({ chave, Icone }) => (
                <li
                  key={chave}
                  className="flex flex-col gap-2 rounded-lg border border-borda bg-superficie p-5 shadow-xs"
                >
                  <Icone aria-hidden="true" className="size-5 text-primaria" />
                  <h3 className="text-base font-semibold">{t(`dojo.papeis.${chave}.titulo`)}</h3>
                  <p className="text-sm text-texto-suave">{t(`dojo.papeis.${chave}.texto`)}</p>
                </li>
              ))}
            </ul>
          </section>

          <section
            aria-labelledby="privacidade"
            className="flex flex-col gap-4 rounded-lg border border-borda border-l-4 border-l-aka bg-superficie p-6 shadow-xs"
          >
            <h2 id="privacidade" className="flex items-center gap-2 text-[1.75rem] font-semibold">
              <ShieldCheck aria-hidden="true" className="size-6 text-secundaria" />
              {t("dojo.privacidade.titulo")}
            </h2>
            <ul className="flex list-disc flex-col gap-2 pl-5 text-texto-suave">
              {PRIVACIDADE.map((item) => (
                <li key={item}>{t(`dojo.privacidade.${item}`)}</li>
              ))}
            </ul>
          </section>

          <ChamadaFinal acesso={acesso} linkSecundario={{ href: "/perguntas/", chave: "cta.perguntas" }} />
        </>
      )}
    </Pagina>
  );
}
