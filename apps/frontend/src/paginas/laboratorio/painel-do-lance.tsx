import { Botao, cn, Estado } from "@senpai/ui";
import { useTranslation } from "react-i18next";

import type { Lutador, Marca } from "../../laboratorio";
import { podeSerOMesmo, type Numerada, type SemGolpe } from "./marcas-do-lance";
import { useDizer, VALORES, type Valor } from "./perguntas";

/** Um golpe do lance, já salvo ou não; `n` é a posição da marca dele, nula fora delas. */
export interface Dito {
  chave: string;
  n: number | null;
  ms: number;
  lutador: Lutador;
  resposta: Valor;
  texto: string;
  /** Só o que já está salvo. */
  marca: Marca | undefined;
}

/**
 * O que foi cada marca do lance (#336, #338 e #344; LY2 a LY6 e RG1 a RG5). Mostra, antes de salvar, tudo o que será gravado; só salva com todas
 * as marcas respondidas. O lance sem golpe continua sendo um clique.
 */
export function PainelDoLance({
  numeradas,
  ditos,
  semGolpe,
  atual,
  conferir,
  enviando,
  ilegivel,
  voltar,
  aoIr,
  aoDizerGolpe,
  aoTrocar,
  aoProcurarSeguinte,
  aoDizerSemGolpe,
  aoCompletar,
  aoCorrigir,
  aoTirar,
  aoSemGolpe,
  aoSalvar,
  aoVoltar,
}: {
  numeradas: readonly Numerada[];
  ditos: readonly Dito[];
  semGolpe: readonly (SemGolpe | undefined)[];
  /** A marca que está na tela; -1, nenhuma. */
  atual: number;
  /** Respondido na primeira versão dos lances (LY8). */
  conferir: boolean;
  enviando: boolean;
  /** Sem ver o lance, não dá para dizer que teve golpe. */
  ilegivel: boolean;
  voltar: string;
  aoIr: (ms: number) => void;
  aoDizerGolpe: (n: number | null, resposta?: Valor) => void;
  /** O golpe ainda não salvo passa a valer ponto, ou deixa de valer (RG3). */
  aoTrocar: (chave: string, resposta: Valor) => void;
  /** O golpe seguinte do mesmo lutador, no Ni-Waza (LZ5). */
  aoProcurarSeguinte: (anterior: Dito) => void;
  aoDizerSemGolpe: (n: number, resposta: SemGolpe) => void;
  /** As marcas sem resposta não foram golpe. */
  aoCompletar: () => void;
  aoCorrigir: (marca: Marca, n: number | null) => void;
  aoTirar: (chave: string) => void;
  /** Nenhuma marca foi golpe: salva e segue. */
  aoSemGolpe: () => void;
  aoSalvar: () => void;
  aoVoltar: (() => void) | undefined;
}) {
  const { t } = useTranslation();
  const { quando, exato } = useDizer();
  const daMarca = (n: number | null) => ditos.filter((dito) => dito.n === n);
  const faltam = numeradas.flatMap((_, n) => (daMarca(n).length === 0 && semGolpe[n] === undefined ? [n + 1] : []));
  const nenhumNasMarcas = ditos.every(({ n }) => n === null);
  const umClique = nenhumNasMarcas && ditos.every(({ marca }) => marca !== undefined) && faltam.length > 0;
  const fora = daMarca(null);

  const ligacao = "min-h-6 cursor-pointer self-start text-left text-xs underline";
  const seguinte = (lista: readonly Dito[]) => {
    const ultimo = lista.at(-1);
    return (
      ultimo !== undefined && (
        <button
          type="button"
          disabled={enviando || ilegivel}
          aria-label={t("laboratorio.curadoria.incluir_seguinte_de", { tempo: exato(ultimo.ms) })}
          onClick={() => {
            aoProcurarSeguinte(ultimo);
          }}
          className={ligacao}
        >
          {t("laboratorio.curadoria.incluir_seguinte")}
        </button>
      )
    );
  };
  const golpes = (lista: readonly Dito[]) =>
    lista.map(({ chave, n, ms, texto, marca }) => (
      <div key={chave} className="flex items-center gap-2">
        <span className="min-w-0">
          <span className="font-medium tabular-nums">{exato(ms)}</span> {texto}{" "}
          <span className="text-xs whitespace-nowrap text-texto-suave">
            {t(marca === undefined ? "laboratorio.curadoria.novo" : "laboratorio.curadoria.ja_salvo")}
          </span>
        </span>
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          className="ml-auto"
          disabled={enviando}
          aria-label={t(marca === undefined ? "laboratorio.curadoria.tirar_de" : "laboratorio.luta.corrigir_de", {
            tempo: exato(ms),
          })}
          onClick={() => {
            if (marca === undefined) {
              aoTirar(chave);
            } else {
              aoCorrigir(marca, n);
            }
          }}
        >
          {t(marca === undefined ? "laboratorio.curadoria.tirar" : "laboratorio.curadoria.corrigir")}
        </Botao>
      </div>
    ));

  return (
    <>
      {conferir && <Estado tipo="atencao">{t("laboratorio.curadoria.a_conferir")}</Estado>}
      <div>
        <h4 className="text-base font-bold">{t("laboratorio.curadoria.cada_marca")}</h4>
        <p className="text-xs text-texto-suave">{t("laboratorio.curadoria.cada_resposta")}</p>
      </div>
      {umClique && (
        <Botao type="button" variante="contorno" disabled={enviando} onClick={aoSemGolpe}>
          {t(fora.length === 0 ? "laboratorio.curadoria.nao_teve" : "laboratorio.curadoria.nenhuma_marca")}
        </Botao>
      )}
      <ol className="flex flex-col">
        {numeradas.map((marca, n) => {
          const tempo = quando(marca.ms);
          const seus = daMarca(n);
          const dito = seus.length > 0 ? "golpe" : semGolpe[n];
          // O golpe já salvo só muda por ele mesmo.
          const salvo = seus.some((golpe) => golpe.marca !== undefined);
          // Com dois golpes na marca, o botão não sabe qual trocar.
          const unico = !salvo && seus.length === 1 ? seus[0] : undefined;
          const opcao = (chave: string, texto: string, dita: boolean, impedido: boolean, aoClicar: () => void) => (
            <button
              key={chave}
              type="button"
              aria-pressed={dita}
              disabled={enviando || impedido}
              onClick={aoClicar}
              className={cn(
                "min-h-9 cursor-pointer rounded-md border-2 px-1 text-xs font-medium disabled:cursor-default",
                dita ? "border-primaria bg-primaria text-primaria-texto" : "border-borda disabled:opacity-50",
              )}
            >
              {texto}
            </button>
          );
          return (
            <li
              key={marca.ms}
              className={cn(
                "flex flex-col gap-1 border-b border-l-4 border-b-borda py-1.5 pl-2",
                atual === n ? "border-l-erro" : "border-l-transparent",
              )}
            >
              <div
                role="group"
                aria-label={t("laboratorio.curadoria.marca_em", { n: n + 1, tempo })}
                className="flex flex-col gap-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    aria-label={t("laboratorio.curadoria.ir_para", { n: n + 1, tempo })}
                    onClick={() => {
                      aoIr(marca.ms);
                    }}
                    className="min-h-6 cursor-pointer underline-offset-2 hover:underline"
                  >
                    <span className="text-base font-bold">{n + 1}</span>{" "}
                    <span className="text-texto-suave tabular-nums">{tempo}</span>
                  </button>
                  <button
                    type="button"
                    aria-pressed={dito === "descartar"}
                    disabled={enviando || salvo}
                    onClick={() => {
                      aoDizerSemGolpe(n, "descartar");
                    }}
                    className={cn(
                      "min-h-6 cursor-pointer rounded-md px-1 text-xs disabled:cursor-default disabled:opacity-50",
                      dito === "descartar" ? "bg-primaria font-medium text-primaria-texto" : "underline",
                    )}
                  >
                    {t("laboratorio.curadoria.sem_ver")}
                  </button>
                </div>
                <div className="grid grid-cols-3 gap-1">
                  {VALORES.map((valor) => {
                    const dita = seus.some(({ resposta }) => resposta === valor);
                    return opcao(
                      valor,
                      t(`laboratorio.curadoria.respostas.${valor}`),
                      dita,
                      ilegivel || dita || (seus.length > 0 && unico === undefined),
                      () => {
                        if (unico === undefined) {
                          aoDizerGolpe(n, valor);
                        } else {
                          aoTrocar(unico.chave, valor);
                        }
                      },
                    );
                  })}
                  {opcao("nao-golpe", t("laboratorio.curadoria.nao_tem"), dito === "nao-golpe", salvo, () => {
                    aoDizerSemGolpe(n, "nao-golpe");
                  })}
                </div>
              </div>
              {golpes(seus)}
              {seus.length > 0 && (
                <div className="flex flex-wrap gap-x-4">
                  {seguinte(seus)}
                  <button
                    type="button"
                    disabled={enviando || ilegivel}
                    aria-label={t("laboratorio.curadoria.outro_na_marca_de", { n: n + 1 })}
                    onClick={() => {
                      aoDizerGolpe(n);
                    }}
                    className={ligacao}
                  >
                    {t("laboratorio.curadoria.outro_na_marca")}
                  </button>
                </div>
              )}
              {dito === "nao-golpe" && podeSerOMesmo(marca, ditos) && (
                <p className="text-xs text-texto-suave">{t("laboratorio.curadoria.fora_do_treino")}</p>
              )}
            </li>
          );
        })}
      </ol>
      {!nenhumNasMarcas && faltam.length > 0 && (
        <Botao type="button" variante="contorno" disabled={enviando} onClick={aoCompletar}>
          {t("laboratorio.curadoria.as_outras")}
        </Botao>
      )}
      <div className="flex flex-col gap-1">
        {fora.length > 0 && <h5 className="font-bold">{t("laboratorio.curadoria.fora_lista")}</h5>}
        {golpes(fora)}
        {seguinte(fora)}
        <Botao
          type="button"
          variante="contorno"
          disabled={enviando || ilegivel}
          onClick={() => {
            aoDizerGolpe(null);
          }}
        >
          {t("laboratorio.curadoria.fora")}
        </Botao>
        <p className="text-xs text-texto-suave">{t("laboratorio.curadoria.dica")}</p>
      </div>
      {/* Sempre à vista: com várias marcas, o painel é mais alto que a janela. */}
      <div className="sticky bottom-0 flex flex-wrap items-center gap-2 border-t border-borda bg-superficie py-2 sm:justify-end">
        {faltam.length > 0 && (
          <p className="mr-auto text-xs text-texto-suave">
            {t("laboratorio.curadoria.falta_dizer", { marcas: faltam.join(", ") })}
          </p>
        )}
        {aoVoltar !== undefined && (
          <Botao type="button" variante="fantasma" disabled={enviando} onClick={aoVoltar}>
            {voltar}
          </Botao>
        )}
        <Botao type="button" disabled={enviando || faltam.length > 0} onClick={aoSalvar}>
          {t("laboratorio.curadoria.salvar")}
        </Botao>
      </div>
    </>
  );
}
