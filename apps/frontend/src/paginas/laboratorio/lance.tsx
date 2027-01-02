import { Botao, cn } from "@senpai/ui";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { useTranslation } from "react-i18next";

import { indiceMaisProximo } from "../../analise/keypoints";
import { Alerta } from "../../componentes/campo";
import { mensagemErro } from "../../erros";
import {
  type LabExtracao,
  type Lance,
  type Lutador,
  type Marca,
  type NovoGolpe,
  type RespostaDoLance,
} from "../../laboratorio";
import { Caixas } from "./caixas";
import { PainelDoLance, type Dito } from "./painel-do-lance";
import { jaDito, marcaDoGolpe, numerar, PERTO_DA_MARCA_MS, type SemGolpe } from "./marcas-do-lance";
import { noQuadro, Perguntas, useDizer, type Escolha, type Valor } from "./perguntas";
import { useArquivo } from "./use-arquivo";
import { useQuadros } from "./use-quadros";
import { LARGURA_AO_LADO, Velocidades, type Velocidade } from "./velocidades";

/** O que se vê antes do primeiro golpe sugerido e depois do último (LU1). */
const EM_VOLTA_MS = 2000;
/** Quanto o vídeo para em cada golpe sugerido (LU3), em qualquer velocidade. */
const PAUSA_MS = 1000;
const chaveDoNovo = ({ ms, lutador }: NovoGolpe) => `novo-${String(ms)}-${String(lutador)}`;
/** A marcação fica acesa até esta distância do instante sugerido, como no legado. */
const DESTAQUE_MS = 200;

/**
 * Um lance a revisar (#334, #336 e #338): o trecho toca da pasta (LO10) e se repete sozinho, com os dois lutadores. Em cada
 * marca numerada, para por um instante, sem dizer a técnica, que as regras erram demais (LW8). À direita, uma resposta por
 * marca; nada é gravado de uma marca sem a pessoa dizer. Use uma `key` por lance: as respostas não salvas são dele.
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
  aoResponder: (resposta: RespostaDoLance) => void;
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
  const [numeradas] = useState(() => numerar(lance.sugestoes));
  const [paradas] = useState(() => numeradas.map(({ ms }) => ms));
  const [tempoMs, setTempoMs] = useState(deMs);
  const [querTocar, setQuerTocar] = useState(true);
  const [ilegivel, setIlegivel] = useState(false);
  const [proporcao, setProporcao] = useState(16 / 9);
  /** O golpe que está sendo dito, e o número da marca dele, nulo fora delas; com `marca`, o que está sendo corrigido. */
  const [aberto, setAberto] = useState<{
    marca: Marca | undefined;
    n: number | null;
    seguinteDe?: Lutador;
    jaDita?: Valor | undefined;
  }>();
  /** O golpe anterior, enquanto a pessoa procura o seguinte no vídeo (LZ5). */
  const [anterior, setAnterior] = useState<Dito>();
  const [novos, setNovos] = useState<{ golpe: NovoGolpe; n: number | null }[]>([]);
  const [semGolpe, setSemGolpe] = useState<readonly (SemGolpe | undefined)[]>(() => numeradas.map(jaDito));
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
  /** O quadro que está na tela; numa marca longe dele, o instante dela (LY3). Fora das marcas, nunca pula (LY4). */
  const dizerGolpe = (n: number | null, jaDita?: Valor) => {
    const aqui = quadro?.ms ?? tempoMs;
    const ms = n === null ? undefined : paradas[n];
    irPara(ms !== undefined && (tocando || Math.abs(ms - aqui) > PERTO_DA_MARCA_MS) ? ms : aqui);
    setAberto({ marca: undefined, n, jaDita });
  };
  const golpeMs = noQuadro(tempoMs, quadro);
  const fechar = () => {
    setAberto(undefined);
    setQuerTocar(true);
  };

  const comLado = lance.sugestoes.every(({ lado }) => lado !== null);
  const nomeDo = (lutador: Lutador) => dizer.nome(lutador, comLado);
  const ditos: Dito[] = [
    ...lance.golpes.map((marca) => ({
      chave: marca.id,
      n: marcaDoGolpe(marca.ms, numeradas),
      ms: marca.ms,
      lutador: marca.lutador,
      resposta: marca.resposta,
      texto: dizer.golpe(marca, marca.lado !== null),
      marca,
    })),
    ...novos.map(({ golpe, n }) => ({
      chave: chaveDoNovo(golpe),
      n,
      ms: golpe.ms,
      lutador: golpe.lutador,
      resposta: golpe.resposta,
      texto: dizer.golpe(golpe, comLado),
      marca: undefined,
    })),
  ].sort((a, b) => a.ms - b.ms);
  const responder = (respostas: readonly (SemGolpe | undefined)[]) => {
    aoResponder({
      sugestoes: numeradas.flatMap(({ sugestoes }, n) =>
        sugestoes.map(({ sugestao_id }) => ({
          sugestao_id,
          resposta: ditos.some((dito) => dito.n === n) ? ("golpe" as const) : (respostas[n] ?? "descartar"),
        })),
      ),
      golpes: novos.map(({ golpe }) => golpe),
    });
  };
  const naMarca = numeradas.findIndex(({ sugestoes }) =>
    sugestoes.some(({ impacto_ms }) => Math.abs(impacto_ms - tempoMs) <= DESTAQUE_MS),
  );
  const lugar = (ms: number) => ({
    left: `calc(0.5rem + (100% - 1rem) * ${String(ateMs > deMs ? (ms - deMs) / (ateMs - deMs) : 0)})`,
  });
  const novo = (escolha: Escolha): NovoGolpe => ({ ...escolha, ms: golpeMs });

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
          {naMarca >= 0 && aberto === undefined && (
            <div
              aria-hidden="true"
              data-testid="impacto"
              className="pointer-events-none absolute inset-0 border-4 border-erro sm:border-8"
            >
              <span className="absolute right-0 bottom-0 bg-video px-2 py-1 text-base font-bold text-video-texto">
                {t("laboratorio.curadoria.marca", { n: naMarca + 1 })}
              </span>
            </div>
          )}
        </div>
        <div className="relative pb-5">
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
          {numeradas.map(({ ms }, n) => (
            <span
              key={ms}
              aria-hidden="true"
              style={lugar(ms)}
              className="pointer-events-none absolute top-4 min-w-4 -translate-x-1/2 border-t-4 border-erro text-center text-xs font-bold"
            >
              {n + 1}
            </span>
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
            {t("laboratorio.curadoria.proxima_marca")}
          </Botao>
          <Velocidades velocidade={velocidade} aoMudar={aoMudarVelocidade} />
        </div>
      </div>
      <div className="flex min-w-0 flex-col gap-3">
        {anterior !== undefined ? (
          <>
            <h4 className="text-base font-bold">{t("laboratorio.curadoria.seguinte")}</h4>
            <p>
              {t("laboratorio.curadoria.seguinte_texto", { tempo: dizer.exato(anterior.ms), golpe: anterior.texto })}
            </p>
            <div className="flex flex-wrap gap-2 sm:justify-end">
              <Botao
                type="button"
                variante="contorno"
                onClick={() => {
                  setAnterior(undefined);
                }}
              >
                {t("laboratorio.curadoria.desistir_golpe")}
              </Botao>
              <Botao
                type="button"
                onClick={() => {
                  irPara(golpeMs);
                  setAberto({ marca: undefined, n: anterior.n, seguinteDe: anterior.lutador });
                  setAnterior(undefined);
                }}
              >
                {t("laboratorio.curadoria.seguinte_aqui")}
              </Botao>
            </div>
          </>
        ) : aberto === undefined ? (
          <PainelDoLance
            numeradas={numeradas}
            ditos={ditos}
            semGolpe={semGolpe}
            atual={naMarca}
            conferir={lance.conferir}
            enviando={enviando}
            ilegivel={ilegivel}
            voltar={t(reaberto ? "laboratorio.curadoria.desistir" : "laboratorio.curadoria.voltar")}
            aoIr={irPara}
            aoDizerGolpe={dizerGolpe}
            aoTrocar={(chave, resposta) => {
              setNovos(
                novos.map((antes) =>
                  chaveDoNovo(antes.golpe) === chave ? { ...antes, golpe: { ...antes.golpe, resposta } } : antes,
                ),
              );
            }}
            aoProcurarSeguinte={(dito) => {
              irPara(dito.ms);
              setQuerTocar(true);
              setAnterior(dito);
            }}
            aoDizerSemGolpe={(n, resposta) => {
              // Mudou de ideia: o golpe ainda não salvo desta marca sai.
              setNovos(novos.filter((novo) => novo.n !== n));
              setSemGolpe(semGolpe.map((antes, i) => (i === n ? resposta : antes)));
            }}
            aoCompletar={() => {
              setSemGolpe(semGolpe.map((antes) => antes ?? "nao-golpe"));
            }}
            aoCorrigir={(marca, n) => {
              irPara(marca.ms);
              setAberto({ marca, n });
            }}
            aoTirar={(chave) => {
              setNovos(novos.filter(({ golpe }) => chaveDoNovo(golpe) !== chave));
            }}
            aoSemGolpe={() => {
              responder(numeradas.map(() => "nao-golpe"));
            }}
            aoSalvar={() => {
              responder(semGolpe);
            }}
            aoVoltar={aoVoltar}
          />
        ) : (
          <Perguntas
            key={aberto.marca?.id ?? "novo"}
            titulo={
              aberto.n === null
                ? t("laboratorio.curadoria.fora_em", { tempo: dizer.exato(golpeMs) })
                : aberto.jaDita === undefined
                  ? t("laboratorio.curadoria.marca_em", { n: aberto.n + 1, tempo: dizer.exato(golpeMs) })
                  : t("laboratorio.curadoria.marca_dita", {
                      n: aberto.n + 1,
                      tempo: dizer.exato(golpeMs),
                      resposta: t(`laboratorio.curadoria.respostas.${aberto.jaDita}`),
                    })
            }
            marca={aberto.marca}
            ms={golpeMs}
            seguinteDe={aberto.seguinteDe}
            jaDita={aberto.jaDita}
            outras={ditos.filter(({ chave }) => chave !== aberto.marca?.id)}
            nomeDo={nomeDo}
            enviando={enviando}
            salvar={t(
              aberto.marca === undefined ? "laboratorio.curadoria.guardar" : "laboratorio.curadoria.salvar_correcao",
            )}
            desistir={t("laboratorio.curadoria.desistir_golpe")}
            aoSalvar={(escolha) => {
              if (aberto.marca === undefined) {
                setNovos([...novos, { golpe: novo(escolha), n: aberto.n }]);
                setSemGolpe(semGolpe.map((antes, i) => (i === aberto.n ? undefined : antes)));
                fechar();
                return;
              }
              void aoCorrigir(aberto.marca, novo(escolha)).then((deu) => {
                if (deu) {
                  fechar();
                }
              });
            }}
            aoMudarInstante={(chave) => {
              const marca = lance.golpes.find(({ id }) => id === chave);
              if (marca === undefined) {
                setNovos(
                  novos.map((antes) =>
                    chaveDoNovo(antes.golpe) === chave ? { ...antes, golpe: { ...antes.golpe, ms: golpeMs } } : antes,
                  ),
                );
                fechar();
                return;
              }
              const { resposta, lutador, tecnica } = marca;
              void aoCorrigir(marca, { resposta, lutador, tecnica, ms: golpeMs }).then((deu) => {
                if (deu) {
                  fechar();
                }
              });
            }}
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
