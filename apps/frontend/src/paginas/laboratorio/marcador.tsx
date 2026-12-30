import { Botao, cn, Estado } from "@senpai/ui";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { indiceMaisProximo } from "../../analise/keypoints";
import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta } from "../../componentes/campo";
import { mensagemErro } from "../../erros";
import { useEnvio } from "../../formulario";
import { CHAVE_LAB, relogio, type Acompanhamento, type LabExtracao, type QuadrosDoVideo } from "../../laboratorio";
import { chaveAcompanhamentos } from "./consultas";
import { PROGRESSO } from "./fila";
import { Sugestoes } from "./sugestoes";

type Quem = 0 | 1;
/** A pessoa escolhida para cada lutador; `null` é "não aparece", e `undefined`, ainda não escolhida. */
type Escolhas = readonly [number | null | undefined, number | null | undefined];
const NENHUMA: Escolhas = [undefined, undefined];

const COR = ["border-atencao", "border-info"] as const;
/** Passos do tempo, em segundos, dos botões ao lado do play. */
const SALTO_MS = 1000;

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

/** As caixas sobre o vídeo: botões na hora de marcar; depois, só os dois lutadores. */
function Caixas({
  quadro,
  marcando,
  escolhas,
  aoEscolher,
}: {
  quadro: QuadrosDoVideo["quadros"][number];
  marcando: boolean;
  escolhas: Escolhas;
  aoEscolher: ((pessoa: number) => void) | undefined;
}) {
  const { t } = useTranslation();
  const estilo = ([x1, y1, x2, y2]: readonly number[]) => ({
    left: `${String(x1 * 100)}%`,
    top: `${String(y1 * 100)}%`,
    width: `${String((x2 - x1) * 100)}%`,
    height: `${String((y2 - y1) * 100)}%`,
  });
  const donos = marcando ? escolhas : quadro.lutadores;
  return quadro.pessoas.map((caixa, i) => {
    const quem = donos.indexOf(i);
    const rotulo = quem >= 0 && (
      <span className="absolute top-0 left-0 bg-video px-1 text-xs font-bold text-video-texto">{quem + 1}</span>
    );
    const borda = quem >= 0 ? cn("border-4", COR[quem as Quem]) : "border-2 border-dashed border-video-texto";
    if (marcando) {
      return (
        <button
          key={i}
          type="button"
          disabled={quem >= 0 || aoEscolher === undefined}
          aria-label={
            quem >= 0
              ? t("laboratorio.lutadores.pessoa_escolhida", { n: i + 1, lutador: quem + 1 })
              : t("laboratorio.lutadores.pessoa", { n: i + 1 })
          }
          onClick={() => aoEscolher?.(i)}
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
  const vazios = acompanhamento.trechos.flatMap((trecho, i) => {
    const seguinte = acompanhamento.trechos.at(i + 1);
    return seguinte !== undefined && trecho.perdidos.some(Boolean) ? [{ de: trecho.ate_ms, ate: seguinte.ms }] : [];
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

/**
 * O vídeo para marcar os dois lutadores (F09 entrega 3, #310; LO1, LO4 e LO10). Toca direto do arquivo da pasta. Dois
 * cliques, e o sistema segue os dois; quando perde um, volta aqui, no ponto em que perdeu, e pede de novo.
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
  const inicioMs = acompanhamento?.situacao === "perdido" ? acompanhamento.ate_ms : (extracao.inicio_ms ?? 0);
  const fimMs = extracao.fim_ms ?? 0;
  const [tempoMs, setTempoMs] = useState(inicioMs);
  const [tocando, setTocando] = useState(false);
  const [ilegivel, setIlegivel] = useState(false);
  const [corrigindo, setCorrigindo] = useState(false);
  const [escolhas, setEscolhas] = useState<Escolhas>(NENHUMA);
  const quadros = useQuadros(extracao.id, tempoMs);
  const { erro, enviando, executar } = useEnvio();

  const situacao = acompanhamento?.situacao;
  const marcando = !enviando && (corrigindo || situacao === undefined || situacao === "perdido");
  const lista = quadros.data?.quadros ?? [];
  const posicao = indiceMaisProximo(
    lista.map((q) => ({ timestamp_ms: q.ms })),
    tempoMs,
  );
  const quadro = lista.at(posicao);
  const vez = escolhas[0] === undefined ? 0 : 1;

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

  /** Chama o servidor até acabar ou perder alguém; no fim do vídeo, pede as sugestões. */
  const seguir = async (inicial: Acompanhamento) => {
    let atual = inicial;
    while (atual.situacao === "andando" && !fechado.current) {
      atual = await exigir(cliente.POST("/api/v1/admin/laboratorio/extracoes/{extracao_id}/acompanhar", caminho));
      guardar(atual);
    }
    if (atual.situacao === "concluido" && atual.sugestoes_em === null && !fechado.current) {
      const golpes = await exigir(cliente.POST("/api/v1/admin/laboratorio/extracoes/{extracao_id}/sugestoes", caminho));
      consultas.setQueryData([...CHAVE_LAB, "sugestoes", extracao.id], golpes);
      await consultas.invalidateQueries({ queryKey: chaveAcompanhamentos });
    }
    await consultas.invalidateQueries({ queryKey: [...CHAVE_LAB, "quadros", extracao.id] });
    if (atual.situacao === "perdido" && !fechado.current) {
      irPara(atual.ate_ms);
    }
  };

  const marcar = (lutadores: [number | null, number | null]) =>
    executar(async () => {
      const pedaco = quadros.data?.pedaco;
      if (pedaco === undefined) {
        return;
      }
      const novo = await exigir(
        cliente.PUT("/api/v1/admin/laboratorio/extracoes/{extracao_id}/lutadores", {
          ...caminho,
          body: { pedaco, posicao, lutadores },
        }),
      );
      setCorrigindo(false);
      setEscolhas(NENHUMA);
      guardar(novo);
      await seguir(novo);
    });

  const escolher = (pessoa: number | null) => {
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
    if (!marcando) {
      return situacao === "andando" ? (
        <Estado tipo="atencao">{t("laboratorio.lutadores.interrompido")}</Estado>
      ) : (
        <Estado tipo="sucesso">{t("laboratorio.lutadores.conferir")}</Estado>
      );
    }
    const perdidos = corrigindo ? [] : (acompanhamento?.perdidos ?? []);
    return (
      <>
        {perdidos.some(Boolean) && (
          <Estado tipo="atencao">
            {perdidos.every(Boolean)
              ? t("laboratorio.lutadores.perdeu_os_dois", { tempo: relogio(acompanhamento?.ate_ms ?? 0) })
              : t("laboratorio.lutadores.perdeu", {
                  n: perdidos[0] ? 1 : 2,
                  tempo: relogio(acompanhamento?.ate_ms ?? 0),
                })}
          </Estado>
        )}
        <span className="block font-medium">{t("laboratorio.lutadores.clique", { n: vez + 1 })}</span>
      </>
    );
  };

  return (
    <div role="group" aria-labelledby={id} className="flex flex-col gap-3">
      <p id={id} className="sr-only">
        {t("laboratorio.lutadores.quadro", { nome: arquivo.name })}
      </p>
      <div role="status" className="text-sm">
        {instrucao()}
      </div>
      {marcando && <p className="max-w-prose text-sm text-texto-suave">{t("laboratorio.lutadores.como")}</p>}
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
            quadro={quadro}
            marcando={marcando && !tocando}
            escolhas={escolhas}
            aoEscolher={marcando ? escolher : undefined}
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
      <div className="flex flex-wrap gap-2 empty:hidden sm:justify-end">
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
                onClick={() => void marcar([null, null])}
              >
                {t("laboratorio.lutadores.ninguem")}
              </Botao>
            )}
            {escolhas[0] !== null && (
              <Botao
                type="button"
                variante="contorno"
                disabled={quadro === undefined || tocando}
                onClick={() => {
                  escolher(null);
                }}
              >
                {t("laboratorio.lutadores.nao_aparece", { n: vez + 1 })}
              </Botao>
            )}
          </>
        )}
        {!enviando && !marcando && acompanhamento !== undefined && (
          <>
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
