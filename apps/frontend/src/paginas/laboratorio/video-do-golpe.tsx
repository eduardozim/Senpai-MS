import { Botao, cn } from "@senpai/ui";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { useTranslation } from "react-i18next";

import { indiceMaisProximo } from "../../analise/keypoints";
import { Alerta } from "../../componentes/campo";
import { mensagemErro } from "../../erros";
import { relogio, type Golpe, type LabExtracao } from "../../laboratorio";
import { Caixas } from "./caixas";
import { useQuadros } from "./use-quadros";

/** O trecho que se repete, antes e depois do impacto (LU1). */
const EM_VOLTA_MS = 2000;
/** Quanto o vídeo para no quadro do impacto (LU3), em qualquer velocidade. */
const PAUSA_MS = 1000;
/** A marcação fica acesa até esta distância do impacto, como no legado. */
const DESTAQUE_MS = 200;
/** O raio do círculo quando o tronco do oponente não foi visto, em fração da altura. */
const RAIO_SEM_TRONCO = 0.025;
/**
 * Ao lado da decisão (LV3, #330), a altura do vídeo é o que sobra da janela: fora os 21 rem do cabeçalho, do progresso,
 * da linha do tempo e dos botões. A largura segue a proporção, para as marcações continuarem em cima do vídeo.
 */
const LARGURA_AO_LADO = "@3xl:mx-auto @3xl:w-[min(100%,calc(var(--proporcao)*max(12rem,100dvh-21rem)))]";
/** Velocidades do vídeo (LS3), da normal à mais lenta. */
export const VELOCIDADES = [1, 0.5, 0.25] as const;
export type Velocidade = (typeof VELOCIDADES)[number];

/**
 * O golpe a revisar (F09 entrega 3, 3b-1, #322 e #324): o trecho toca da pasta (LO10) e se repete sozinho, com a caixa
 * só em quem teria golpeado. No impacto, para por um instante, com o nome do golpe e o local estimado (LU2 a LU4). Use uma `key` por golpe: o trecho e as posições são dele.
 */
export function VideoDoGolpe({
  arquivo,
  extracao,
  golpe,
  nome,
  tecnica,
  velocidade,
  parado,
  aoMudarVelocidade,
}: {
  arquivo: File;
  extracao: LabExtracao;
  golpe: Golpe;
  /** De quem teria golpeado. */
  nome: string;
  /** O que o sistema detectou: a técnica, ou só "Golpe". */
  tecnica: string;
  velocidade: Velocidade;
  /** A página mostra outra coisa: o trecho não fica tocando escondido. */
  parado: boolean;
  aoMudarVelocidade: (velocidade: Velocidade) => void;
}) {
  const { t, i18n } = useTranslation();
  const video = useRef<HTMLVideoElement>(null);
  const deMs = Math.max(golpe.impacto_ms - EM_VOLTA_MS, extracao.inicio_ms ?? 0);
  const ateMs = Math.min(golpe.impacto_ms + EM_VOLTA_MS, extracao.fim_ms ?? Infinity);
  const [tempoMs, setTempoMs] = useState(deMs);
  const [querTocar, setQuerTocar] = useState(true);
  const [ilegivel, setIlegivel] = useState(false);
  const [proporcao, setProporcao] = useState(16 / 9);
  const quadros = useQuadros(extracao.id, tempoMs);
  const tocando = querTocar && !parado && !ilegivel;
  const lista = quadros.data?.quadros ?? [];
  const posicao = indiceMaisProximo(
    lista.map((q) => ({ timestamp_ms: q.ms })),
    tempoMs,
  );
  const quadro = lista.at(posicao);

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

  useEffect(() => {
    if (video.current !== null) {
      video.current.playbackRate = velocidade;
    }
  }, [velocidade]);

  const irPara = (ms: number) => {
    setTempoMs(ms);
    if (video.current !== null) {
      // Um milésimo a mais: o navegador arredonda para baixo e mostraria o quadro anterior.
      video.current.currentTime = (ms + 1) / 1000;
    }
  };

  // O trecho recomeça sozinho no fim; o vídeo pode acabar antes dele.
  useEffect(() => {
    const elemento = video.current;
    if (!tocando || elemento === null) {
      return;
    }
    elemento.play().catch((falha: unknown) => {
      // Trocar de arquivo ou parar também interrompe o pedido; só a recusa do navegador deixa o trecho parado.
      if (falha instanceof DOMException && falha.name === "NotAllowedError") {
        setQuerTocar(false);
      }
    });
    let pedido = 0;
    let pausa: ReturnType<typeof setTimeout> | undefined;
    // Quem volta a tocar do impacto em diante já viu a pausa desta volta.
    let pausou = elemento.currentTime * 1000 >= golpe.impacto_ms;
    const passo = () => {
      pedido = requestAnimationFrame(passo);
      if (pausa !== undefined) {
        return;
      }
      const ms = elemento.currentTime * 1000;
      if (!pausou && ms >= golpe.impacto_ms) {
        pausou = true;
        elemento.pause();
        // O quadro exato: entre duas leituras, o vídeo pode ter passado um pouco.
        elemento.currentTime = (golpe.impacto_ms + 1) / 1000;
        setTempoMs(golpe.impacto_ms);
        pausa = setTimeout(() => {
          pausa = undefined;
          void elemento.play().catch(() => undefined);
        }, PAUSA_MS);
        return;
      }
      if (ms >= ateMs || elemento.ended) {
        elemento.currentTime = (deMs + 1) / 1000;
        pausou = false;
        if (elemento.ended) {
          void elemento.play().catch(() => undefined);
        }
      }
      setTempoMs(Math.max(ms, deMs));
    };
    pedido = requestAnimationFrame(passo);
    return () => {
      cancelAnimationFrame(pedido);
      clearTimeout(pausa);
      elemento.pause();
    };
  }, [tocando, deMs, ateMs, golpe.impacto_ms]);

  const passar = (direcao: -1 | 1) => {
    setQuerTocar(false);
    const alvo = lista.at(Math.max(0, posicao + direcao))?.ms ?? tempoMs + (direcao * 1000) / 30;
    irPara(Math.min(Math.max(alvo, deMs), ateMs));
  };
  const donos = [0, 1].map((i) => (i === golpe.lutador - 1 ? (quadro?.lutadores.at(i) ?? undefined) : undefined));

  const faltaMs = golpe.impacto_ms - tempoMs;
  const noImpacto = Math.abs(faltaMs) <= DESTAQUE_MS;
  const alvo = quadros.data?.alvos.find(({ sugestao_id }) => sugestao_id === golpe.sugestao_id);
  const segundos = new Intl.NumberFormat(i18n.language, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

  return (
    <div className="flex flex-col gap-3">
      <p className="text-base font-bold">
        {t(golpe.lado === null ? "laboratorio.curadoria.detectado_numero" : "laboratorio.curadoria.detectado", {
          tecnica,
          quem: golpe.lado === null ? golpe.lutador : nome,
          tempo: relogio(golpe.impacto_ms),
        })}
      </p>
      {ilegivel && <Alerta>{t("laboratorio.lutadores.ilegivel")}</Alerta>}
      {quadros.isError && <Alerta>{mensagemErro(t, quadros.error)}</Alerta>}
      <div
        style={{ "--proporcao": proporcao } as CSSProperties}
        className={cn("relative w-full overflow-hidden rounded-md bg-video", LARGURA_AO_LADO)}
      >
        <video
          ref={video}
          muted
          playsInline
          preload="auto"
          aria-label={t("laboratorio.curadoria.video", { tempo: relogio(golpe.impacto_ms) })}
          className="block w-full"
          onLoadedMetadata={(evento) => {
            evento.currentTarget.currentTime = (tempoMs + 1) / 1000;
            evento.currentTarget.playbackRate = velocidade;
            const { videoWidth, videoHeight } = evento.currentTarget;
            if (videoWidth > 0 && videoHeight > 0) {
              setProporcao(videoWidth / videoHeight);
            }
          }}
          onError={() => {
            setIlegivel(true);
          }}
        />
        {quadro !== undefined && (
          <Caixas
            pessoas={quadro.pessoas}
            donos={donos}
            nomes={[nome, nome]}
            comLado={golpe.lado !== null}
            aoEscolher={undefined}
          />
        )}
        {noImpacto ? (
          <div
            aria-hidden="true"
            data-testid="impacto"
            className="pointer-events-none absolute inset-0 flex items-end justify-center border-4 border-erro pb-1 sm:border-8 sm:pb-2"
          >
            <span className="rounded-sm bg-video px-2 text-base font-bold text-video-texto uppercase sm:px-3 sm:py-1 sm:text-3xl">
              {tecnica}
            </span>
          </div>
        ) : (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute top-2 left-2 rounded-sm bg-video px-2 py-1 text-xs font-bold text-video-texto tabular-nums"
          >
            {t(faltaMs > 0 ? "laboratorio.curadoria.antes_do_impacto" : "laboratorio.curadoria.depois_do_impacto", {
              segundos: segundos.format(Math.abs(faltaMs) / 1000),
            })}
          </span>
        )}
        {noImpacto && alvo !== undefined && (
          <div
            aria-hidden="true"
            data-testid="alvo"
            style={{
              left: `${String(alvo.x * 100)}%`,
              top: `${String(alvo.y * 100)}%`,
              height: `${String((alvo.raio ?? RAIO_SEM_TRONCO) * 200)}%`,
            }}
            className="pointer-events-none absolute aspect-square min-h-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-4 border-erro ring-2 ring-video"
          />
        )}
      </div>
      <div className="relative pb-5 text-xs text-texto-suave">
        <input
          type="range"
          min={Math.floor(deMs)}
          max={Math.ceil(ateMs)}
          step={1}
          value={Math.min(tempoMs, ateMs)}
          aria-label={t("laboratorio.curadoria.linha")}
          aria-valuetext={t(
            noImpacto
              ? "laboratorio.curadoria.impacto"
              : faltaMs > 0
                ? "laboratorio.curadoria.antes_do_impacto"
                : "laboratorio.curadoria.depois_do_impacto",
            { segundos: segundos.format(Math.abs(faltaMs) / 1000) },
          )}
          onChange={(evento) => {
            setQuerTocar(false);
            irPara(Number(evento.currentTarget.value));
          }}
          className="block h-4 w-full"
        />
        {/* O botão da linha tem 1 rem: o centro dele anda de 0,5 rem a 0,5 rem do fim. */}
        <span
          aria-hidden="true"
          style={{ left: `calc(0.5rem + (100% - 1rem) * ${String((golpe.impacto_ms - deMs) / (ateMs - deMs))})` }}
          className="pointer-events-none absolute top-0 flex -translate-x-1/2 flex-col items-center"
        >
          <span className="h-5 w-1 rounded-full bg-erro" />
          {t("laboratorio.curadoria.impacto")}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          onClick={() => {
            passar(-1);
          }}
        >
          {t("laboratorio.lutadores.quadro_anterior")}
        </Botao>
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          onClick={() => {
            setQuerTocar(!querTocar);
          }}
        >
          {t(querTocar ? "laboratorio.lutadores.parar" : "laboratorio.lutadores.tocar")}
        </Botao>
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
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
          onClick={() => {
            setQuerTocar(false);
            irPara(golpe.impacto_ms);
          }}
        >
          {t("laboratorio.curadoria.ir_ao_impacto")}
        </Botao>
        <div
          role="group"
          aria-label={t("laboratorio.curadoria.velocidade")}
          className="flex flex-wrap gap-2 sm:ml-auto"
        >
          {VELOCIDADES.map((opcao) => (
            <Botao
              key={opcao}
              type="button"
              variante={opcao === velocidade ? "primaria" : "contorno"}
              tamanho="pequeno"
              aria-pressed={opcao === velocidade}
              onClick={() => {
                aoMudarVelocidade(opcao);
              }}
            >
              {t(`laboratorio.curadoria.velocidades.${opcao === 1 ? "normal" : opcao === 0.5 ? "meia" : "quarto"}`)}
            </Botao>
          ))}
        </div>
      </div>
      <p className="max-w-prose text-xs text-texto-suave">{t("laboratorio.curadoria.sobre_o_circulo")}</p>
    </div>
  );
}
