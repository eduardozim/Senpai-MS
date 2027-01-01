import { Botao, Estado } from "@senpai/ui";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { relogio, type Lutador, type Marca, type NovoGolpe } from "../../laboratorio";
import { Opcoes, SEM_VER, TECNICAS, type Tecnica } from "./opcoes";

type Valor = Marca["resposta"];
export type Escolha = Omit<NovoGolpe, "ms">;
const VALORES = ["ippon", "invalido"] as const satisfies readonly Valor[];
/** Até esta distância, dois golpes do mesmo lutador são o mesmo, e o servidor recusa o segundo. */
const MESMO_INSTANTE_MS = 300;

/** Como se diz um golpe: quem, a técnica e se valeu; e o instante com uma casa decimal, 1:05,3. */
export function useDizer() {
  const { t, i18n } = useTranslation();
  const nome = (lutador: Lutador, comLado: boolean) =>
    comLado
      ? t(lutador === 1 ? "laboratorio.lutadores.aka" : "laboratorio.lutadores.shiro")
      : t("laboratorio.lutadores.lutador", { n: lutador });
  const golpe = ({ lutador, tecnica, resposta }: Escolha, comLado: boolean) =>
    [
      nome(lutador, comLado),
      tecnica === null ? t("laboratorio.curadoria.tecnica_sem_ver") : t(`laboratorio.tecnicas.${tecnica}`),
      t(`laboratorio.curadoria.respostas.${resposta}`),
    ].join(", ");
  const quando = (ms: number) => {
    const separador = new Intl.NumberFormat(i18n.language).format(0.1).replace(/[0-9]/g, "");
    return `${relogio(ms)}${separador}${String(Math.floor((ms % 1000) / 100))}`;
  };
  return { nome, golpe, quando };
}

/** As três perguntas (LW3 e LX5), na ordem em que se decide. Nada vem marcado num golpe novo. */
export function Perguntas({
  marca,
  ms,
  outras,
  nomeDo,
  enviando,
  salvar,
  desistir,
  aoSalvar,
  aoIncluirOutro,
  aoApagar,
  aoDesistir,
}: {
  /** O golpe que está sendo corrigido. */
  marca: Marca | undefined;
  /** O instante que está na tela. */
  ms: number;
  /** Os golpes já marcados, fora o que está sendo corrigido. */
  outras: readonly { ms: number; texto: string }[];
  nomeDo: (lutador: Lutador) => string;
  enviando: boolean;
  salvar: string;
  desistir: string;
  aoSalvar: (escolha: Escolha) => void;
  aoIncluirOutro?: (escolha: Escolha) => void;
  aoApagar: () => void;
  aoDesistir: () => void;
}) {
  const { t } = useTranslation();
  const { quando } = useDizer();
  const [lutador, setLutador] = useState<Lutador | undefined>(marca?.lutador);
  const [resposta, setResposta] = useState<Valor | undefined>(marca?.resposta);
  const [tecnica, setTecnica] = useState<Tecnica | typeof SEM_VER | undefined>(
    marca === undefined ? undefined : (marca.tecnica ?? SEM_VER),
  );
  const escolha =
    lutador !== undefined && resposta !== undefined && tecnica !== undefined
      ? { lutador, resposta, tecnica: tecnica === SEM_VER ? null : tecnica }
      : undefined;
  const aqui = outras.filter((outra) => Math.abs(outra.ms - ms) <= MESMO_INSTANTE_MS);
  return (
    <form
      className="flex flex-col gap-5 @3xl:gap-3"
      onSubmit={(evento) => {
        evento.preventDefault();
        if (escolha !== undefined) {
          aoSalvar(escolha);
        }
      }}
    >
      <div>
        <p className="text-base font-bold">{t("laboratorio.luta.golpe_em", { tempo: quando(ms) })}</p>
        <p className="text-xs text-texto-suave">{t("laboratorio.luta.ajuste")}</p>
      </div>
      {aqui.length > 0 && (
        <Estado tipo="atencao">
          {t("laboratorio.luta.ja_marcado", { golpe: aqui.map(({ texto }) => texto).join("; ") })}
        </Estado>
      )}
      <Opcoes
        titulo={t("laboratorio.curadoria.quem")}
        opcoes={([1, 2] as const).map((valor) => ({ valor, texto: nomeDo(valor) }))}
        valor={lutador}
        aoMudar={setLutador}
      />
      <Opcoes
        titulo={t("laboratorio.luta.valeu")}
        opcoes={VALORES.map((valor) => ({
          valor,
          texto: t(`laboratorio.curadoria.respostas.${valor}`),
          ajuda: t(`laboratorio.curadoria.ajudas.${valor}`),
        }))}
        valor={resposta}
        largas
        aoMudar={setResposta}
      />
      <Opcoes
        titulo={t("laboratorio.curadoria.tecnica")}
        opcoes={[
          ...TECNICAS.map((valor) => ({ valor, texto: t(`laboratorio.tecnicas.${valor}`) })),
          { valor: SEM_VER, texto: t("laboratorio.curadoria.sem_ver") },
        ]}
        valor={tecnica}
        aoMudar={setTecnica}
      />
      <div className="flex flex-wrap gap-2 sm:justify-end">
        {marca !== undefined && (
          <Botao type="button" variante="fantasma" disabled={enviando} onClick={aoApagar}>
            {t("laboratorio.luta.apagar")}
          </Botao>
        )}
        <Botao type="button" variante="contorno" disabled={enviando} onClick={aoDesistir}>
          {desistir}
        </Botao>
        {aoIncluirOutro !== undefined && (
          <Botao
            type="button"
            variante="contorno"
            disabled={escolha === undefined || enviando}
            onClick={() => {
              if (escolha !== undefined) {
                aoIncluirOutro(escolha);
              }
            }}
          >
            {t("laboratorio.curadoria.incluir_outro")}
          </Botao>
        )}
        <Botao type="submit" disabled={escolha === undefined || enviando}>
          {salvar}
        </Botao>
      </div>
    </form>
  );
}
