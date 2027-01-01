import { Botao, Estado } from "@senpai/ui";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { relogio, type Lutador, type Marca, type NovoGolpe } from "../../laboratorio";
import { Opcoes, SEM_VER, TECNICAS, type Tecnica } from "./opcoes";

type Valor = Marca["resposta"];
export type Escolha = Omit<NovoGolpe, "ms">;
const VALORES = ["ippon", "invalido"] as const satisfies readonly Valor[];
/** Até esta distância, a tela pergunta se dois golpes do mesmo lutador são o mesmo: no Ni-Waza, são dois (LZ3). */
const MESMO_INSTANTE_MS = 300;
/** No mesmo quadro do vídeo, não cabem dois golpes do mesmo lutador; o servidor recusa. */
const MESMO_QUADRO_MS = 5;
/** Um quadro a até esta distância do instante da tela é o que aparece nela. */
const NA_TELA_MS = 50;

/** O golpe fica no instante de um quadro do vídeo, mesmo se a linha do tempo parou entre dois. */
export const noQuadro = (ms: number, quadro: { ms: number } | undefined) =>
  quadro !== undefined && Math.abs(quadro.ms - ms) <= NA_TELA_MS ? quadro.ms : ms;

/** Como se diz um golpe: quem, a técnica e se valeu; e o instante, 1:05,3 ou, num golpe, 1:05,33. */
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
  const separador = new Intl.NumberFormat(i18n.language).format(0.1).replace(/[0-9]/g, "");
  const quando = (ms: number) => `${relogio(ms)}${separador}${String(Math.floor((ms % 1000) / 100))}`;
  const exato = (ms: number) => `${relogio(ms)}${separador}${String(Math.floor((ms % 1000) / 10)).padStart(2, "0")}`;
  const segundos = (ms: number) =>
    new Intl.NumberFormat(i18n.language, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(ms / 1000);
  return { nome, golpe, quando, exato, segundos };
}

/** As três perguntas (LW3 e LX5), na ordem em que se decide. Nada vem marcado num golpe novo. */
export function Perguntas({
  titulo,
  marca,
  ms,
  outras,
  seguinteDe,
  nomeDo,
  enviando,
  salvar,
  desistir,
  aoSalvar,
  aoMudarInstante,
  aoApagar,
  aoDesistir,
}: {
  /** No lugar de "Golpe em", de que marca do lance é o golpe (LY3). */
  titulo?: string;
  /** O golpe que está sendo corrigido. */
  marca: Marca | undefined;
  /** O instante que está na tela. */
  ms: number;
  /** Os golpes já marcados, fora o que está sendo corrigido. */
  outras: readonly { chave: string; ms: number; lutador: Lutador; texto: string }[];
  /** De quem é o golpe anterior, no Ni-Waza (LZ5): a pessoa já disse que este é outro. */
  seguinteDe?: Lutador | undefined;
  nomeDo: (lutador: Lutador) => string;
  enviando: boolean;
  salvar: string;
  desistir: string;
  aoSalvar: (escolha: Escolha) => void;
  /** Leva para o instante da tela um golpe já marcado, no lugar de criar outro. */
  aoMudarInstante: (chave: string) => void;
  aoApagar: () => void;
  aoDesistir: () => void;
}) {
  const { t } = useTranslation();
  const { exato, segundos } = useDizer();
  const idPergunta = useId();
  const [lutador, setLutador] = useState<Lutador | undefined>(marca?.lutador ?? seguinteDe);
  const [resposta, setResposta] = useState<Valor | undefined>(marca?.resposta);
  const [tecnica, setTecnica] = useState<Tecnica | typeof SEM_VER | undefined>(
    marca === undefined ? undefined : (marca.tecnica ?? SEM_VER),
  );
  const escolha =
    lutador !== undefined && resposta !== undefined && tecnica !== undefined
      ? { lutador, resposta, tecnica: tecnica === SEM_VER ? null : tecnica }
      : undefined;
  const [outro, setOutro] = useState(seguinteDe !== undefined);
  const aqui = outras
    .filter((outra) => Math.abs(outra.ms - ms) <= MESMO_INSTANTE_MS)
    .sort((a, b) => Math.abs(a.ms - ms) - Math.abs(b.ms - ms));
  const dele = aqui.find((outra) => outra.lutador === lutador);
  const distancia = dele === undefined ? Infinity : Math.abs(dele.ms - ms);
  const noMesmoQuadro = distancia <= MESMO_QUADRO_MS;
  const perguntar = dele !== undefined && !noMesmoQuadro && marca === undefined && !outro;
  const impedido = escolha === undefined || noMesmoQuadro || perguntar || enviando;
  return (
    <form
      className="flex flex-col gap-5 @3xl:gap-3"
      onSubmit={(evento) => {
        evento.preventDefault();
        if (!impedido) {
          aoSalvar(escolha);
        }
      }}
    >
      <div>
        <p className="text-base font-bold">{titulo ?? t("laboratorio.luta.golpe_em", { tempo: exato(ms) })}</p>
        <p className="text-xs text-texto-suave">{t("laboratorio.luta.ajuste")}</p>
      </div>
      {aqui.length > 0 && !noMesmoQuadro && !perguntar && (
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
      {noMesmoQuadro && <Estado tipo="atencao">{t("laboratorio.luta.mesmo_quadro", { golpe: dele?.texto })}</Estado>}
      {perguntar && (
        <div
          role="group"
          aria-labelledby={idPergunta}
          className="flex flex-col gap-2 rounded-md border-2 border-atencao p-2"
        >
          <p id={idPergunta}>
            {t("laboratorio.luta.outro_ou_mesmo", { distancia: segundos(distancia), golpe: dele.texto })}
          </p>
          <div className="flex flex-wrap gap-2">
            <Botao
              type="button"
              variante="contorno"
              tamanho="pequeno"
              disabled={enviando}
              onClick={() => {
                setOutro(true);
              }}
            >
              {t("laboratorio.luta.e_outro")}
            </Botao>
            <Botao
              type="button"
              variante="contorno"
              tamanho="pequeno"
              disabled={enviando}
              onClick={() => {
                aoMudarInstante(dele.chave);
              }}
            >
              {t("laboratorio.luta.e_o_mesmo")}
            </Botao>
          </div>
        </div>
      )}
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
        <Botao type="submit" disabled={impedido}>
          {salvar}
        </Botao>
      </div>
    </form>
  );
}
