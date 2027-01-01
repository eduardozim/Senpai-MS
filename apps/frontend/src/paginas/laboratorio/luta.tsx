import { Botao, cn, Estado } from "@senpai/ui";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { useTranslation } from "react-i18next";

import { indiceMaisProximo } from "../../analise/keypoints";
import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta } from "../../componentes/campo";
import { mensagemErro } from "../../erros";
import { useEnvio } from "../../formulario";
import { relogio, type Acompanhamento, type LabExtracao, type Marca, type MarcasDoVideo } from "../../laboratorio";
import { Caixas } from "./caixas";
import { PROGRESSO } from "./fila";
import { Opcoes, SEM_VER, TECNICAS, type Tecnica } from "./opcoes";
import { useArquivo } from "./use-arquivo";
import { useQuadros } from "./use-quadros";
import { LARGURA_AO_LADO, Velocidades, type Velocidade } from "./velocidades";
import { faltaVer, guardarVisto, lerVisto } from "./visto";

type Valor = Marca["resposta"];
type Lutador = Marca["lutador"];
interface Escolha {
  resposta: Valor;
  lutador: Lutador;
  tecnica: Tecnica | null;
}
const VALORES = ["ippon", "invalido"] as const satisfies readonly Valor[];
/** Um pouco antes de onde parou, para rever o lance. */
const VOLTAR_MS = 3000;

/** Com uma casa decimal: 1:05,3. */
function instante(ms: number, idioma: string): string {
  const decimo = Math.floor((ms % 1000) / 100);
  return `${relogio(ms)}${new Intl.NumberFormat(idioma).format(0.1).replace(/[0-9]/g, "")}${String(decimo)}`;
}

/** As três perguntas (LW3), na ordem em que se decide. Nada vem marcado num golpe novo. */
function Perguntas({
  marca,
  quando,
  nomeDo,
  enviando,
  aoSalvar,
  aoApagar,
  aoDesistir,
}: {
  /** O golpe que está sendo corrigido. */
  marca: Marca | undefined;
  quando: string;
  nomeDo: (lutador: Lutador) => string;
  enviando: boolean;
  aoSalvar: (escolha: Escolha) => void;
  aoApagar: () => void;
  aoDesistir: () => void;
}) {
  const { t } = useTranslation();
  const [lutador, setLutador] = useState<Lutador | undefined>(marca?.lutador);
  const [resposta, setResposta] = useState<Valor | undefined>(marca?.resposta);
  const [tecnica, setTecnica] = useState<Tecnica | typeof SEM_VER | undefined>(
    marca === undefined ? undefined : (marca.tecnica ?? SEM_VER),
  );
  return (
    <form
      className="flex flex-col gap-5 @3xl:gap-3"
      onSubmit={(evento) => {
        evento.preventDefault();
        if (lutador !== undefined && resposta !== undefined && tecnica !== undefined) {
          aoSalvar({ lutador, resposta, tecnica: tecnica === SEM_VER ? null : tecnica });
        }
      }}
    >
      <div>
        <p className="text-base font-bold">{t("laboratorio.luta.golpe_em", { tempo: quando })}</p>
        <p className="text-xs text-texto-suave">{t("laboratorio.luta.ajuste")}</p>
      </div>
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
          {t(marca === undefined ? "laboratorio.luta.desistir" : "laboratorio.curadoria.desistir")}
        </Botao>
        <Botao
          type="submit"
          disabled={lutador === undefined || resposta === undefined || tecnica === undefined || enviando}
        >
          {t(marca === undefined ? "laboratorio.luta.salvar" : "laboratorio.curadoria.salvar_correcao")}
        </Botao>
      </div>
    </form>
  );
}

/** A luta inteira à esquerda e a decisão à direita (LW1). O vídeo toca da pasta (LO10). */
export function Luta({
  arquivo,
  extracao,
  acompanhamento,
  marcas,
  parado,
  aoMudar,
}: {
  arquivo: File;
  extracao: LabExtracao;
  acompanhamento: Acompanhamento;
  marcas: MarcasDoVideo;
  /** A página mostra outra coisa: o vídeo não fica tocando escondido. */
  parado: boolean;
  aoMudar: (marcas: MarcasDoVideo) => void;
}) {
  const { t, i18n } = useTranslation();
  const { cliente } = useSistema();
  const { erro, enviando, executar } = useEnvio();
  const raiz = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const inicioMs = extracao.inicio_ms ?? 0;
  const fimMs = Math.max(extracao.fim_ms ?? 0, inicioMs);
  const [visto, setVisto] = useState(() => lerVisto(extracao.id));
  const falta = faltaVer(visto, inicioMs, fimMs);
  const total = faltaVer(new Set(), inicioMs, fimMs).length;
  const aqui = (segundo: number | undefined) => Math.max(inicioMs, (segundo ?? 0) * 1000);
  // Quem volta continua de onde parou; quem já viu tudo, do começo.
  const [tempoMs, setTempoMs] = useState(() => aqui(falta.at(0)));
  const [querTocar, setQuerTocar] = useState(false);
  const [velocidade, setVelocidade] = useState<Velocidade>(1);
  const [proporcao, setProporcao] = useState(16 / 9);
  const [ilegivel, setIlegivel] = useState(false);
  /** O golpe que está sendo marcado; com `marca`, o que está sendo corrigido. */
  const [aberto, setAberto] = useState<{ marca: Marca | undefined }>();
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

  useEffect(() => {
    const elemento = video.current;
    if (!tocando || elemento === null) {
      return;
    }
    elemento.play().catch((falha: unknown) => {
      if (falha instanceof DOMException && falha.name === "NotAllowedError") {
        setQuerTocar(false);
      }
    });
    let pedido = 0;
    const passo = () => {
      const ms = Math.min(elemento.currentTime * 1000, fimMs);
      const acabou = elemento.ended || elemento.currentTime * 1000 >= fimMs;
      setTempoMs(ms);
      // Só conta o que passou tocando: pular para a frente não é ver (LW6).
      const ultimo = Math.max(Math.floor(inicioMs / 1000), Math.ceil(fimMs / 1000) - 1);
      const segundo = acabou ? ultimo : Math.floor(ms / 1000);
      setVisto((antes) => {
        if (antes.has(segundo)) {
          return antes;
        }
        const depois = new Set(antes).add(segundo);
        guardarVisto(extracao.id, depois);
        return depois;
      });
      if (acabou) {
        setQuerTocar(false);
        return;
      }
      pedido = requestAnimationFrame(passo);
    };
    pedido = requestAnimationFrame(passo);
    return () => {
      cancelAnimationFrame(pedido);
      elemento.pause();
    };
  }, [tocando, extracao.id, inicioMs, fimMs]);

  const irPara = (ms: number) => {
    const alvo = Math.min(Math.max(ms, inicioMs), fimMs);
    setQuerTocar(false);
    setTempoMs(alvo);
    if (video.current !== null) {
      // Um milésimo a mais: o navegador arredonda para baixo e mostraria o quadro anterior.
      video.current.currentTime = (alvo + 1) / 1000;
    }
  };
  const passar = (direcao: -1 | 1) => {
    irPara(lista.at(Math.max(0, posicao + direcao))?.ms ?? tempoMs + (direcao * 1000) / 30);
  };
  /** O golpe fica no quadro que está na tela. */
  const marcarAqui = () => {
    irPara(quadro?.ms ?? tempoMs);
    setAberto({ marca: undefined });
  };
  const podeMarcar = aberto === undefined && !ilegivel && !parado;

  // A tecla G vale quando a pessoa não está em outra parte da página (LW2); o botão que abriu a luta conta como dentro.
  const pelaTecla = useRef(marcarAqui);
  useEffect(() => {
    pelaTecla.current = marcarAqui;
  });
  useEffect(() => {
    if (!podeMarcar) {
      return;
    }
    const aoApertar = (evento: KeyboardEvent) => {
      const foco = document.activeElement;
      const nosso = foco === null || foco === document.body || raiz.current?.closest("li")?.contains(foco) === true;
      if (nosso && evento.key.toLowerCase() === "g" && !evento.ctrlKey && !evento.metaKey && !evento.altKey) {
        evento.preventDefault();
        pelaTecla.current();
      }
    };
    window.addEventListener("keydown", aoApertar);
    return () => {
      window.removeEventListener("keydown", aoApertar);
    };
  }, [podeMarcar]);

  const trecho = acompanhamento.trechos.filter(({ ms }) => ms <= tempoMs).at(-1);
  const comLado = trecho?.lados === "fita";
  const nome = (lutador: Lutador, temLado: boolean) =>
    temLado
      ? t(lutador === 1 ? "laboratorio.lutadores.aka" : "laboratorio.lutadores.shiro")
      : t("laboratorio.lutadores.lutador", { n: lutador });
  const nomeDo = (lutador: Lutador) => nome(lutador, comLado);
  const quando = (ms: number) => instante(ms, i18n.language);

  const pronto = (novas: MarcasDoVideo) => {
    aoMudar(novas);
    setAberto(undefined);
  };
  const salvar = ({ marca }: { marca: Marca | undefined }, escolha: Escolha) =>
    executar(async () => {
      const body = { ...escolha, ms: tempoMs };
      pronto(
        marca === undefined
          ? await exigir(
              cliente.POST("/api/v1/admin/laboratorio/extracoes/{extracao_id}/marcas", {
                params: { path: { extracao_id: extracao.id } },
                body,
              }),
            )
          : await exigir(
              cliente.POST("/api/v1/admin/laboratorio/curadoria/marcas/{resposta_id}/corrigir", {
                params: { path: { resposta_id: marca.id } },
                body,
              }),
            ),
      );
      // Num golpe novo, a luta continua sozinha; numa correção, a pessoa decide.
      setQuerTocar(marca === undefined);
    });
  const apagar = (marca: Marca) =>
    executar(async () => {
      pronto(
        await exigir(
          cliente.POST("/api/v1/admin/laboratorio/curadoria/marcas/{resposta_id}/apagar", {
            params: { path: { resposta_id: marca.id } },
          }),
        ),
      );
    });
  const assistir = () =>
    executar(async () => {
      pronto(
        await exigir(
          cliente.POST("/api/v1/admin/laboratorio/extracoes/{extracao_id}/assistido", {
            params: { path: { extracao_id: extracao.id } },
          }),
        ),
      );
    });

  const lugar = (ms: number) => (fimMs > inicioMs ? (ms - inicioMs) / (fimMs - inicioMs) : 0);
  const porcento = Math.floor(((total - falta.length) / total) * 100);

  return (
    <div ref={raiz} className="@container flex flex-col gap-5">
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
              aria-label={t("laboratorio.luta.video")}
              className="block w-full"
              onLoadedMetadata={(evento) => {
                const elemento = evento.currentTarget;
                elemento.currentTime = (tempoMs + 1) / 1000;
                elemento.playbackRate = velocidade;
                if (elemento.videoWidth > 0 && elemento.videoHeight > 0) {
                  setProporcao(elemento.videoWidth / elemento.videoHeight);
                }
              }}
              onError={() => {
                setIlegivel(true);
              }}
            />
            {quadro !== undefined && (
              <Caixas
                pessoas={quadro.pessoas.map((p, i) => (quadro.lutadores.includes(i) ? p : [0, 0, 0, 0]))}
                donos={quadro.lutadores.map((l) => l ?? undefined)}
                nomes={[nomeDo(1), nomeDo(2)]}
                comLado={comLado}
                aoEscolher={undefined}
              />
            )}
          </div>
          <div className="relative pb-3">
            <input
              type="range"
              min={Math.floor(inicioMs)}
              max={Math.ceil(fimMs)}
              step={1}
              value={tempoMs}
              aria-label={t("laboratorio.luta.linha")}
              aria-valuetext={quando(tempoMs)}
              onChange={(evento) => {
                irPara(Number(evento.currentTarget.value));
              }}
              className="block h-4 w-full"
            />
            {/* O botão da linha tem 1 rem: o centro dele anda de 0,5 rem a 0,5 rem do fim. */}
            {marcas.golpes.map((marca) => (
              <span
                key={marca.id}
                aria-hidden="true"
                data-testid="marca"
                style={{ left: `calc(0.5rem + (100% - 1rem) * ${String(lugar(marca.ms))})` }}
                className="pointer-events-none absolute top-4 h-2.5 w-1 -translate-x-1/2 rounded-full bg-erro"
              />
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="min-w-14 font-bold tabular-nums">{quando(tempoMs)}</span>
            <Botao
              type="button"
              variante="contorno"
              tamanho="pequeno"
              onClick={() => {
                irPara(tempoMs - VOLTAR_MS);
              }}
            >
              {t("laboratorio.luta.voltar")}
            </Botao>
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
              variante={aberto === undefined ? "primaria" : "contorno"}
              tamanho="pequeno"
              disabled={aberto !== undefined}
              onClick={() => {
                if (!querTocar && tempoMs >= fimMs) {
                  irPara(inicioMs);
                }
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
            <Velocidades velocidade={velocidade} aoMudar={setVelocidade} />
          </div>
        </div>
        <div className="flex min-w-0 flex-col gap-3">
          {aberto === undefined ? (
            <>
              <Botao type="button" disabled={!podeMarcar} onClick={marcarAqui}>
                {t("laboratorio.luta.aqui")}
              </Botao>
              <p className="text-xs text-texto-suave">{t("laboratorio.luta.dica")}</p>
              <h4 className="font-bold">{t("laboratorio.luta.marcados", { n: marcas.golpes.length })}</h4>
              {marcas.golpes.length > 0 && (
                <ul className="flex max-h-72 flex-col overflow-y-auto pr-1">
                  {marcas.golpes.map((marca) => (
                    <li key={marca.id} className="flex items-center gap-2 border-b border-borda py-1">
                      <span className="min-w-0">
                        <span className="font-medium tabular-nums">{quando(marca.ms)}</span>{" "}
                        {[
                          nome(marca.lutador, marca.lado !== null),
                          marca.tecnica === null
                            ? t("laboratorio.curadoria.tecnica_sem_ver")
                            : t(`laboratorio.tecnicas.${marca.tecnica}`),
                          t(`laboratorio.curadoria.respostas.${marca.resposta}`),
                        ].join(", ")}
                      </span>
                      <Botao
                        type="button"
                        variante="contorno"
                        tamanho="pequeno"
                        className="ml-auto"
                        aria-label={t("laboratorio.luta.corrigir_de", { tempo: quando(marca.ms) })}
                        onClick={() => {
                          irPara(marca.ms);
                          setAberto({ marca });
                        }}
                      >
                        {t("laboratorio.curadoria.corrigir")}
                      </Botao>
                    </li>
                  ))}
                </ul>
              )}
            </>
          ) : (
            <Perguntas
              key={aberto.marca?.id ?? "novo"}
              marca={aberto.marca}
              quando={quando(tempoMs)}
              nomeDo={nomeDo}
              enviando={enviando}
              aoSalvar={(escolha) => void salvar(aberto, escolha)}
              aoApagar={() => {
                if (aberto.marca !== undefined) {
                  void apagar(aberto.marca);
                }
              }}
              aoDesistir={() => {
                setAberto(undefined);
              }}
            />
          )}
          <Alerta>{erro}</Alerta>
        </div>
      </div>
      {!marcas.assistido && (
        <div className="flex flex-col gap-2 border-t border-borda pt-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-medium">{t("laboratorio.luta.visto", { n: porcento })}</p>
            {falta.length === 0 && <Estado tipo="sucesso">{t("laboratorio.luta.viu_tudo")}</Estado>}
          </div>
          <progress
            aria-label={t("laboratorio.luta.andamento")}
            className={PROGRESSO}
            max={total}
            value={total - falta.length}
          />
          <p className="max-w-prose text-texto-suave">{t("laboratorio.luta.confirmar_texto")}</p>
          <div className="flex flex-wrap gap-2 sm:justify-end">
            {falta.length > 0 && falta.length < total && (
              <Botao
                type="button"
                variante="contorno"
                disabled={aberto !== undefined}
                onClick={() => {
                  irPara(aqui(falta.at(0)));
                }}
              >
                {t("laboratorio.luta.ir_ao_que_falta")}
              </Botao>
            )}
            <Botao
              type="button"
              disabled={falta.length > 0 || aberto !== undefined || enviando}
              onClick={() => void assistir()}
            >
              {t("laboratorio.luta.assisti")}
            </Botao>
          </div>
        </div>
      )}
    </div>
  );
}
