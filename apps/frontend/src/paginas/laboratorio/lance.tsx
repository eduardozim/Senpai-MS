import { Botao, cn } from "@senpai/ui";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { useTranslation } from "react-i18next";

import { indiceMaisProximo } from "../../analise/keypoints";
import { Alerta } from "../../componentes/campo";
import { mensagemErro } from "../../erros";
import { type LabExtracao, type Lance, type Lutador, type Marca, type NovoGolpe } from "../../laboratorio";
import { Caixas } from "./caixas";
import { Perguntas, useDizer, type Escolha } from "./perguntas";
import { useArquivo } from "./use-arquivo";
import { useQuadros } from "./use-quadros";
import { LARGURA_AO_LADO, Velocidades, type Velocidade } from "./velocidades";

/** O que se vê antes do primeiro golpe sugerido e depois do último (LU1). */
const EM_VOLTA_MS = 2000;
/** Quanto o vídeo para em cada golpe sugerido (LU3), em qualquer velocidade. */
const PAUSA_MS = 1000;
/** Sugestões a até esta distância uma da outra têm uma pausa só. */
const MESMA_PAUSA_MS = 500;
/** A marcação fica acesa até esta distância do instante sugerido, como no legado. */
const DESTAQUE_MS = 200;

/**
 * Um lance a revisar (#334; LX2, LX5 e LX6): o trecho toca da pasta (LO10) e se repete sozinho, com os dois lutadores. Em
 * cada golpe sugerido, para por um instante, sem dizer a técnica, que as regras erram demais (LW8). À direita, a decisão.
 * Use uma `key` por lance: o trecho, as posições e os golpes ainda não salvos são dele.
 */
export function LanceAberto({
  arquivo,
  extracao,
  lance,
  velocidade,
  parado,
  enviando,
  reaberto,
  aoMudarVelocidade,
  aoResponder,
  aoCorrigir,
  aoApagar,
  aoVoltar,
}: {
  arquivo: File;
  extracao: LabExtracao;
  lance: Lance;
  velocidade: Velocidade;
  /** A página mostra outra coisa: o trecho não fica tocando escondido. */
  parado: boolean;
  enviando: boolean;
  /** Um lance já respondido, que a pessoa quis rever. */
  reaberto: boolean;
  aoMudarVelocidade: (velocidade: Velocidade) => void;
  aoResponder: (golpes: NovoGolpe[], resto: "nao-golpe" | "descartar") => void;
  /** Devolve se deu certo. */
  aoCorrigir: (marca: Marca, golpe: NovoGolpe) => Promise<boolean>;
  aoApagar: (marca: Marca) => Promise<boolean>;
  aoVoltar: (() => void) | undefined;
}) {
  const { t } = useTranslation();
  const dizer = useDizer();
  const video = useRef<HTMLVideoElement>(null);
  const impactos = lance.sugestoes.map(({ impacto_ms }) => impacto_ms);
  const primeiro = impactos.at(0) ?? 0;
  const deMs = Math.max(primeiro - EM_VOLTA_MS, extracao.inicio_ms ?? 0);
  const ateMs = Math.min((impactos.at(-1) ?? primeiro) + EM_VOLTA_MS, extracao.fim_ms ?? Infinity);
  const [paradas] = useState(() =>
    impactos.reduce<number[]>(
      (antes, ms) => (ms - (antes.at(-1) ?? -Infinity) > MESMA_PAUSA_MS ? [...antes, ms] : antes),
      [],
    ),
  );
  const [tempoMs, setTempoMs] = useState(deMs);
  const [querTocar, setQuerTocar] = useState(true);
  const [ilegivel, setIlegivel] = useState(false);
  const [proporcao, setProporcao] = useState(16 / 9);
  /** O golpe que está sendo dito; com `marca`, o que está sendo corrigido. */
  const [aberto, setAberto] = useState<{ marca: Marca | undefined }>();
  const [novos, setNovos] = useState<NovoGolpe[]>([]);
  const quadros = useQuadros(extracao.id, tempoMs);
  const tocando = querTocar && !parado && !ilegivel;
  const lista = quadros.data?.quadros ?? [];
  const posicao = indiceMaisProximo(
    lista.map((q) => ({ timestamp_ms: q.ms })),
    tempoMs,
  );
  const quadro = lista.at(posicao);

  useArquivo(video, arquivo);

  useEffect(() => {
    if (video.current !== null) {
      video.current.playbackRate = velocidade;
    }
  }, [velocidade]);

  const irPara = (ms: number) => {
    const alvo = Math.min(Math.max(ms, deMs), ateMs);
    setQuerTocar(false);
    setTempoMs(alvo);
    if (video.current !== null) {
      // Um milésimo a mais: o navegador arredonda para baixo e mostraria o quadro anterior.
      video.current.currentTime = (alvo + 1) / 1000;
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
    // Quem volta a tocar de um golpe em diante já viu a pausa dele nesta volta.
    let passou = elemento.currentTime * 1000;
    const passo = () => {
      pedido = requestAnimationFrame(passo);
      if (pausa !== undefined) {
        return;
      }
      const ms = elemento.currentTime * 1000;
      const parada = paradas.find((p) => p > passou && p <= ms);
      if (parada !== undefined) {
        passou = parada;
        elemento.pause();
        // O quadro exato: entre duas leituras, o vídeo pode ter passado um pouco.
        elemento.currentTime = (parada + 1) / 1000;
        setTempoMs(parada);
        pausa = setTimeout(() => {
          pausa = undefined;
          void elemento.play().catch(() => undefined);
        }, PAUSA_MS);
        return;
      }
      passou = Math.max(ms, passou);
      if (ms >= ateMs || elemento.ended) {
        elemento.currentTime = (deMs + 1) / 1000;
        passou = deMs;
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
  }, [tocando, deMs, ateMs, paradas]);

  const passar = (direcao: -1 | 1) => {
    irPara(lista.at(Math.max(0, posicao + direcao))?.ms ?? tempoMs + (direcao * 1000) / 30);
  };
  /** Com o vídeo parado, vale o quadro da tela; tocando, o golpe sugerido mais perto. */
  const teve = () => {
    irPara(
      tocando
        ? paradas.reduce((a, b) => (Math.abs(b - tempoMs) < Math.abs(a - tempoMs) ? b : a), primeiro)
        : (quadro?.ms ?? tempoMs),
    );
    setAberto({ marca: undefined });
  };
  const fechar = () => {
    setAberto(undefined);
    setQuerTocar(true);
  };

  const comLado = lance.sugestoes.every(({ lado }) => lado !== null);
  const nomeDo = (lutador: Lutador) => dizer.nome(lutador, comLado);
  const ditos = [
    ...lance.golpes.map((marca) => ({
      chave: marca.id,
      ms: marca.ms,
      texto: dizer.golpe(marca, marca.lado !== null),
      marca,
    })),
    ...novos.map((novo) => ({
      chave: `novo-${String(novo.ms)}-${String(novo.lutador)}`,
      ms: novo.ms,
      texto: dizer.golpe(novo, comLado),
      marca: undefined,
    })),
  ].sort((a, b) => a.ms - b.ms);
  const noGolpe = impactos.some((ms) => Math.abs(ms - tempoMs) <= DESTAQUE_MS);
  const lugar = (ms: number) => ({
    left: `calc(0.5rem + (100% - 1rem) * ${String(ateMs > deMs ? (ms - deMs) / (ateMs - deMs) : 0)})`,
  });
  const novo = (escolha: Escolha): NovoGolpe => ({ ...escolha, ms: tempoMs });

  return (
    <div className="grid items-start gap-5 @3xl:grid-cols-[minmax(0,2fr)_minmax(17rem,1fr)]">
      <div className="flex min-w-0 flex-col gap-3">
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
            aria-label={t("laboratorio.curadoria.video", { tempo: dizer.quando(primeiro) })}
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
              donos={quadro.lutadores.map((l) => l ?? undefined)}
              nomes={[nomeDo(1), nomeDo(2)]}
              comLado={comLado}
              aoEscolher={undefined}
            />
          )}
          {noGolpe && aberto === undefined && (
            <div
              aria-hidden="true"
              data-testid="impacto"
              className="pointer-events-none absolute inset-0 border-4 border-erro sm:border-8"
            />
          )}
        </div>
        <div className="relative pb-3">
          <input
            type="range"
            min={Math.floor(deMs)}
            max={Math.ceil(ateMs)}
            step={1}
            value={Math.min(tempoMs, ateMs)}
            aria-label={t("laboratorio.curadoria.linha")}
            aria-valuetext={dizer.quando(tempoMs)}
            onChange={(evento) => {
              irPara(Number(evento.currentTarget.value));
            }}
            className="block h-4 w-full"
          />
          {/* O botão da linha tem 1 rem: o centro dele anda de 0,5 rem a 0,5 rem do fim. */}
          {lance.sugestoes.map(({ sugestao_id, impacto_ms }) => (
            <span
              key={sugestao_id}
              aria-hidden="true"
              style={lugar(impacto_ms)}
              className="pointer-events-none absolute top-4 h-2.5 w-1 -translate-x-1/2 rounded-full bg-erro"
            />
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="min-w-14 font-bold tabular-nums">{dizer.quando(tempoMs)}</span>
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
            disabled={aberto !== undefined}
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
              // Um milésimo de folga: a posição volta do vídeo arredondada.
              irPara(paradas.find((ms) => ms > tempoMs + 1) ?? primeiro);
            }}
          >
            {t("laboratorio.curadoria.proxima_sugestao")}
          </Botao>
          <Velocidades velocidade={velocidade} aoMudar={aoMudarVelocidade} />
        </div>
      </div>
      <div className="flex min-w-0 flex-col gap-3">
        {aberto === undefined ? (
          <>
            {ditos.length > 0 && (
              <>
                <h4 className="font-bold">{t("laboratorio.curadoria.do_lance", { n: ditos.length })}</h4>
                <ul className="flex flex-col">
                  {ditos.map(({ chave, ms, texto, marca }) => (
                    <li key={chave} className="flex items-center gap-2 border-b border-borda py-1">
                      <span className="min-w-0">
                        <span className="font-medium tabular-nums">{dizer.quando(ms)}</span> {texto}
                      </span>
                      <Botao
                        type="button"
                        variante="contorno"
                        tamanho="pequeno"
                        className="ml-auto"
                        disabled={enviando}
                        aria-label={t(
                          marca === undefined ? "laboratorio.curadoria.tirar_de" : "laboratorio.luta.corrigir_de",
                          { tempo: dizer.quando(ms) },
                        )}
                        onClick={() => {
                          if (marca === undefined) {
                            setNovos(novos.filter((n) => n.ms !== ms));
                          } else {
                            irPara(marca.ms);
                            setAberto({ marca });
                          }
                        }}
                      >
                        {t(marca === undefined ? "laboratorio.curadoria.tirar" : "laboratorio.curadoria.corrigir")}
                      </Botao>
                    </li>
                  ))}
                </ul>
              </>
            )}
            <h4 className="text-base font-bold">
              {t(ditos.length === 0 ? "laboratorio.curadoria.teve_golpe" : "laboratorio.curadoria.teve_outro")}
            </h4>
            <div className="grid grid-cols-2 gap-2 @3xl:grid-cols-1">
              <Botao
                type="button"
                variante="contorno"
                disabled={enviando}
                onClick={() => {
                  aoResponder(novos, "nao-golpe");
                }}
              >
                {t(ditos.length === 0 ? "laboratorio.curadoria.nao_teve" : "laboratorio.curadoria.nao_teve_outro")}
              </Botao>
              <Botao type="button" variante="contorno" disabled={enviando || ilegivel} onClick={teve}>
                {t(ditos.length === 0 ? "laboratorio.curadoria.teve" : "laboratorio.curadoria.teve_outro_sim")}
              </Botao>
            </div>
            <p className="text-xs text-texto-suave">{t("laboratorio.curadoria.dica")}</p>
            <div className="flex flex-wrap gap-2 sm:justify-end">
              {aoVoltar !== undefined && (
                <Botao type="button" variante="fantasma" disabled={enviando} onClick={aoVoltar}>
                  {t(reaberto ? "laboratorio.curadoria.desistir" : "laboratorio.curadoria.voltar")}
                </Botao>
              )}
              {ditos.length === 0 && (
                <Botao
                  type="button"
                  variante="fantasma"
                  disabled={enviando}
                  onClick={() => {
                    aoResponder([], "descartar");
                  }}
                >
                  {t("laboratorio.curadoria.nao_da")}
                </Botao>
              )}
            </div>
          </>
        ) : (
          <Perguntas
            key={aberto.marca?.id ?? "novo"}
            marca={aberto.marca}
            ms={tempoMs}
            outras={ditos.filter(({ chave }) => chave !== aberto.marca?.id)}
            nomeDo={nomeDo}
            enviando={enviando}
            salvar={t(
              aberto.marca === undefined ? "laboratorio.curadoria.salvar" : "laboratorio.curadoria.salvar_correcao",
            )}
            desistir={t("laboratorio.curadoria.desistir_golpe")}
            aoSalvar={(escolha) => {
              if (aberto.marca === undefined) {
                aoResponder([...novos, novo(escolha)], "nao-golpe");
                return;
              }
              void aoCorrigir(aberto.marca, novo(escolha)).then((deu) => {
                if (deu) {
                  fechar();
                }
              });
            }}
            {...(aberto.marca === undefined && {
              aoIncluirOutro: (escolha: Escolha) => {
                setNovos([...novos, novo(escolha)]);
                fechar();
              },
            })}
            aoApagar={() => {
              if (aberto.marca !== undefined) {
                void aoApagar(aberto.marca).then((deu) => {
                  if (deu) {
                    fechar();
                  }
                });
              }
            }}
            aoDesistir={fechar}
          />
        )}
      </div>
    </div>
  );
}
