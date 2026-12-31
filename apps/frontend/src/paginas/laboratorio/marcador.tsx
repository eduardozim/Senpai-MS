import { Botao, cn, Estado } from "@senpai/ui";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { indiceMaisProximo } from "../../analise/keypoints";
import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta } from "../../componentes/campo";
import { mensagemErro } from "../../erros";
import type { Troca } from "../../fitas/trocas";
import { useFitas } from "../../fitas/use-fitas";
import { useEnvio } from "../../formulario";
import {
  CHAVE_LAB,
  relogio,
  semLado,
  type Acompanhamento,
  type LabExtracao,
  type QuadrosDoVideo,
  type Trecho,
} from "../../laboratorio";
import { chaveAcompanhamentos } from "./consultas";
import { PROGRESSO } from "./fila";
import { Sugestoes } from "./sugestoes";

type Quem = 0 | 1;
/** A pessoa escolhida para cada lutador, ou por que não há uma; `undefined` é ainda não escolhida. */
type Escolha = number | "fora" | "encoberto";
type Escolhas = readonly [Escolha | undefined, Escolha | undefined];
const NENHUMA: Escolhas = [undefined, undefined];
type Par = [number | null, number | null];
type Lados = "fita" | "sem-fita";

const COR = ["border-atencao", "border-info"] as const;
const COR_DO_LADO = ["border-aka", "border-video-texto"] as const;
/** Passos do tempo, em segundos, dos botões ao lado do play. */
const SALTO_MS = 1000;
/** Só um lutador seguido por mais que isto entra na lista dos trechos em que faltou alguém (LR8). */
const SOZINHO_MS = 5000;

const cobre = (dados: QuadrosDoVideo, ms: number) =>
  (dados.pedaco === 0 || ms >= (dados.quadros.at(0)?.ms ?? 0)) && (dados.proximo_ms === null || ms < dados.proximo_ms);

/** Os quadros em volta do instante: um pedaço do vídeo por vez, pedido quando o instante sai do que já veio. */
function useQuadros(extracaoId: string, tempoMs: number) {
  const { cliente } = useSistema();
  const [pedido, setPedido] = useState(tempoMs);
  const tempo = useRef(tempoMs);
  useEffect(() => {
    tempo.current = tempoMs;
  }, [tempoMs]);
  const consulta = useQuery({
    queryKey: [...CHAVE_LAB, "quadros", extracaoId, pedido],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/admin/laboratorio/extracoes/{extracao_id}/quadros", {
          params: { path: { extracao_id: extracaoId }, query: { ms: pedido } },
          signal,
        }),
      ),
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    gcTime: 60_000,
  });
  const { data } = consulta;
  const coberto = data !== undefined && cobre(data, tempoMs);
  const segundo = Math.floor(tempoMs / 1000);
  useEffect(() => {
    if (data === undefined || coberto) {
      return;
    }
    // Uma espera curta, para arrastar a linha do tempo não pedir um pedaço por movimento.
    const espera = setTimeout(() => {
      setPedido(tempo.current);
    }, 150);
    return () => {
      clearTimeout(espera);
    };
  }, [data, coberto, segundo]);
  return { ...consulta, data: coberto ? data : undefined };
}

/** As caixas sobre o vídeo: botões na hora de marcar ou de responder; depois, só os dois lutadores. */
function Caixas({
  pessoas,
  donos,
  nomes,
  comLado,
  candidato,
  aoEscolher,
}: {
  pessoas: QuadrosDoVideo["quadros"][number]["pessoas"];
  /** A pessoa de cada lutador. */
  donos: readonly unknown[];
  nomes: readonly [string, string];
  comLado: boolean;
  /** Quem pode ser o lutador encoberto. */
  candidato?: number | undefined;
  /** Sem ele, as caixas só mostram quem é quem. */
  aoEscolher: ((pessoa: number) => void) | undefined;
}) {
  const { t } = useTranslation();
  const estilo = ([x1, y1, x2, y2]: readonly number[]) => ({
    left: `${String(x1 * 100)}%`,
    top: `${String(y1 * 100)}%`,
    width: `${String((x2 - x1) * 100)}%`,
    height: `${String((y2 - y1) * 100)}%`,
  });
  return pessoas.map((caixa, i) => {
    const quem = donos.indexOf(i) as Quem | -1;
    const texto = quem >= 0 ? (comLado ? nomes[quem as Quem] : String(quem + 1)) : i === candidato ? "?" : null;
    const rotulo = texto !== null && (
      <span className="absolute top-0 left-0 bg-video px-1 text-xs font-bold text-video-texto">{texto}</span>
    );
    const borda =
      quem >= 0
        ? cn("border-4", (comLado ? COR_DO_LADO : COR)[quem as Quem])
        : i === candidato
          ? "border-4 border-dashed border-atencao"
          : "border-2 border-dashed border-video-texto";
    if (aoEscolher !== undefined) {
      return (
        <button
          key={i}
          type="button"
          disabled={quem >= 0}
          aria-label={
            quem >= 0
              ? t("laboratorio.lutadores.pessoa_escolhida", { n: i + 1, quem: nomes[quem as Quem] })
              : t("laboratorio.lutadores.pessoa", { n: i + 1 })
          }
          onClick={() => {
            aoEscolher(i);
          }}
          style={estilo(caixa)}
          className={cn("absolute cursor-pointer hover:bg-video-texto/20 disabled:cursor-default", borda)}
        >
          {rotulo}
        </button>
      );
    }
    return quem >= 0 ? (
      <div key={i} aria-hidden="true" style={estilo(caixa)} className={cn("pointer-events-none absolute", borda)}>
        {rotulo}
      </div>
    ) : null;
  });
}

/** Trechos em que um lutador se perdeu e só foi marcado de novo mais à frente. */
function SemLutador({ acompanhamento, irPara }: { acompanhamento: Acompanhamento; irPara: (ms: number) => void }) {
  const { t } = useTranslation();
  const vazios = acompanhamento.trechos.flatMap(({ ms, ate_ms, lutadores, perdidos, cobertos }, i) => {
    const seguinte = acompanhamento.trechos.at(i + 1);
    const deixado = lutadores.every((l) => l === null);
    if (lutadores.filter((l) => l === null).length === 1 && !cobertos.some(Boolean) && ate_ms - ms > SOZINHO_MS) {
      return [{ de: ms, ate: ate_ms }];
    }
    return seguinte !== undefined && (deixado || perdidos.some(Boolean))
      ? [{ de: deixado ? ms : ate_ms, ate: seguinte.ms }]
      : [];
  });
  if (vazios.length === 0) {
    return null;
  }
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">
        {t("laboratorio.lutadores.vazios", { n: vazios.length })}
      </summary>
      <ul className="mt-2 flex flex-wrap gap-2">
        {vazios.map(({ de, ate }) => (
          <li key={de}>
            <Botao
              type="button"
              variante="contorno"
              tamanho="pequeno"
              onClick={() => {
                irPara(de);
              }}
            >
              {t("laboratorio.lutadores.vazio", { de: relogio(de), ate: relogio(ate) })}
            </Botao>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Quem é o Aka numa marca de antes da #312 (LP5). Com um lutador só, dá para procurar o outro, se estava encoberto. */
function DizerLado({ trecho, aoDizer }: { trecho: Trecho; aoDizer: (aka: 1 | 2 | null, procurar: boolean) => void }) {
  const { t } = useTranslation();
  const [procurar, setProcurar] = useState(true);
  const falta = trecho.lutadores.indexOf(null);
  const so = falta >= 0;
  const [aka, shiro] = falta === 0 ? ([2, 1] as const) : ([1, 2] as const);
  const botao = (quem: 1 | 2 | null, texto: string) => (
    <Botao
      type="button"
      variante="contorno"
      onClick={() => {
        aoDizer(quem, so && procurar);
      }}
    >
      {texto}
    </Botao>
  );
  return (
    <div className="flex flex-col gap-2 text-sm">
      {so && (
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            className="mt-1"
            checked={procurar}
            onChange={(evento) => {
              setProcurar(evento.currentTarget.checked);
            }}
          />
          <span>{t("laboratorio.lutadores.procurar_outro")}</span>
        </label>
      )}
      <div className="flex flex-wrap gap-2 sm:justify-end">
        {botao(aka, so ? t("laboratorio.lutadores.este_aka") : t("laboratorio.lutadores.aka_e", { n: aka }))}
        {botao(shiro, so ? t("laboratorio.lutadores.este_shiro") : t("laboratorio.lutadores.aka_e", { n: shiro }))}
        {botao(null, t("laboratorio.lutadores.sem_fita"))}
      </div>
    </div>
  );
}

/**
 * O vídeo para marcar os dois lutadores (F09 entrega 3, #310, #312, #318 e #320; LO1, LO4, LO10, LP1 a LP5 e LR2 a LR8). Toca direto do
 * arquivo da pasta. Dois cliques, primeiro no Aka, e o sistema segue os dois; quando perde um, ou quando alguém pode
 * ser o lutador encoberto, volta aqui, nesse ponto, e pergunta.
 */
export function Marcador({
  arquivo,
  extracao,
  acompanhamento,
}: {
  arquivo: File;
  extracao: LabExtracao;
  acompanhamento: Acompanhamento | undefined;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const id = useId();
  const video = useRef<HTMLVideoElement>(null);
  const fechado = useRef(false);
  const parado = acompanhamento?.situacao === "perdido" || acompanhamento?.situacao === "pergunta";
  const inicioMs = parado ? acompanhamento.ate_ms : (extracao.inicio_ms ?? 0);
  const fimMs = extracao.fim_ms ?? 0;
  const [tempoMs, setTempoMs] = useState(inicioMs);
  const [tocando, setTocando] = useState(false);
  const [ilegivel, setIlegivel] = useState(false);
  const [corrigindo, setCorrigindo] = useState(false);
  const [escolhas, setEscolhas] = useState<Escolhas>(NENHUMA);
  const [semFita, setSemFita] = useState(acompanhamento?.trechos.at(-1)?.lados === "sem-fita");
  const [dizendoLado, setDizendoLado] = useState(false);
  const [refazendo, setRefazendo] = useState(false);
  const quadros = useQuadros(extracao.id, tempoMs);
  const { erro, enviando, executar } = useEnvio();
  const fitas = useFitas(arquivo, acompanhamento, !enviando && !ilegivel);

  const situacao = acompanhamento?.situacao;
  const marcando = !enviando && (corrigindo || situacao === undefined || situacao === "perdido");
  const lista = quadros.data?.quadros ?? [];
  const posicao = indiceMaisProximo(
    lista.map((q) => ({ timestamp_ms: q.ms })),
    tempoMs,
  );
  const quadro = lista.at(posicao);
  const vez = escolhas[0] === undefined ? 0 : 1;
  const nome = (quem: Quem, comLado: boolean) =>
    comLado
      ? t(quem === 0 ? "laboratorio.lutadores.aka" : "laboratorio.lutadores.shiro")
      : t("laboratorio.lutadores.lutador_frase", { n: quem + 1 });

  const faltaLado = acompanhamento === undefined ? [] : semLado(acompanhamento);
  const marcaSemLado = faltaLado.at(0);
  const trechoSemLado = !enviando && dizendoLado ? marcaSemLado : undefined;
  // Depois de uma marca, as posições antigas não valem com os nomes novos: ninguém tem nome até as novas chegarem (LQ1).
  const quemE = enviando || quadros.isFetching ? NENHUMA : quadro?.lutadores;
  // Quem é quem no instante mostrado, para os nomes nas caixas.
  const trechoAqui = acompanhamento?.trechos.filter(({ ms }) => ms <= (quadro?.ms ?? tempoMs) + 0.5).at(-1);
  // O quadro em que o acompanhamento parou, com quem ainda é seguido.
  const noPonto = parado && quadro !== undefined && Math.abs(quadro.ms - acompanhamento.ate_ms) < 0.5;
  const trechoParado = acompanhamento?.trechos.filter(({ ate_ms }) => ate_ms === acompanhamento.ate_ms).at(-1);
  // A marca adiante, se houver: é até ela que o trecho pode ficar sem marcar (LQ2).
  const marcaAdiante = acompanhamento?.trechos.find(({ ms }) => ms > (quadro?.ms ?? tempoMs) + 0.5);
  const pergunta = !enviando && !corrigindo && situacao === "pergunta" ? acompanhamento?.pergunta : undefined;
  const encoberto = pergunta ? ((pergunta.lutador - 1) as Quem) : undefined;
  const perdido =
    marcando && !corrigindo && acompanhamento?.perdidos.filter(Boolean).length === 1
      ? (acompanhamento.perdidos.indexOf(true) as Quem)
      : undefined;

  useEffect(() => {
    fechado.current = false;
    return () => {
      fechado.current = true;
    };
  }, []);

  // O vídeo toca direto do arquivo da pasta (LO10); o endereço é solto ao fechar.
  useEffect(() => {
    const elemento = video.current;
    const endereco = URL.createObjectURL(arquivo);
    if (elemento !== null) {
      elemento.src = endereco;
    }
    return () => {
      elemento?.removeAttribute("src");
      URL.revokeObjectURL(endereco);
    };
  }, [arquivo]);

  const irPara = useCallback(
    (ms: number) => {
      const alvo = Math.max(0, Math.min(ms, fimMs));
      setTempoMs(alvo);
      setTocando(false);
      // As escolhas são deste quadro: em outro, os números das pessoas são outros.
      setEscolhas(NENHUMA);
      if (video.current !== null) {
        video.current.pause();
        // Um milésimo a mais: o navegador arredonda para baixo e mostraria o quadro anterior.
        video.current.currentTime = (alvo + 1) / 1000;
      }
    },
    [fimMs],
  );

  useEffect(() => {
    if (!tocando) {
      return;
    }
    let pedido = 0;
    const passo = () => {
      if (video.current !== null) {
        setTempoMs(video.current.currentTime * 1000);
      }
      pedido = requestAnimationFrame(passo);
    };
    pedido = requestAnimationFrame(passo);
    return () => {
      cancelAnimationFrame(pedido);
    };
  }, [tocando]);

  const guardar = (novo: Acompanhamento) => {
    consultas.setQueryData<Acompanhamento[]>(chaveAcompanhamentos, (antes = []) => [
      ...antes.filter((a) => a.extracao_id !== novo.extracao_id),
      novo,
    ]);
  };
  const caminho = { params: { path: { extracao_id: extracao.id } } };

  /** Chama o servidor até acabar, perder alguém ou ter uma pergunta; no fim do vídeo, pede as sugestões. */
  const seguir = async (inicial: Acompanhamento) => {
    let atual = inicial;
    try {
      while (atual.situacao === "andando" && !fechado.current) {
        atual = await exigir(cliente.POST("/api/v1/admin/laboratorio/extracoes/{extracao_id}/acompanhar", caminho));
        guardar(atual);
      }
    } finally {
      await consultas.invalidateQueries({ queryKey: [...CHAVE_LAB, "quadros", extracao.id] });
    }
    if (atual.situacao === "concluido" && atual.sugestoes_em === null && !fechado.current) {
      const golpes = await exigir(cliente.POST("/api/v1/admin/laboratorio/extracoes/{extracao_id}/sugestoes", caminho));
      consultas.setQueryData([...CHAVE_LAB, "sugestoes", extracao.id], golpes);
      await consultas.invalidateQueries({ queryKey: chaveAcompanhamentos });
    }
    if ((atual.situacao === "perdido" || atual.situacao === "pergunta") && !fechado.current) {
      irPara(atual.ate_ms);
    }
  };

  const enviarMarca = (corpo: {
    pedaco: number;
    posicao: number;
    lutadores: Par;
    cobertos: [boolean, boolean];
    lados: Lados;
    conferido?: boolean;
  }) =>
    exigir(
      cliente.PUT("/api/v1/admin/laboratorio/extracoes/{extracao_id}/lutadores", {
        ...caminho,
        body: { conferido: false, ...corpo },
      }),
    );
  const marcar = ([um, dois]: readonly [Escolha, Escolha], lados: Lados = semFita ? "sem-fita" : "fita") =>
    executar(async () => {
      const pedaco = quadros.data?.pedaco;
      if (pedaco === undefined) {
        return;
      }
      const pessoa = (escolha: Escolha) => (typeof escolha === "number" ? escolha : null);
      const novo = await enviarMarca({
        pedaco,
        posicao,
        lutadores: [pessoa(um), pessoa(dois)],
        cobertos: [um === "encoberto", dois === "encoberto"],
        lados,
      });
      setCorrigindo(false);
      setEscolhas(NENHUMA);
      guardar(novo);
      await seguir(novo);
    });

  /** Muda só um dos dois no quadro em que parou; o outro é quem o sistema já seguia. */
  const responder = (quem: Quem, escolha: Escolha) => {
    const outro = quemE?.at(1 - quem) ?? "fora";
    return marcar(quem === 0 ? [escolha, outro] : [outro, escolha], trechoParado?.lados ?? undefined);
  };
  // Um clique só, quando se sabe onde está o outro lutador.
  const soEncoberto =
    perdido !== undefined && noPonto && trechoParado?.lados && typeof quemE?.[1 - perdido] === "number"
      ? perdido
      : undefined;

  const dizerLado = (trecho: Trecho, aka: 1 | 2 | null, procurar: boolean) =>
    executar(async () => {
      const { pedaco, posicao: marca } = trecho;
      const [um = null, dois = null] = trecho.lutadores;
      const lutadores: Par = aka === 2 ? [dois, um] : [um, dois];
      const novo = procurar
        ? await enviarMarca({
            pedaco,
            posicao: marca,
            lutadores,
            cobertos: [lutadores[0] === null, lutadores[1] === null],
            lados: aka === null ? "sem-fita" : "fita",
          })
        : await exigir(
            cliente.PUT("/api/v1/admin/laboratorio/extracoes/{extracao_id}/lados", {
              ...caminho,
              body: { pedaco, posicao: marca, aka },
            }),
          );
      guardar(novo);
      await consultas.invalidateQueries({ queryKey: [...CHAVE_LAB, "quadros", extracao.id] });
      const seguinte = semLado(novo).at(0);
      if (seguinte !== undefined) {
        irPara(seguinte.ms);
        return;
      }
      setDizendoLado(false);
      await consultas.invalidateQueries({ queryKey: [...CHAVE_LAB, "sugestoes", extracao.id] });
      await seguir(novo);
    });

  /** A resposta ao aviso da fita é uma marca no quadro em que a troca começou (LR5, #320). */
  const decidir = ({ quadro: onde }: Troca, trocar: boolean) =>
    executar(async () => {
      const [aka = null, shiro = null] = onde.lutadores;
      const novo = await enviarMarca({
        pedaco: onde.pedaco,
        posicao: onde.posicao,
        lutadores: trocar ? [shiro, aka] : [aka, shiro],
        cobertos: [false, false],
        lados: "fita",
        conferido: true,
      });
      guardar(novo);
      await seguir(novo);
    });

  /** Segue tudo de novo, com as mesmas marcas (LR2, #318). */
  const refazer = () =>
    executar(async () => {
      const novo = await exigir(cliente.POST("/api/v1/admin/laboratorio/extracoes/{extracao_id}/refazer", caminho));
      setRefazendo(false);
      guardar(novo);
      await seguir(novo);
    });

  const livre = !enviando && !marcando && !refazendo && !dizendoLado && situacao === "concluido";
  const troca = livre && !fitas.lendo ? fitas.trocas?.at(0) : undefined;
  const trocaMs = troca?.de;
  const mostrada = useRef<number>(undefined);
  // O vídeo vai para o ponto em que a troca começou (LR4), uma vez só, e nunca enquanto toca.
  useEffect(() => {
    if (trocaMs !== undefined && !tocando && mostrada.current !== trocaMs) {
      mostrada.current = trocaMs;
      irPara(trocaMs);
    }
  }, [trocaMs, tocando, irPara]);

  const escolher = (pessoa: Escolha) => {
    const [primeiro] = escolhas;
    if (primeiro === undefined) {
      setEscolhas([pessoa, undefined]);
      return;
    }
    setEscolhas([primeiro, pessoa]);
    void marcar([primeiro, pessoa]);
  };

  const alternar = () => {
    if (tocando) {
      irPara(quadro?.ms ?? tempoMs);
      return;
    }
    setEscolhas(NENHUMA);
    video.current?.play().then(
      () => {
        setTocando(true);
      },
      () => {
        setTocando(false);
      },
    );
  };
  const passar = (direcao: -1 | 1) => {
    irPara(lista.at(Math.max(0, posicao + direcao))?.ms ?? tempoMs + (direcao * 1000) / 30);
  };

  const instrucao = () => {
    if (enviando) {
      return (
        <Estado tipo="processamento">
          {situacao === "concluido"
            ? t("laboratorio.lutadores.procurando")
            : t("laboratorio.lutadores.seguindo", {
                tempo: relogio(acompanhamento?.ate_ms ?? 0),
                fim: relogio(fimMs),
              })}
        </Estado>
      );
    }
    if (trechoSemLado !== undefined) {
      return (
        <>
          <span className="block text-texto-suave">
            {t("laboratorio.lutadores.marcas_sem_lado", { count: faltaLado.length })}
          </span>
          <span className="block font-medium">
            {trechoSemLado.lutadores.includes(null)
              ? t("laboratorio.lutadores.que_lado", { n: trechoSemLado.lutadores[0] === null ? 2 : 1 })
              : t("laboratorio.lutadores.quem_e_aka")}
          </span>
        </>
      );
    }
    if (encoberto !== undefined) {
      const quem = nome(encoberto, trechoParado?.lados === "fita");
      return (
        <>
          <span className="block font-medium">{t("laboratorio.lutadores.e_ele", { quem })}</span>
          <span className="block text-texto-suave">{t("laboratorio.lutadores.e_ele_ajuda", { quem })}</span>
        </>
      );
    }
    if (!marcando) {
      if (faltaLado.length > 0 && situacao === "concluido") {
        return (
          <Estado tipo="atencao">{t("laboratorio.lutadores.marcas_sem_lado", { count: faltaLado.length })}</Estado>
        );
      }
      return situacao === "andando" ? (
        <Estado tipo="atencao">{t("laboratorio.lutadores.interrompido")}</Estado>
      ) : troca !== undefined ? (
        <Estado tipo="atencao">{t("laboratorio.fitas.trocados", { count: fitas.trocas?.length ?? 0 })}</Estado>
      ) : (
        <Estado tipo="sucesso">{t("laboratorio.lutadores.conferir")}</Estado>
      );
    }
    const seguinteAoParado = acompanhamento?.trechos.find(({ ms }) => ms > acompanhamento.ate_ms);
    const perdidos = corrigindo ? [] : (acompanhamento?.perdidos ?? []);
    return (
      <>
        {perdidos.some(Boolean) && (
          <Estado tipo="atencao">
            {perdidos.every(Boolean)
              ? t("laboratorio.lutadores.perdeu_os_dois", { tempo: relogio(acompanhamento?.ate_ms ?? 0) })
              : t("laboratorio.lutadores.perdeu", {
                  quem: nome(perdidos[0] ? 0 : 1, trechoParado?.lados === "fita"),
                  tempo: relogio(acompanhamento?.ate_ms ?? 0),
                })}
            {seguinteAoParado !== undefined && (
              <> {t("laboratorio.lutadores.proxima_marca", { ate: relogio(seguinteAoParado.ms) })}</>
            )}
          </Estado>
        )}
        <span className="block font-medium">
          {semFita
            ? t("laboratorio.lutadores.clique", { n: vez + 1 })
            : t(vez === 0 ? "laboratorio.lutadores.clique_aka" : "laboratorio.lutadores.clique_shiro")}
        </span>
      </>
    );
  };

  const comLado = marcando && !tocando ? !semFita : trechoAqui?.lados === "fita";

  return (
    <div role="group" aria-labelledby={id} className="flex flex-col gap-3">
      <p id={id} className="sr-only">
        {t("laboratorio.lutadores.quadro", { nome: arquivo.name })}
      </p>
      <div role="status" className="text-sm">
        {instrucao()}
      </div>
      {marcando && (
        <p className="max-w-prose text-sm text-texto-suave">
          {t(semFita ? "laboratorio.lutadores.como_sem_fita" : "laboratorio.lutadores.como")}
        </p>
      )}
      {enviando && (
        <progress
          aria-label={t("laboratorio.lutadores.andamento")}
          className={cn(PROGRESSO, "max-w-md")}
          max={Math.max(fimMs, 1)}
          value={acompanhamento?.ate_ms ?? 0}
        />
      )}
      {ilegivel && <Alerta>{t("laboratorio.lutadores.ilegivel")}</Alerta>}
      {quadros.isError && <Alerta>{mensagemErro(t, quadros.error)}</Alerta>}
      <Alerta>{erro}</Alerta>
      <div className="relative w-full overflow-hidden rounded-md bg-video">
        <video
          ref={video}
          muted
          playsInline
          preload="auto"
          aria-label={t("laboratorio.lutadores.video")}
          className="block w-full"
          onLoadedMetadata={(evento) => {
            evento.currentTarget.currentTime = (tempoMs + 1) / 1000;
          }}
          onError={() => {
            setIlegivel(true);
          }}
          onEnded={() => {
            setTocando(false);
          }}
        />
        {quadro !== undefined && (
          <Caixas
            pessoas={quadro.pessoas}
            donos={marcando && !tocando ? escolhas : (quemE ?? NENHUMA)}
            nomes={[nome(0, comLado), nome(1, comLado)]}
            comLado={comLado}
            candidato={noPonto && !tocando ? pergunta?.pessoa : undefined}
            aoEscolher={
              tocando
                ? undefined
                : marcando
                  ? escolher
                  : encoberto !== undefined && noPonto && !quadros.isFetching
                    ? (pessoa) => void responder(encoberto, pessoa)
                    : undefined
            }
          />
        )}
      </div>
      <input
        type="range"
        min={0}
        max={Math.ceil(fimMs)}
        step={1}
        value={Math.min(tempoMs, fimMs)}
        disabled={enviando}
        aria-label={t("laboratorio.lutadores.linha")}
        aria-valuetext={relogio(tempoMs)}
        onChange={(evento) => {
          irPara(Number(evento.currentTarget.value));
        }}
        className="w-full"
      />
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          disabled={enviando}
          onClick={() => {
            irPara(tempoMs - SALTO_MS);
          }}
        >
          {t("laboratorio.lutadores.voltar_segundo")}
        </Botao>
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          disabled={enviando}
          onClick={() => {
            passar(-1);
          }}
        >
          {t("laboratorio.lutadores.quadro_anterior")}
        </Botao>
        <Botao type="button" variante="contorno" tamanho="pequeno" disabled={enviando} onClick={alternar}>
          {t(tocando ? "laboratorio.lutadores.parar" : "laboratorio.lutadores.tocar")}
        </Botao>
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          disabled={enviando}
          onClick={() => {
            passar(1);
          }}
        >
          {t("laboratorio.lutadores.quadro_seguinte")}
        </Botao>
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          disabled={enviando}
          onClick={() => {
            irPara(tempoMs + SALTO_MS);
          }}
        >
          {t("laboratorio.lutadores.avancar_segundo")}
        </Botao>
        <span className="text-texto-suave">
          {t("laboratorio.lutadores.instante", { tempo: relogio(tempoMs), fim: relogio(fimMs) })}
        </span>
      </div>
      {trechoSemLado !== undefined && (
        <DizerLado
          key={trechoSemLado.ms}
          trecho={trechoSemLado}
          aoDizer={(aka, procurar) => void dizerLado(trechoSemLado, aka, procurar)}
        />
      )}
      {livre && fitas.lendo && (
        <p className="text-sm text-texto-suave">
          {t("laboratorio.fitas.lendo", { tempo: relogio(fitas.ateMs), fim: relogio(fimMs) })}
        </p>
      )}
      {livre && !fitas.lendo && (fitas.falhou || fitas.trocas?.length === 0) && (
        <p className="max-w-prose text-sm text-texto-suave">
          {t(fitas.falhou ? "laboratorio.fitas.falhou" : "laboratorio.fitas.nenhuma")}
        </p>
      )}
      {troca !== undefined && (
        <div className="flex flex-col gap-2 rounded-md border border-atencao p-3 text-sm">
          <p className="max-w-prose">
            <span className="block font-medium">
              {t("laboratorio.fitas.pergunta", { de: relogio(troca.de), ate: relogio(troca.ate) })}
            </span>
            <span className="block text-texto-suave">{t("laboratorio.fitas.ajuda")}</span>
          </p>
          <div className="flex flex-wrap gap-2 sm:justify-end">
            <Botao
              type="button"
              variante="fantasma"
              onClick={() => {
                irPara(troca.de);
              }}
            >
              {t("laboratorio.sugestoes.ver", { tempo: relogio(troca.de) })}
            </Botao>
            <Botao type="button" variante="contorno" onClick={() => void decidir(troca, false)}>
              {t("laboratorio.fitas.certo")}
            </Botao>
            <Botao type="button" onClick={() => void decidir(troca, true)}>
              {t("laboratorio.fitas.trocar")}
            </Botao>
          </div>
        </div>
      )}
      {marcando && !tocando && (vez === 0 || typeof escolhas[0] === "number") && (
        <p className="max-w-prose text-sm text-texto-suave">{t("laboratorio.lutadores.saiu_ou_encoberto")}</p>
      )}
      <div className="flex flex-wrap gap-2 empty:hidden sm:justify-end">
        {encoberto !== undefined &&
          (noPonto && !tocando ? (
            <>
              <Botao
                type="button"
                variante="fantasma"
                onClick={() => {
                  setCorrigindo(true);
                }}
              >
                {t("laboratorio.lutadores.marcar_de_novo")}
              </Botao>
              <Botao
                type="button"
                variante="contorno"
                disabled={quadros.isFetching}
                onClick={() => void responder(encoberto, "encoberto")}
              >
                {t("laboratorio.lutadores.nao_e_ele")}
              </Botao>
              <Botao
                type="button"
                disabled={quadros.isFetching}
                onClick={() => {
                  if (pergunta) {
                    void responder(encoberto, pergunta.pessoa);
                  }
                }}
              >
                {t("laboratorio.lutadores.sim_e_ele")}
              </Botao>
            </>
          ) : (
            <Botao
              type="button"
              variante="contorno"
              onClick={() => {
                irPara(acompanhamento?.ate_ms ?? 0);
              }}
            >
              {t("laboratorio.lutadores.voltar_pergunta")}
            </Botao>
          ))}
        {marcando && (
          <>
            {corrigindo && (
              <Botao
                type="button"
                variante="fantasma"
                onClick={() => {
                  setCorrigindo(false);
                  setEscolhas(NENHUMA);
                }}
              >
                {t("laboratorio.lutadores.desistir")}
              </Botao>
            )}
            {escolhas[0] !== undefined && (
              <Botao
                type="button"
                variante="fantasma"
                onClick={() => {
                  setEscolhas(NENHUMA);
                }}
              >
                {t("laboratorio.lutadores.refazer")}
              </Botao>
            )}
            {acompanhamento !== undefined && (
              <Botao
                type="button"
                variante="contorno"
                disabled={quadro === undefined || tocando}
                onClick={() => void marcar(["fora", "fora"])}
              >
                {marcaAdiante === undefined
                  ? t("laboratorio.lutadores.ninguem")
                  : t(noPonto && !corrigindo ? "laboratorio.lutadores.deixar" : "laboratorio.lutadores.ninguem_ate", {
                      ate: relogio(marcaAdiante.ms),
                    })}
              </Botao>
            )}
            {escolhas[0] === undefined && (
              <Botao
                type="button"
                variante="contorno"
                onClick={() => {
                  setSemFita(!semFita);
                }}
              >
                {t(semFita ? "laboratorio.lutadores.com_fita" : "laboratorio.lutadores.sem_fita")}
              </Botao>
            )}
            {(vez === 0 || typeof escolhas[0] === "number") && (
              <>
                <Botao
                  type="button"
                  variante="contorno"
                  disabled={quadro === undefined || tocando}
                  onClick={() => {
                    escolher("fora");
                  }}
                >
                  {t("laboratorio.lutadores.nao_aparece", { quem: nome(vez, !semFita) })}
                </Botao>
                {(vez === 1 || soEncoberto === undefined) && (
                  <Botao
                    type="button"
                    variante="contorno"
                    disabled={quadro === undefined || tocando}
                    onClick={() => {
                      escolher("encoberto");
                    }}
                  >
                    {t("laboratorio.lutadores.encoberto", { quem: nome(vez, !semFita) })}
                  </Botao>
                )}
              </>
            )}
            {vez === 0 && soEncoberto !== undefined && (
              <Botao
                type="button"
                className="h-auto min-h-10 max-w-full py-2 whitespace-normal"
                disabled={tocando}
                onClick={() => void responder(soEncoberto, "encoberto")}
              >
                {t("laboratorio.lutadores.encoberto_continuar", {
                  quem: nome(soEncoberto, trechoParado?.lados === "fita"),
                })}
              </Botao>
            )}
          </>
        )}
        {!enviando && refazendo && (
          <>
            <p role="status" className="w-full text-sm">
              <span className="block font-medium">{t("laboratorio.lutadores.refazer_pergunta")}</span>
              <span className="block text-texto-suave">{t("laboratorio.lutadores.refazer_ajuda")}</span>
            </p>
            <Botao
              type="button"
              variante="fantasma"
              onClick={() => {
                setRefazendo(false);
              }}
            >
              {t("laboratorio.lutadores.refazer_nao")}
            </Botao>
            <Botao type="button" onClick={() => void refazer()}>
              {t("laboratorio.lutadores.refazer_sim")}
            </Botao>
          </>
        )}
        {!enviando &&
          !marcando &&
          !refazendo &&
          pergunta === undefined &&
          !dizendoLado &&
          acompanhamento !== undefined && (
            <>
              {situacao === "concluido" && (
                <Botao
                  type="button"
                  variante="contorno"
                  onClick={() => {
                    setRefazendo(true);
                  }}
                >
                  {t("laboratorio.lutadores.refazer_marcas")}
                </Botao>
              )}
              <Botao
                type="button"
                variante="contorno"
                onClick={() => {
                  irPara(quadro?.ms ?? tempoMs);
                  setCorrigindo(true);
                }}
              >
                {t("laboratorio.lutadores.corrigir")}
              </Botao>
              {marcaSemLado !== undefined && (
                <Botao
                  type="button"
                  onClick={() => {
                    irPara(marcaSemLado.ms);
                    setDizendoLado(true);
                  }}
                >
                  {t("laboratorio.lutadores.dizer_lado")}
                </Botao>
              )}
              {(situacao === "andando" || acompanhamento.sugestoes_em === null) && (
                <Botao type="button" onClick={() => void executar(() => seguir(acompanhamento))}>
                  {t("laboratorio.lutadores.continuar")}
                </Botao>
              )}
            </>
          )}
      </div>
      {acompanhamento !== undefined && <SemLutador acompanhamento={acompanhamento} irPara={irPara} />}
      {acompanhamento !== undefined && acompanhamento.sugestoes_em !== null && (
        <Sugestoes extracaoId={extracao.id} irPara={irPara} />
      )}
    </div>
  );
}
