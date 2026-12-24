import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { ehTipoDeVideo, enviarVideo } from "../../analise/envio";
import { fonteDoVideo } from "../../analise/fonte-video";
import { medirVideo } from "../../analise/medir-video";
import { Cancelado } from "../../analise/processar";
import {
  arredondarDeslocamento,
  DESLOCAMENTO_MAXIMO_MS,
  deslocamentoValido,
  duracaoDoQuadro,
  linhaDoTempo,
  posicaoNoVideo,
  precisaReposicionar,
  type Faixa,
} from "../../analise/sincronia";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { mensagemErro } from "../../erros";
import { useNumeros } from "../../numeros";
import { AnalisarAngulo } from "./angulo";
import { caminhoResultado } from "./caminhos";
import { CorrigirLados } from "./correcao";
import { FusaoDaLuta } from "./fusao";

/** Até 4 vídeos lado a lado (decisão EE11), sincronizados desde a F08-04a (#215). */
export const MAX_VIDEOS = 4;

export const chaveSessao = (dojoId: string, sessaoId: string) => ["sessao", dojoId, sessaoId] as const;

type VideoSaida = components["schemas"]["VideoSaida"];
type AnaliseDaSessao = components["schemas"]["AnaliseDaSessaoSaida"];

/**
 * A análise vigente de cada vídeo (A3): a mais recente que nenhuma correção substituiu. As análises chegam da mais
 * antiga para a mais nova.
 */
export function analisesVigentes(analises: readonly AnaliseDaSessao[]): Map<string, AnaliseDaSessao> {
  const substituidas = new Set(analises.map((analise) => analise.substitui_id).filter((id) => id !== null));
  const vigentes = new Map<string, AnaliseDaSessao>();
  for (const analise of analises) {
    if (analise.video_id !== null && !substituidas.has(analise.id)) {
      vigentes.set(analise.video_id, analise);
    }
  }
  return vigentes;
}

/** Passos do ajuste do deslocamento, em ms; `quadro` usa a duração do quadro do vídeo (fps medido). */
const PASSOS = [
  { rotulo: "menos_segundo", ms: -1000 },
  { rotulo: "menos_100", ms: -100 },
  { rotulo: "menos_quadro", ms: "quadro", sinal: -1 },
  { rotulo: "mais_quadro", ms: "quadro", sinal: 1 },
  { rotulo: "mais_100", ms: 100 },
  { rotulo: "mais_segundo", ms: 1000 },
] as const;

interface PropsVideo {
  dojoId: string;
  videoId: string;
  numero: number;
  /** Fora do trecho deste vídeo no instante comum: o vídeo fica parado, com o aviso. */
  fora: boolean;
  aoElemento: (elemento: HTMLVideoElement | null) => void;
  /** Duração e carregamento: a grade recoloca o vídeo na posição sincronizada (também depois de renovar a URL). */
  aoCarregar: (duracaoMs: number | null) => void;
}

/** Um vídeo da sessão, pela URL temporária; renova uma vez quando o vídeo falha (a URL vale 5 minutos). */
function VideoDaSessao({ dojoId, videoId, numero, fora, aoElemento, aoCarregar }: PropsVideo) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const [renovado, setRenovado] = useState(false);
  const [falhou, setFalhou] = useState(false);
  // WebM gravado pelo MediaRecorder (#228): sem a duração no cabeçalho; o salto ao fim faz o navegador medi-la.
  const medindo = useRef(false);
  const url = useQuery({
    queryKey: ["video-url", dojoId, videoId],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/videos/{video_id}/url", {
          params: { path: { dojo_id: dojoId, video_id: videoId } },
          signal,
        }),
      ),
    staleTime: 0,
    gcTime: 0,
  });
  return (
    <>
      {url.isError ? (
        <p role="alert">{mensagemErro(t, url.error)}</p>
      ) : url.data === undefined ? (
        <Carregando />
      ) : (
        <video
          key={url.data.url}
          ref={aoElemento}
          src={url.data.url}
          playsInline
          muted
          preload="metadata"
          className="w-full rounded-md border border-borda bg-video"
          aria-label={t("resultado.grade.video", { n: numero })}
          onLoadedMetadata={(evento) => {
            const video = evento.currentTarget;
            const duracao = video.duration;
            if (duracao === Number.POSITIVE_INFINITY) {
              // A grade só é avisada depois da medida: o reposicionamento dela desfaria o salto.
              medindo.current = true;
              video.currentTime = Number.MAX_SAFE_INTEGER;
              return;
            }
            aoCarregar(Number.isFinite(duracao) ? duracao * 1000 : null);
          }}
          onDurationChange={(evento) => {
            const video = evento.currentTarget;
            if (!medindo.current || !Number.isFinite(video.duration)) {
              return;
            }
            medindo.current = false;
            video.currentTime = 0;
            aoCarregar(video.duration * 1000);
          }}
          onError={() => {
            if (renovado) {
              setFalhou(true);
            } else {
              setRenovado(true);
              void url.refetch();
            }
          }}
        />
      )}
      {falhou && <p role="alert">{t("resultado.fonte.video_falhou")}</p>}
      {fora && <p className="text-xs">{t("resultado.grade.fora")}</p>}
    </>
  );
}

type EstadoAjuste = { fase: "livre" } | { fase: "salvando" } | { fase: "salvo" } | { fase: "falha"; mensagem: string };

interface PropsAjuste {
  video: VideoSaida;
  numero: number;
  /** O valor em uso na grade: o rascunho, se houver, ou o salvo. */
  valor: number;
  texto: string;
  estado: EstadoAjuste;
  aoMudar: (texto: string, valor: number | null) => void;
  aoSalvar: () => void;
  aoDesfazer: () => void;
}

/** Ajuste do deslocamento de um vídeo (só o titular): botões de passo, campo em ms, salvar e desfazer. */
function AjusteDeslocamento({ video, numero, valor, texto, estado, aoMudar, aoSalvar, aoDesfazer }: PropsAjuste) {
  const { t } = useTranslation();
  const idCampo = useId();
  const valido = texto.trim() !== "" && deslocamentoValido(Number(texto.replace(",", ".")));
  const mudou = valor !== video.deslocamento_ms || texto !== String(video.deslocamento_ms);
  const salvando = estado.fase === "salvando";
  const passo = (ms: number) => {
    const novo = arredondarDeslocamento(
      Math.max(-DESLOCAMENTO_MAXIMO_MS, Math.min(DESLOCAMENTO_MAXIMO_MS, valor + ms)),
    );
    aoMudar(String(novo), novo);
  };
  return (
    <fieldset className="flex flex-col gap-1 text-xs" disabled={salvando}>
      <legend className="font-medium">{t("resultado.grade.ajuste.titulo", { n: numero })}</legend>
      <div className="flex flex-wrap gap-1">
        {PASSOS.map((item) => (
          <Botao
            key={item.rotulo}
            type="button"
            variante="contorno"
            onClick={() => {
              passo(item.ms === "quadro" ? item.sinal * duracaoDoQuadro(video.fps) : item.ms);
            }}
          >
            {t(`resultado.grade.ajuste.${item.rotulo}`)}
          </Botao>
        ))}
      </div>
      <label htmlFor={idCampo}>{t("resultado.grade.ajuste.campo")}</label>
      <input
        id={idCampo}
        inputMode="decimal"
        value={texto}
        aria-invalid={!valido}
        className="rounded-md border border-borda px-2 py-1"
        onChange={(evento) => {
          const novoTexto = evento.target.value;
          const numero = Number(novoTexto.replace(",", "."));
          aoMudar(
            novoTexto,
            novoTexto.trim() !== "" && deslocamentoValido(numero) ? arredondarDeslocamento(numero) : null,
          );
        }}
      />
      {!valido && <p role="alert">{t("resultado.grade.ajuste.invalido")}</p>}
      <div className="flex flex-wrap gap-1">
        <Botao type="button" disabled={!valido || !mudou || salvando} onClick={aoSalvar}>
          {t("resultado.grade.ajuste.salvar")}
        </Botao>
        <Botao type="button" variante="contorno" disabled={!mudou || salvando} onClick={aoDesfazer}>
          {t("resultado.grade.ajuste.desfazer")}
        </Botao>
      </div>
      {estado.fase === "salvo" && <p role="status">{t("resultado.grade.ajuste.salvo")}</p>}
      {estado.fase === "falha" && <p role="alert">{estado.mensagem}</p>}
    </fieldset>
  );
}

interface Rascunho {
  texto: string;
  valor: number;
}

/** Pedido de fora para levar a grade a um instante comum, como "Ver nos vídeos" (F08-05b, R2). `vez` repete o pedido. */
export interface PedidoTempo {
  ms: number;
  vez: number;
}

/**
 * Os vídeos tocam juntos numa linha do tempo comum (F08-04a, #215; II4): cada um vai a `comum − deslocamento` e é
 * reposicionado quando se afasta mais de 100 ms (S2). O titular ajusta o deslocamento de cada vídeo e salva; quem tem
 * o compartilhamento vê com os deslocamentos salvos.
 */
function GradeSincronizada({
  dojoId,
  sessaoId,
  videos,
  titular,
  extra,
  pedidoTempo,
}: {
  dojoId: string;
  sessaoId: string;
  videos: readonly VideoSaida[];
  titular: boolean;
  /** O que aparece abaixo de cada vídeo, como a situação do ângulo na luta (F08-04b). */
  extra?: ((video: VideoSaida, numero: number) => ReactNode) | undefined;
  pedidoTempo?: PedidoTempo | null | undefined;
}) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const elementos = useRef(new Map<string, HTMLVideoElement>());
  const [duracoes, setDuracoes] = useState<Partial<Record<string, number | null>>>({});
  const [rascunhos, setRascunhos] = useState<Partial<Record<string, Rascunho>>>({});
  const [ajustes, setAjustes] = useState<Partial<Record<string, EstadoAjuste>>>({});
  // Nulo até a pessoa mexer: a grade começa no começo da linha do tempo, que pode ser negativo.
  const [tempoMs, setTempo] = useState<number | null>(null);
  const [tocando, setTocando] = useState(false);
  const tempoAtual = useRef(0);

  const itens = videos.map((video) => {
    const faixa: Faixa = {
      deslocamentoMs: rascunhos[video.id]?.valor ?? video.deslocamento_ms,
      duracaoMs: duracoes[video.id] ?? null,
    };
    return { video, faixa };
  });
  const faixas = itens.map((item) => item.faixa);
  const linha = linhaDoTempo(faixas);
  const instante = Math.min(Math.max(tempoMs ?? linha.inicioMs, linha.inicioMs), linha.fimMs);
  tempoAtual.current = instante;
  const itensAtuais = useRef(itens);
  itensAtuais.current = itens;
  const passoQuadro = duracaoDoQuadro(Math.max(...videos.map((video) => video.fps)));

  const mudarTempo = useCallback((ms: number) => {
    tempoAtual.current = ms;
    setTempo(ms);
  }, []);

  /** Leva cada vídeo à posição do instante comum; tocando, também dá play nos que estão no trecho. */
  const posicionar = useCallback((comumMs: number, forcar: boolean, tocar: boolean) => {
    for (const { video, faixa } of itensAtuais.current) {
      const elemento = elementos.current.get(video.id);
      if (elemento === undefined) {
        continue;
      }
      const posicao = posicaoNoVideo(comumMs, faixa);
      if (posicao === null) {
        if (!elemento.paused) {
          elemento.pause();
        }
        continue;
      }
      if (forcar || precisaReposicionar(elemento.currentTime * 1000, posicao)) {
        elemento.currentTime = posicao / 1000;
      }
      if (tocar && elemento.paused) {
        void elemento.play().catch(() => undefined);
      }
      if (!tocar && !elemento.paused) {
        elemento.pause();
      }
    }
  }, []);

  // Um pedido de fora para e leva a grade ao instante; o limite da linha do tempo vale no desenho.
  useEffect(() => {
    if (pedidoTempo !== null && pedidoTempo !== undefined) {
      setTocando(false);
      mudarTempo(pedidoTempo.ms);
    }
  }, [pedidoTempo, mudarTempo]);

  // Parado: cada mudança do instante ou dos deslocamentos recoloca os vídeos.
  const chaveDeslocamentos = faixas.map((faixa) => faixa.deslocamentoMs).join(";");
  useEffect(() => {
    if (!tocando) {
      posicionar(instante, true, false);
    }
  }, [tocando, instante, chaveDeslocamentos, posicionar]);

  // Tocando: o relógio comum anda pelo tempo real; a cada quadro desenhado, os vídeos são conferidos.
  useEffect(() => {
    if (!tocando) {
      return;
    }
    let pedido = 0;
    let anterior = performance.now();
    const passo = (agora: number) => {
      const fimMs = linhaDoTempo(itensAtuais.current.map((item) => item.faixa)).fimMs;
      const proximo = tempoAtual.current + (agora - anterior);
      anterior = agora;
      if (proximo >= fimMs) {
        mudarTempo(fimMs);
        setTocando(false);
        return;
      }
      mudarTempo(proximo);
      posicionar(proximo, false, true);
      pedido = requestAnimationFrame(passo);
    };
    pedido = requestAnimationFrame(passo);
    return () => {
      cancelAnimationFrame(pedido);
    };
  }, [tocando, mudarTempo, posicionar]);

  const alternar = () => {
    if (tocando) {
      setTocando(false);
      return;
    }
    const inicio = instante >= linha.fimMs ? linha.inicioMs : instante;
    mudarTempo(inicio);
    posicionar(inicio, true, true);
    setTocando(true);
  };

  const irPara = (ms: number) => {
    const limitado = Math.min(Math.max(ms, linha.inicioMs), linha.fimMs);
    mudarTempo(limitado);
    posicionar(limitado, true, tocando);
  };

  const mudarRascunho = (video: VideoSaida, texto: string, valor: number | null) => {
    setRascunhos((atuais) => ({
      ...atuais,
      [video.id]: { texto, valor: valor ?? atuais[video.id]?.valor ?? video.deslocamento_ms },
    }));
    setAjustes((atuais) => ({ ...atuais, [video.id]: { fase: "livre" } }));
  };

  const desfazer = (video: VideoSaida) => {
    setRascunhos((atuais) => Object.fromEntries(Object.entries(atuais).filter(([id]) => id !== video.id)));
    setAjustes((atuais) => ({ ...atuais, [video.id]: { fase: "livre" } }));
  };

  const salvar = async (video: VideoSaida) => {
    const rascunho = rascunhos[video.id];
    if (rascunho === undefined) {
      return;
    }
    setAjustes((atuais) => ({ ...atuais, [video.id]: { fase: "salvando" } }));
    try {
      await exigir(
        cliente.PATCH("/api/v1/dojos/{dojo_id}/videos/{video_id}", {
          params: { path: { dojo_id: dojoId, video_id: video.id } },
          body: { deslocamento_ms: rascunho.valor },
        }),
      );
      await consultas.invalidateQueries({ queryKey: chaveSessao(dojoId, sessaoId) });
      desfazer(video);
      setAjustes((atuais) => ({ ...atuais, [video.id]: { fase: "salvo" } }));
    } catch (erro) {
      setAjustes((atuais) => ({ ...atuais, [video.id]: { fase: "falha", mensagem: mensagemErro(t, erro) } }));
    }
  };

  const segundos = (ms: number) => decimal(ms / 1000, 2);

  return (
    <>
      <div
        className="flex flex-wrap items-center gap-2 text-sm"
        role="group"
        aria-label={t("resultado.grade.controles")}
      >
        <Botao
          type="button"
          variante="contorno"
          onClick={() => {
            irPara(instante - passoQuadro);
          }}
        >
          {t("resultado.grade.quadro_anterior")}
        </Botao>
        <Botao type="button" onClick={alternar}>
          {tocando ? t("resultado.grade.pausar") : t("resultado.grade.tocar")}
        </Botao>
        <Botao
          type="button"
          variante="contorno"
          onClick={() => {
            irPara(instante + passoQuadro);
          }}
        >
          {t("resultado.grade.quadro_seguinte")}
        </Botao>
        <input
          type="range"
          className="min-w-40 flex-1"
          min={linha.inicioMs}
          max={linha.fimMs}
          step={1}
          value={instante}
          aria-label={t("resultado.grade.linha")}
          aria-valuetext={t("resultado.grade.instante", { tempo: segundos(instante), fim: segundos(linha.fimMs) })}
          onChange={(evento) => {
            irPara(Number(evento.target.value));
          }}
        />
        <span aria-live="off">
          {t("resultado.grade.instante", { tempo: segundos(instante), fim: segundos(linha.fimMs) })}
        </span>
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {itens.map(({ video, faixa }, indice) => {
          const fora = posicaoNoVideo(instante, faixa) === null;
          const rascunho = rascunhos[video.id];
          return (
            <figure key={video.id} className="flex flex-col gap-1">
              <VideoDaSessao
                dojoId={dojoId}
                videoId={video.id}
                numero={indice + 1}
                fora={fora}
                aoElemento={(elemento) => {
                  if (elemento === null) {
                    elementos.current.delete(video.id);
                  } else {
                    elementos.current.set(video.id, elemento);
                  }
                }}
                aoCarregar={(duracaoMs) => {
                  setDuracoes((atuais) => ({ ...atuais, [video.id]: duracaoMs }));
                  posicionar(tempoAtual.current, true, tocando);
                }}
              />
              <figcaption className="text-xs text-texto-suave">
                {t("resultado.grade.legenda", {
                  n: indice + 1,
                  valor: decimal(rascunho?.valor ?? video.deslocamento_ms, 0),
                })}
              </figcaption>
              {extra?.(video, indice + 1)}
              {titular && (
                <AjusteDeslocamento
                  video={video}
                  numero={indice + 1}
                  valor={rascunho?.valor ?? video.deslocamento_ms}
                  texto={rascunho?.texto ?? String(video.deslocamento_ms)}
                  estado={ajustes[video.id] ?? { fase: "livre" }}
                  aoMudar={(texto, valor) => {
                    mudarRascunho(video, texto, valor);
                  }}
                  aoSalvar={() => void salvar(video)}
                  aoDesfazer={() => {
                    desfazer(video);
                  }}
                />
              )}
            </figure>
          );
        })}
      </div>
    </>
  );
}

type Etapa =
  | { fase: "escolher" }
  | { fase: "medindo"; tempoMs: number; duracaoMs: number | null }
  | { fase: "enviando" }
  | { fase: "enviado" };

/**
 * Outro ângulo da mesma sessão (decisão EE11): o vídeo é medido no navegador (largura, altura e fps, sem o motor) e
 * enviado com a declaração sobre terceiros vigente. Só o titular; a API exige o consentimento de serviço.
 */
function AdicionarAngulo({
  dojoId,
  sessaoId,
  aoAnalisar,
}: {
  dojoId: string;
  sessaoId: string;
  /** Só na luta (A2 e A4): depois do envio, oferece analisar o ângulo com o mesmo arquivo. */
  aoAnalisar: ((videoId: string, arquivo: File) => void) | null;
}) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const idArquivo = useId();
  const idDeclaracao = useId();
  const video = useRef<HTMLVideoElement>(null);
  const controle = useRef<AbortController | null>(null);
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [declarou, setDeclarou] = useState(false);
  const [etapa, setEtapa] = useState<Etapa>({ fase: "escolher" });
  const [falha, setFalha] = useState<string | null>(null);
  const [enviado, setEnviado] = useState<{ videoId: string; arquivo: File } | null>(null);
  const termos = useQuery({
    queryKey: ["termos"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/termos", { signal })),
  });
  const terceiros = termos.data?.find((termo) => termo.chave === "terceiros" && termo.publico === "titular");
  const tipoValido = arquivo !== null && ehTipoDeVideo(arquivo.type);
  const ocupado = etapa.fase === "medindo" || etapa.fase === "enviando";

  const enviar = async () => {
    const elemento = video.current;
    if (arquivo === null || !ehTipoDeVideo(arquivo.type) || terceiros === undefined || elemento === null) {
      return;
    }
    setFalha(null);
    const meu = new AbortController();
    controle.current = meu;
    const endereco = URL.createObjectURL(arquivo);
    try {
      setEtapa({ fase: "medindo", tempoMs: 0, duracaoMs: null });
      const medida = await medirVideo(await fonteDoVideo(elemento, endereco), {
        sinal: meu.signal,
        aoAndar: (tempoMs, duracaoMs) => {
          setEtapa({ fase: "medindo", tempoMs, duracaoMs });
        },
      });
      if (medida.fps === null) {
        setFalha(t("analise.video.indisponivel_fps"));
        setEtapa({ fase: "escolher" });
        return;
      }
      setEtapa({ fase: "enviando" });
      const videoId = await enviarVideo(cliente, dojoId, sessaoId, {
        arquivo,
        tipo: arquivo.type,
        largura: medida.largura,
        altura: medida.altura,
        fps: medida.fps,
        declaracao: terceiros.versao,
      });
      setEtapa({ fase: "enviado" });
      setEnviado({ videoId, arquivo });
      setArquivo(null);
      setDeclarou(false);
      await consultas.invalidateQueries({ queryKey: chaveSessao(dojoId, sessaoId) });
    } catch (erro) {
      setEtapa({ fase: "escolher" });
      if (!(erro instanceof Cancelado)) {
        setFalha(mensagemErro(t, erro));
      }
    } finally {
      URL.revokeObjectURL(endereco);
      controle.current = null;
    }
  };

  return (
    <fieldset className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm">
      <legend className="px-1 font-medium">{t("resultado.grade.adicionar")}</legend>
      <p className="text-texto-suave">{t("resultado.grade.adicionar_texto")}</p>
      <label htmlFor={idArquivo}>{t("analise.arquivo")}</label>
      <input
        id={idArquivo}
        type="file"
        accept="video/mp4,video/webm"
        disabled={ocupado}
        onChange={(evento) => {
          setArquivo(evento.currentTarget.files?.[0] ?? null);
          setEtapa({ fase: "escolher" });
          setFalha(null);
        }}
      />
      {arquivo !== null && !tipoValido && <p role="alert">{t("analise.video.indisponivel_tipo")}</p>}
      {termos.isPending ? (
        <Carregando />
      ) : termos.isError || terceiros === undefined ? (
        <FalhaAoCarregar erro={termos.error} tentar={() => void termos.refetch()} />
      ) : (
        <div className="flex flex-col gap-1">
          {terceiros.rascunho && <p className="text-texto-suave">{t("conta.consentimentos.rascunho")}</p>}
          <p className="font-medium">{terceiros.titulo}</p>
          <p className="whitespace-pre-line">{terceiros.texto}</p>
          <div className="flex items-center gap-2">
            <input
              id={idDeclaracao}
              type="checkbox"
              checked={declarou}
              disabled={ocupado}
              onChange={(evento) => {
                setDeclarou(evento.target.checked);
              }}
            />
            <label htmlFor={idDeclaracao}>{t("analise.video.declaro", { versao: terceiros.versao })}</label>
          </div>
        </div>
      )}
      {/* O vídeo é lido aqui, escondido, só para medir. */}
      <video ref={video} className="hidden" muted playsInline aria-hidden="true" />
      {etapa.fase === "medindo" && (
        <p role="status">
          {etapa.duracaoMs === null
            ? t("analise.andamento_sem_duracao", { tempo: decimal(etapa.tempoMs / 1000, 1) })
            : t("analise.andamento", {
                tempo: decimal(etapa.tempoMs / 1000, 1),
                duracao: decimal(etapa.duracaoMs / 1000, 1),
              })}
        </p>
      )}
      {etapa.fase === "enviando" && <p role="status">{t("analise.passos.video")}</p>}
      {etapa.fase === "enviado" && <p role="status">{t("resultado.grade.enviado")}</p>}
      {etapa.fase === "enviado" && enviado !== null && aoAnalisar !== null && (
        <div>
          <Botao
            type="button"
            variante="contorno"
            onClick={() => {
              aoAnalisar(enviado.videoId, enviado.arquivo);
              setEnviado(null);
            }}
          >
            {t("resultado.angulo.analisar_enviado")}
          </Botao>
        </div>
      )}
      {falha !== null && <p role="alert">{falha}</p>}
      <div className="flex flex-wrap gap-2">
        <Botao type="button" disabled={!tipoValido || !declarou || ocupado} onClick={() => void enviar()}>
          {t("resultado.grade.enviar")}
        </Botao>
        {etapa.fase === "medindo" && (
          <Botao type="button" variante="contorno" onClick={() => controle.current?.abort()}>
            {t("analise.cancelar")}
          </Botao>
        )}
      </div>
    </fieldset>
  );
}

/** A situação do ângulo na luta (F08-04b, #217; A2 e A3): análise vigente, Aka e Shiro, link e correção. */
function SituacaoDoAngulo({
  dojoId,
  vigente,
  atual,
  titular,
  podeAnalisar,
  aoAnalisar,
}: {
  dojoId: string;
  vigente: AnaliseDaSessao | undefined;
  /** A análise aberta na tela: a correção dela já aparece acima. */
  atual: string | null;
  titular: boolean;
  podeAnalisar: boolean;
  aoAnalisar: () => void;
}) {
  const { t } = useTranslation();
  if (vigente === undefined) {
    return (
      <div className="flex flex-col gap-1 text-xs">
        <p>{t("resultado.angulo.sem_analise")}</p>
        {titular && (
          <div>
            <Botao type="button" variante="contorno" disabled={!podeAnalisar} onClick={aoAnalisar}>
              {t("resultado.angulo.analisar_este")}
            </Botao>
          </div>
        )}
      </div>
    );
  }
  const lados = vigente.lados_invertidos
    ? t("resultado.angulo.lados_trocados")
    : t("resultado.angulo.lados_rastreamento");
  return (
    <div className="flex flex-col gap-1 text-xs">
      <p>{t("resultado.angulo.analisado", { lados })}</p>
      {vigente.id === atual ? (
        <p className="text-texto-suave">{t("resultado.angulo.esta")}</p>
      ) : (
        <>
          <Link className="underline" to={caminhoResultado(dojoId, vigente.id)}>
            {t("resultado.angulo.ver")}
          </Link>
          {titular && vigente.pose_id !== null && (
            <CorrigirLados dojoId={dojoId} analiseId={vigente.id} invertida={vigente.lados_invertidos} />
          )}
        </>
      )}
    </div>
  );
}

/**
 * Vídeos da sessão (F07-06c, #150; decisão EE11): até 4 lado a lado, sincronizados desde a F08-04a (#215), e outro
 * ângulo para o titular enquanto a sessão tiver menos de 4 vídeos (F08-03, #211 e #213). Na luta, cada vídeo mostra a
 * sua análise, e o titular analisa um ângulo por vez (F08-04b, #217) e pede a análise fundida (F08-05b, #221).
 */
export function VideosDaSessao({
  dojoId,
  sessaoId,
  titular,
  analiseAtual = null,
  pedidoTempo = null,
}: {
  dojoId: string;
  sessaoId: string;
  titular: boolean;
  analiseAtual?: string | null;
  pedidoTempo?: PedidoTempo | null;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const [analisando, setAnalisando] = useState<{ videoId: string; arquivo: File | null } | null>(null);
  const sessao = useQuery({
    queryKey: chaveSessao(dojoId, sessaoId),
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/sessoes/{sessao_id}", {
          params: { path: { dojo_id: dojoId, sessao_id: sessaoId } },
          signal,
        }),
      ),
  });
  const videos = sessao.data?.videos ?? [];
  const disponiveis = videos
    .filter((video) => video.situacao === "disponivel")
    .sort((a, b) => a.criado_em.localeCompare(b.criado_em));
  // O backend conta todos os vídeos que não expiraram (o descartado conta).
  const cheia = videos.filter((video) => video.situacao !== "expirado").length >= MAX_VIDEOS;
  const luta = sessao.data?.tipo === "luta";
  const vigentes = analisesVigentes(sessao.data?.analises ?? []);
  const emAnalise = analisando === null ? undefined : videos.find((video) => video.id === analisando.videoId);
  const numeroDe = (videoId: string) => disponiveis.findIndex((video) => video.id === videoId) + 1;
  return (
    <section className="flex flex-col gap-2" aria-labelledby="grade-titulo">
      <h3 id="grade-titulo" className="font-medium">
        {t("resultado.grade.titulo")}
      </h3>
      {sessao.isPending ? (
        <Carregando />
      ) : sessao.isError ? (
        <FalhaAoCarregar erro={sessao.error} tentar={() => void sessao.refetch()} />
      ) : disponiveis.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("resultado.grade.nenhum")}</p>
      ) : (
        <>
          <GradeSincronizada
            dojoId={dojoId}
            sessaoId={sessaoId}
            videos={disponiveis.slice(0, MAX_VIDEOS)}
            titular={titular}
            pedidoTempo={pedidoTempo}
            extra={
              luta
                ? (video) => (
                    <SituacaoDoAngulo
                      dojoId={dojoId}
                      vigente={vigentes.get(video.id)}
                      atual={analiseAtual}
                      titular={titular}
                      podeAnalisar={analisando === null}
                      aoAnalisar={() => {
                        setAnalisando({ videoId: video.id, arquivo: null });
                      }}
                    />
                  )
                : undefined
            }
          />
          <p className="text-xs text-texto-suave">{t("resultado.grade.sincronia")}</p>
          {luta && (
            <FusaoDaLuta
              dojoId={dojoId}
              sessaoId={sessaoId}
              titular={titular}
              atual={analiseAtual}
              analises={sessao.data.analises}
              videos={videos}
              vigentes={vigentes}
            />
          )}
          {disponiveis.length > MAX_VIDEOS && (
            <p className="text-sm">{t("resultado.grade.mais", { n: disponiveis.length - MAX_VIDEOS })}</p>
          )}
        </>
      )}
      {titular && luta && analisando !== null && emAnalise !== undefined && (
        <AnalisarAngulo
          key={analisando.videoId}
          dojoId={dojoId}
          sessaoId={sessaoId}
          videoId={emAnalise.id}
          numero={numeroDe(emAnalise.id)}
          sha256={emAnalise.sha256}
          arquivoInicial={analisando.arquivo}
          aoConcluir={() => {
            setAnalisando(null);
          }}
          aoFechar={() => {
            setAnalisando(null);
          }}
        />
      )}
      {titular &&
        sessao.isSuccess &&
        (cheia ? (
          <p className="text-sm text-texto-suave">{t("resultado.grade.cheia")}</p>
        ) : (
          <AdicionarAngulo
            dojoId={dojoId}
            sessaoId={sessaoId}
            aoAnalisar={
              luta
                ? (videoId, arquivo) => {
                    setAnalisando({ videoId, arquivo });
                  }
                : null
            }
          />
        ))}
    </section>
  );
}
