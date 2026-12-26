import type { PoseFrameV1 } from "@senpai/browser-engine";
import { Botao, cn, Estado, OVERLAY } from "@senpai/ui";
import { useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState, type Ref } from "react";
import { useTranslation } from "react-i18next";

import type { Interrupcao, Marcador } from "../../analise/documento";
import {
  CONFIANCA_BAIXA,
  indiceMaisProximo,
  ligacoesVisiveis,
  pontosVisiveis,
  temBaixaConfianca,
} from "../../analise/keypoints";
import { useNumeros } from "../../numeros";

/** Origem da imagem do player (decisão EE5). Sem vídeo, o esqueleto aparece sobre um fundo neutro. */
export type Imagem = { tipo: "video"; url: string } | { tipo: "esqueleto" };

export interface ControlePlayer {
  /** Leva o player ao instante, em milissegundos, e pausa. */
  irPara(tempoMs: number): void;
}

export interface PropsPlayer {
  imagem: Imagem;
  /** `null` quando os keypoints não estão disponíveis: o vídeo toca sem o desenho. */
  quadros: readonly PoseFrameV1[] | null;
  largura: number;
  altura: number;
  /** Duração da linha do tempo, em milissegundos (o último quadro analisado). */
  duracaoMs: number;
  marcadores: readonly Marcador[];
  /** Trechos sem nenhum quadro da câmera (#252): nada é desenhado neles. */
  interrupcoes?: readonly Interrupcao[] | undefined;
  /** O vídeo não abriu (URL vencida, arquivo ilegível). */
  aoFalharVideo?: (tempoMs: number) => void;
  /** Metadados do vídeo carregado, para conferir o arquivo local. */
  aoCarregarVideo?: (video: { largura: number; altura: number; duracaoMs: number }) => void;
  /** Instante em que o vídeo deve começar (depois de renovar a URL). */
  inicioMs?: number;
  ref?: Ref<ControlePlayer>;
}

/** Diferença de duração acima da qual o vídeo terminou antes da luta, e não só arredondou diferente. */
const TOLERANCIA_FIM_MS = 1000;
/** Um instante além do fim de qualquer vídeo: o navegador vai até o fim e, com isso, mede a duração (#228). */
const ALEM_DO_FIM_S = 1e6;

/**
 * Pixels do canvas por pixel da tela. O canvas tem o tamanho do vídeo (1920 px, por exemplo) e aparece no tamanho
 * do player; sem essa escala, uma linha de 2,5 px no canvas fica com cerca de 1 px na tela.
 */
export function escalaDoCanvas(larguraCanvas: number, larguraNaTela: number): number {
  return larguraCanvas > 0 && larguraNaTela > 0 ? larguraCanvas / larguraNaTela : 1;
}

/**
 * Desenha os esqueletos do quadro (COCO 17) no estilo do overlay (ADR 0015): Bambu Shinai com contorno escuro, para
 * aparecer sobre qualquer fundo, com as espessuras medidas na tela. O trecho com um ponto de baixa confiança sai
 * tracejado (`OVERLAY.tracejado`, também medido na tela; #187, decisão 10).
 */
function desenhar(
  contexto: CanvasRenderingContext2D,
  quadro: PoseFrameV1 | undefined,
  largura: number,
  altura: number,
  escala: number,
) {
  contexto.clearRect(0, 0, largura, altura);
  if (quadro === undefined) {
    return;
  }
  for (const pontos of pontosVisiveis(quadro)) {
    for (const [cor, espessuraNaTela] of [
      [OVERLAY.contorno, OVERLAY.espessuraContorno],
      [OVERLAY.linha, OVERLAY.espessuraLinha],
    ] as const) {
      const espessura = espessuraNaTela * escala;
      contexto.strokeStyle = cor;
      contexto.fillStyle = cor;
      contexto.lineWidth = espessura;
      for (const { de, para, baixa } of ligacoesVisiveis(pontos)) {
        contexto.setLineDash(baixa ? OVERLAY.tracejado.map((medida) => medida * escala) : []);
        contexto.beginPath();
        contexto.moveTo(de.x * largura, de.y * altura);
        contexto.lineTo(para.x * largura, para.y * altura);
        contexto.stroke();
      }
      contexto.setLineDash([]);
      for (const p of pontos.values()) {
        contexto.beginPath();
        contexto.arc(p.x * largura, p.y * altura, espessura, 0, 2 * Math.PI);
        contexto.fill();
      }
    }
  }
}

/**
 * Player do resultado (F07-06b, #150; decisões EE5 a EE7): vídeo (ou fundo neutro) com o esqueleto do quadro de
 * `timestamp_ms` mais próximo, linha do tempo clicável com os golpes e avanço quadro a quadro pelos tempos dos
 * keypoints (botões e as setas do teclado; espaço toca e pausa).
 *
 * O vídeo pode acabar antes da luta: o da câmera que caiu termina na primeira queda (#253; RC8). Dali em diante o
 * player segue com o próprio relógio, só com o esqueleto sobre o fundo neutro, e volta ao vídeo ao recuar (#260).
 */
export function Player({
  imagem,
  quadros,
  largura,
  altura,
  duracaoMs,
  marcadores,
  interrupcoes,
  aoFalharVideo,
  aoCarregarVideo,
  inicioMs = 0,
  ref,
}: PropsPlayer) {
  const { t, i18n } = useTranslation();
  const { decimal } = useNumeros();
  const segundos = (ms: number) => decimal(ms / 1000, 2);
  const video = useRef<HTMLVideoElement>(null);
  const tela = useRef<HTMLCanvasElement>(null);
  const [tempoMs, setTempoEstado] = useState(inicioMs);
  const [tocando, setTocando] = useState(false);
  const [escala, setEscala] = useState(1);
  // O instante também fica num ref, para o relógio e os atalhos lerem o valor atual fora da renderização.
  const tempoAtual = useRef(inicioMs);
  const setTempoMs = useCallback((valor: number) => {
    tempoAtual.current = valor;
    setTempoEstado(valor);
  }, []);

  const temVideo = imagem.tipo === "video";
  // Fim do vídeo, só quando ele acaba antes da luta; `null` com o vídeo completo ou ainda sem a duração.
  const [fimVideoMs, setFimVideoEstado] = useState<number | null>(null);
  const fimVideo = useRef<number | null>(null);
  const medindo = useRef(false);
  const terminaEm = useCallback(
    (ms: number) => {
      const curto = duracaoMs - ms > TOLERANCIA_FIM_MS ? ms : null;
      fimVideo.current = curto;
      setFimVideoEstado(curto);
      return curto !== null;
    },
    [duracaoMs],
  );
  /** Já passou do fim do vídeo neste instante? */
  const alemDoVideo = (ms: number) => fimVideo.current !== null && ms >= fimVideo.current;

  const irPara = useCallback(
    (alvo: number) => {
      const limitado = Math.max(0, Math.min(alvo, duracaoMs));
      setTempoMs(limitado);
      setTocando(false);
      const elemento = video.current;
      if (elemento !== null) {
        elemento.pause();
        if (!alemDoVideo(limitado)) {
          elemento.currentTime = limitado / 1000;
        }
      }
    },
    [duracaoMs, setTempoMs],
  );

  useImperativeHandle(ref, () => ({ irPara }), [irPara]);

  // Escala entre o canvas e a tela, medida de novo quando o player muda de tamanho.
  useEffect(() => {
    const elemento = tela.current;
    if (elemento === null) {
      return;
    }
    const medir = () => {
      setEscala(escalaDoCanvas(largura, elemento.clientWidth));
    };
    medir();
    if (typeof ResizeObserver === "undefined") {
      return;
    }
    const observador = new ResizeObserver(medir);
    observador.observe(elemento);
    return () => {
      observador.disconnect();
    };
  }, [largura]);

  // Numa interrupção não há quadro nenhum: o mais próximo deixaria a pessoa parada na tela.
  const semImagem = (interrupcoes ?? []).some((i) => tempoMs > i.start_ms && tempoMs < i.end_ms);

  // Desenho do quadro mais próximo do instante atual.
  useEffect(() => {
    const contexto = tela.current?.getContext("2d") ?? null;
    if (contexto === null || quadros === null) {
      return;
    }
    const quadro = semImagem ? undefined : quadros[indiceMaisProximo(quadros, tempoMs)];
    desenhar(contexto, quadro, largura, altura, escala);
  }, [quadros, tempoMs, semImagem, largura, altura, escala]);

  // Relógio enquanto toca: com vídeo, segue o vídeo; sem vídeo, ou depois do fim dele, avança pelo tempo real.
  useEffect(() => {
    if (!tocando) {
      return;
    }
    let pedido = 0;
    let anterior = performance.now();
    const passo = (agora: number) => {
      const elemento = video.current;
      if (elemento !== null && !alemDoVideo(tempoAtual.current)) {
        setTempoMs(elemento.currentTime * 1000);
      } else {
        const proximo = tempoAtual.current + (agora - anterior);
        if (proximo >= duracaoMs) {
          setTempoMs(duracaoMs);
          setTocando(false);
          return;
        }
        setTempoMs(proximo);
      }
      anterior = agora;
      pedido = requestAnimationFrame(passo);
    };
    pedido = requestAnimationFrame(passo);
    return () => {
      cancelAnimationFrame(pedido);
    };
  }, [tocando, duracaoMs, setTempoMs]);

  const alternar = () => {
    const elemento = video.current;
    if (tocando) {
      elemento?.pause();
      setTocando(false);
      return;
    }
    if (tempoAtual.current >= duracaoMs && (elemento === null || fimVideo.current !== null)) {
      irPara(0);
    }
    if (elemento === null || alemDoVideo(tempoAtual.current)) {
      setTocando(true);
      return;
    }
    elemento.play().then(
      () => {
        setTocando(true);
      },
      () => {
        setTocando(false);
      },
    );
  };

  /** Quadro anterior ou seguinte pelos tempos dos keypoints; sem keypoints, um passo de 1/30 s. */
  const passoQuadro = (direcao: -1 | 1) => {
    const atual = tempoAtual.current;
    if (quadros === null || quadros.length === 0) {
      irPara(atual + direcao * (1000 / 30));
      return;
    }
    const indice = indiceMaisProximo(quadros, atual);
    const proximo = quadros[Math.max(0, Math.min(quadros.length - 1, indice + direcao))];
    irPara(proximo.timestamp_ms);
  };

  const indice = quadros === null ? -1 : indiceMaisProximo(quadros, tempoMs);
  const baixaConfianca = useMemo(
    () => !semImagem && temBaixaConfianca(quadros?.[indice]),
    [quadros, indice, semImagem],
  );
  const mostraVideo = temVideo && !(fimVideoMs !== null && tempoMs >= fimVideoMs);

  return (
    <div
      className="flex flex-col gap-2"
      // Atalhos do player: setas passam quadro a quadro, espaço toca e pausa.
      onKeyDown={(evento) => {
        if (evento.target instanceof HTMLInputElement && evento.target.type !== "range") {
          return;
        }
        if (evento.key === "ArrowLeft" || evento.key === "ArrowRight") {
          evento.preventDefault();
          passoQuadro(evento.key === "ArrowLeft" ? -1 : 1);
        } else if (evento.key === " " && !(evento.target instanceof HTMLButtonElement)) {
          evento.preventDefault();
          alternar();
        }
      }}
    >
      <div
        className="relative w-full overflow-hidden rounded-md border border-borda bg-video"
        style={{ aspectRatio: `${String(largura)} / ${String(altura)}` }}
        tabIndex={0}
        role="group"
        aria-label={t("resultado.player.rotulo")}
      >
        {temVideo && (
          <video
            ref={video}
            src={imagem.url}
            className={cn("absolute inset-0 size-full", !mostraVideo && "invisible")}
            playsInline
            muted
            preload="auto"
            aria-label={t("resultado.player.video")}
            onLoadedMetadata={(evento) => {
              const elemento = evento.currentTarget;
              if (elemento.duration === Infinity) {
                // O WebM gravado pelo navegador não traz a duração: vai ao fim para medi-la e volta (#228).
                medindo.current = true;
                elemento.currentTime = ALEM_DO_FIM_S;
              } else {
                terminaEm(elemento.duration * 1000);
                if (inicioMs > 0 && !alemDoVideo(inicioMs)) {
                  elemento.currentTime = inicioMs / 1000;
                }
              }
              aoCarregarVideo?.({
                largura: elemento.videoWidth,
                altura: elemento.videoHeight,
                duracaoMs: elemento.duration * 1000,
              });
            }}
            onDurationChange={(evento) => {
              const elemento = evento.currentTarget;
              if (medindo.current && Number.isFinite(elemento.duration)) {
                medindo.current = false;
                terminaEm(elemento.duration * 1000);
                elemento.currentTime = alemDoVideo(tempoAtual.current) ? 0 : tempoAtual.current / 1000;
              }
            }}
            onSeeked={(evento) => {
              // Depois do fim do vídeo, o instante é o do relógio do player.
              if (!medindo.current && !alemDoVideo(tempoAtual.current)) {
                setTempoMs(evento.currentTarget.currentTime * 1000);
              }
            }}
            onEnded={(evento) => {
              if (medindo.current || alemDoVideo(tempoAtual.current)) {
                return;
              }
              const fim = evento.currentTarget.currentTime * 1000;
              if (terminaEm(fim)) {
                setTempoMs(fim); // o relógio do player continua daqui
              } else {
                setTocando(false);
              }
            }}
            onError={() => {
              setTocando(false);
              aoFalharVideo?.(tempoAtual.current);
            }}
          />
        )}
        <canvas
          ref={tela}
          width={largura}
          height={altura}
          className="pointer-events-none absolute inset-0 size-full"
          aria-hidden="true"
        />
        {/* Sobre o vídeo, que é sempre escuro: a classe .dark dá ao estado de atenção o tom do tema escuro. */}
        {baixaConfianca && (
          <p className="dark absolute top-2 left-2 rounded-full bg-video/85 px-3 py-1 text-xs">
            <Estado tipo="atencao">{t("resultado.player.baixa_confianca")}</Estado>
          </p>
        )}
        {temVideo && !mostraVideo && (
          <p role="note" className="absolute inset-x-0 bottom-0 bg-video/80 p-2 text-center text-sm text-video-texto">
            {t("resultado.player.video_terminou")}
          </p>
        )}
        {semImagem && !mostraVideo && (
          <p className="absolute inset-0 flex items-center justify-center text-base font-medium text-video-texto">
            {t("resultado.player.sem_imagem")}
          </p>
        )}
        {quadros === null && (
          <p className="absolute right-2 bottom-2 rounded bg-video/80 px-2 py-1 text-xs text-video-texto">
            {t("resultado.player.sem_keypoints")}
          </p>
        )}
      </div>

      <div className="relative h-6" aria-hidden="true">
        {marcadores.map((marcador) => (
          <span
            key={`${marcador.tipo}-${String(marcador.indice)}-${String(marcador.tempoMs)}`}
            className={cn(
              "absolute top-1 h-4 w-1.5 -translate-x-1/2 rounded-sm border",
              marcador.lado === "AKA" && "border-aka bg-aka",
              marcador.lado === "SHIRO" && "border-texto bg-superficie",
              marcador.lado === null && "border-secundaria bg-secundaria",
              marcador.tipo === "indeterminado" && "opacity-50",
            )}
            style={{ left: `${String(duracaoMs > 0 ? (marcador.tempoMs / duracaoMs) * 100 : 0)}%` }}
          />
        ))}
      </div>
      <input
        type="range"
        min={0}
        max={duracaoMs}
        step="any"
        value={tempoMs}
        aria-label={t("resultado.player.linha_do_tempo")}
        aria-valuetext={t("resultado.player.instante", { tempo: segundos(tempoMs), duracao: segundos(duracaoMs) })}
        onChange={(evento) => {
          irPara(Number(evento.currentTarget.value));
        }}
        className="w-full"
      />

      <div className="flex flex-wrap items-center gap-2">
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          onClick={() => {
            passoQuadro(-1);
          }}
        >
          {t("resultado.player.anterior")}
        </Botao>
        <Botao type="button" tamanho="pequeno" onClick={alternar}>
          {tocando ? t("resultado.player.pausar") : t("resultado.player.tocar")}
        </Botao>
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          onClick={() => {
            passoQuadro(1);
          }}
        >
          {t("resultado.player.seguinte")}
        </Botao>
        <span className="text-sm tabular-nums" aria-live="off">
          {t("resultado.player.instante", { tempo: segundos(tempoMs), duracao: segundos(duracaoMs) })}
          {quadros !== null &&
            indice >= 0 &&
            !semImagem &&
            ` · ${t("resultado.player.quadro", { n: indice + 1, total: quadros.length })}`}
        </span>
      </div>
      <p className="text-xs text-texto-suave">{t("resultado.player.atalhos")}</p>
      {quadros !== null && (
        <p className="flex items-center gap-2 text-xs text-texto-suave">
          <svg viewBox="0 0 24 6" aria-hidden="true" className="h-1.5 w-6 shrink-0">
            <line
              x1="0"
              y1="3"
              x2="24"
              y2="3"
              stroke="currentColor"
              strokeWidth="2"
              strokeDasharray={OVERLAY.tracejado.join(" ")}
            />
          </svg>
          {t("resultado.player.legenda_tracejado", {
            limiar: new Intl.NumberFormat(i18n.language, { style: "percent" }).format(CONFIANCA_BAIXA),
          })}
        </p>
      )}
    </div>
  );
}
