import { Botao } from "@senpai/ui";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { indiceMaisProximo } from "../../analise/keypoints";
import { Alerta } from "../../componentes/campo";
import { mensagemErro } from "../../erros";
import { relogio, type Golpe, type LabExtracao } from "../../laboratorio";
import { Caixas } from "./caixas";
import { useQuadros } from "./use-quadros";

/** O trecho que se repete: de 2 s antes a 1 s depois do impacto (LS3). */
const ANTES_MS = 2000;
const DEPOIS_MS = 1000;
/** Velocidades do vídeo (LS3), da normal à mais lenta. */
export const VELOCIDADES = [1, 0.5, 0.25] as const;
export type Velocidade = (typeof VELOCIDADES)[number];

/**
 * O golpe a revisar (F09 entrega 3, 3b-1, #322): o trecho toca da pasta (LO10) e se repete sozinho, com a caixa só em
 * quem teria golpeado. Use uma `key` por golpe: o trecho e as posições são dele.
 */
export function VideoDoGolpe({
  arquivo,
  extracao,
  golpe,
  nome,
  velocidade,
  parado,
  aoMudarVelocidade,
}: {
  arquivo: File;
  extracao: LabExtracao;
  golpe: Golpe;
  /** De quem teria golpeado. */
  nome: string;
  velocidade: Velocidade;
  /** A página mostra outra coisa: o trecho não fica tocando escondido. */
  parado: boolean;
  aoMudarVelocidade: (velocidade: Velocidade) => void;
}) {
  const { t } = useTranslation();
  const video = useRef<HTMLVideoElement>(null);
  const deMs = Math.max(golpe.impacto_ms - ANTES_MS, extracao.inicio_ms ?? 0);
  const ateMs = Math.min(golpe.impacto_ms + DEPOIS_MS, extracao.fim_ms ?? Infinity);
  const [tempoMs, setTempoMs] = useState(deMs);
  const [querTocar, setQuerTocar] = useState(true);
  const [ilegivel, setIlegivel] = useState(false);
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
    const passo = () => {
      const ms = elemento.currentTime * 1000;
      if (ms >= ateMs || elemento.ended) {
        elemento.currentTime = (deMs + 1) / 1000;
        if (elemento.ended) {
          void elemento.play().catch(() => undefined);
        }
      }
      setTempoMs(Math.max(ms, deMs));
      pedido = requestAnimationFrame(passo);
    };
    pedido = requestAnimationFrame(passo);
    return () => {
      cancelAnimationFrame(pedido);
      elemento.pause();
    };
  }, [tocando, deMs, ateMs]);

  const passar = (direcao: -1 | 1) => {
    setQuerTocar(false);
    const alvo = lista.at(Math.max(0, posicao + direcao))?.ms ?? tempoMs + (direcao * 1000) / 30;
    irPara(Math.min(Math.max(alvo, deMs), ateMs));
  };
  const donos = [0, 1].map((i) => (i === golpe.lutador - 1 ? (quadro?.lutadores.at(i) ?? undefined) : undefined));

  return (
    <div className="flex flex-col gap-3">
      {ilegivel && <Alerta>{t("laboratorio.lutadores.ilegivel")}</Alerta>}
      {quadros.isError && <Alerta>{mensagemErro(t, quadros.error)}</Alerta>}
      <div className="relative w-full overflow-hidden rounded-md bg-video">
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
    </div>
  );
}
