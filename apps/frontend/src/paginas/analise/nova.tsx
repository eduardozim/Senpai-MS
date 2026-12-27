import { Botao, cn } from "@senpai/ui";
import { useQuery } from "@tanstack/react-query";
import { BookOpen } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { ModeloConfig } from "../../config";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { mensagemErro } from "../../erros";
import {
  cancelarTarefa,
  criarSessao,
  ehTipoDeVideo,
  enviarPoses,
  enviarVideo,
  pedirAnalise,
  type Analise,
  type Lado,
  type Tarefa,
  type Tipo,
} from "../../analise/envio";
import { ErroFonte, fonteDoVideo } from "../../analise/fonte-video";
import { Cancelado, processar, type Andamento, type Processado } from "../../analise/processar";
import { abrirSocket, acompanharTarefa, type SocketLike } from "../../analise/tarefa";
import { SituacaoMotor } from "../../motor/situacao";
import { useMotor } from "../../motor/use-motor";
import { useDojo } from "../dojo/layout";
import { AvisoJanelaNoVideo } from "./janela";
import { EscolherLado } from "./lado";
import { ResumoAnalise } from "./resumo";
import { VerResultado } from "./resultado";
import { useNumeros } from "../../numeros";

type Passo = "sessao" | "video" | "poses" | "analise";

type Etapa =
  | { fase: "escolher" }
  | { fase: "processando"; andamento: Andamento | null }
  | { fase: "processado"; resultado: Processado }
  | { fase: "enviando"; passo: Passo; resultado: Processado }
  | { fase: "analisando"; tarefa: Tarefa; resultado: Processado }
  | { fase: "concluida"; analise: Analise; resultado: Processado }
  | { fase: "falha"; mensagem: string; detalhe: string | null; resultado: Processado | null };

const detalheDe = (erro: unknown) => (erro instanceof Error ? erro.message : String(erro));

function Andamento({ andamento }: { andamento: Andamento | null }) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  if (andamento === null) {
    return <p role="status">{t("analise.abrindo_video")}</p>;
  }
  const segundos = (ms: number) => decimal(ms / 1000, 1);
  const { duracaoMs } = andamento;
  return (
    <div className="flex flex-col gap-1 text-sm">
      {duracaoMs !== null && duracaoMs > 0 && (
        <progress className="w-full" max={duracaoMs} value={Math.min(andamento.tempoMs, duracaoMs)} />
      )}
      <p role="status">
        {duracaoMs === null
          ? t("analise.andamento_sem_duracao", { tempo: segundos(andamento.tempoMs) })
          : t("analise.andamento", { tempo: segundos(andamento.tempoMs), duracao: segundos(duracaoMs) })}
      </p>
      <p>{t("analise.quadros", { quadros: andamento.quadros, comPessoa: andamento.comPessoa })}</p>
    </div>
  );
}

function Processamento({ resultado }: { resultado: Processado }) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  return (
    <div className="flex flex-col gap-1 text-sm">
      <p>{t("analise.quadros", { quadros: resultado.quadros.length, comPessoa: resultado.comPessoa })}</p>
      <p>
        {resultado.fps === null
          ? t("analise.fps_indisponivel")
          : t("analise.fps", { fps: decimal(resultado.fps, 2), lacunas: resultado.lacunas })}
      </p>
      {resultado.repetidos > 0 && <p>{t("analise.repetidos", { repetidos: resultado.repetidos })}</p>}
      {resultado.comPessoa === 0 && (
        <p role="note" className="text-texto-suave">
          {t("analise.sem_pessoa")}
        </p>
      )}
    </div>
  );
}

/** Envio do vídeo, opcional e desligado (decisão DD9), com a declaração sobre terceiros vigente. */
function OpcaoDoVideo({
  arquivo,
  fps,
  comVideo,
  setComVideo,
  setDeclaracao,
}: {
  arquivo: File;
  fps: number | null;
  comVideo: boolean;
  setComVideo: (valor: boolean) => void;
  setDeclaracao: (versao: string | null) => void;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const idVideo = useId();
  const idDeclaracao = useId();
  const termos = useQuery({
    queryKey: ["termos"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/termos", { signal })),
    enabled: comVideo,
  });
  const terceiros = termos.data?.find((termo) => termo.chave === "terceiros" && termo.publico === "titular");
  const motivo = !ehTipoDeVideo(arquivo.type) ? "tipo" : fps === null ? "fps" : null;

  return (
    <fieldset className="flex flex-col gap-2 rounded-md border border-borda p-3">
      <legend className="px-1 text-sm font-medium">{t("analise.video.titulo")}</legend>
      <p className="text-sm text-texto-suave">{t("analise.video.texto")}</p>
      {motivo !== null ? (
        <p className="text-sm">{t(`analise.video.indisponivel_${motivo}`)}</p>
      ) : (
        <div className="flex items-center gap-2">
          <input
            id={idVideo}
            type="checkbox"
            checked={comVideo}
            onChange={(evento) => {
              setComVideo(evento.target.checked);
              setDeclaracao(null);
            }}
          />
          <label htmlFor={idVideo} className="text-sm">
            {t("analise.video.enviar")}
          </label>
        </div>
      )}
      {comVideo && motivo === null && (
        <>
          {termos.isPending ? (
            <Carregando />
          ) : termos.isError || terceiros === undefined ? (
            <FalhaAoCarregar erro={termos.error} tentar={() => void termos.refetch()} />
          ) : (
            <div className="flex flex-col gap-2 text-sm">
              {terceiros.rascunho && <p className="text-texto-suave">{t("conta.consentimentos.rascunho")}</p>}
              <p className="font-medium">{terceiros.titulo}</p>
              <p className="whitespace-pre-line">{terceiros.texto}</p>
              <div className="flex items-center gap-2">
                <input
                  id={idDeclaracao}
                  type="checkbox"
                  onChange={(evento) => {
                    setDeclaracao(evento.target.checked ? terceiros.versao : null);
                  }}
                />
                <label htmlFor={idDeclaracao}>{t("analise.video.declaro", { versao: terceiros.versao })}</label>
              </div>
            </div>
          )}
        </>
      )}
    </fieldset>
  );
}

function Fluxo({ tipo, modelo }: { tipo: Tipo; modelo: ModeloConfig }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { dojo } = useDojo();
  const motor = useMotor(modelo);
  const video = useRef<HTMLVideoElement>(null);
  const controle = useRef<AbortController | null>(null);
  const idArquivo = useId();
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [etapa, setEtapa] = useState<Etapa>({ fase: "escolher" });
  const [comVideo, setComVideo] = useState(false);
  const [declaracao, setDeclaracao] = useState<string | null>(null);
  const [lado, setLado] = useState<Lado | null>(null);
  const tarefaId = etapa.fase === "analisando" ? etapa.tarefa.id : null;

  useEffect(
    () => () => {
      controle.current?.abort();
    },
    [],
  );

  const falhar = (mensagem: string, detalhe: string | null, resultado: Processado | null) => {
    setEtapa({ fase: "falha", mensagem, detalhe, resultado });
  };

  // Acompanha a tarefa pelo WebSocket, com consulta de reserva (decisão DD10).
  const resultadoDaTarefa = etapa.fase === "analisando" ? etapa.resultado : null;
  useEffect(() => {
    if (tarefaId === null || resultadoDaTarefa === null) {
      return;
    }
    const resultado = resultadoDaTarefa;
    let vivo = true;
    const parar = acompanharTarefa({
      dojoId: dojo.id,
      tarefaId,
      abrir: (): SocketLike => abrirSocket(),
      consultar: () =>
        exigir(
          cliente.GET("/api/v1/dojos/{dojo_id}/tarefas/{tarefa_id}", {
            params: { path: { dojo_id: dojo.id, tarefa_id: tarefaId } },
          }),
        ),
      aoMudar: (tarefa) => {
        if (!vivo) {
          return;
        }
        if (tarefa.situacao === "concluida" && tarefa.analise_id !== null) {
          const analiseId = tarefa.analise_id;
          exigir(
            cliente.GET("/api/v1/dojos/{dojo_id}/analises/{analise_id}", {
              params: { path: { dojo_id: dojo.id, analise_id: analiseId } },
            }),
          )
            .then((analise) => {
              if (vivo) {
                setEtapa({ fase: "concluida", analise, resultado });
              }
            })
            .catch((erro: unknown) => {
              if (vivo) {
                falhar(mensagemErro(t, erro), null, null);
              }
            });
        } else if (tarefa.situacao === "falhou") {
          const codigo = tarefa.erro ?? "erro-interno";
          falhar(
            t(`analise.erros_tarefa.${codigo}`, { defaultValue: t("analise.erros_tarefa.generico") }),
            codigo,
            null,
          );
        } else if (tarefa.situacao === "cancelada") {
          falhar(t("analise.cancelada"), null, null);
        } else {
          setEtapa((atual) => (atual.fase === "analisando" ? { ...atual, tarefa } : atual));
        }
      },
      aoFalhar: (erro) => {
        if (vivo) {
          falhar(mensagemErro(t, erro), null, null);
        }
      },
    });
    return () => {
      vivo = false;
      parar();
    };
    // A tarefa é acompanhada uma vez por id; o resultado local não muda durante a análise.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tarefaId, dojo.id, cliente]);

  const processarVideo = async () => {
    const elemento = video.current;
    const clienteMotor = motor.cliente.current;
    if (arquivo === null || elemento === null || clienteMotor === null) {
      return;
    }
    const meu = new AbortController();
    controle.current = meu;
    const endereco = URL.createObjectURL(arquivo);
    setEtapa({ fase: "processando", andamento: null });
    try {
      const fonte = await fonteDoVideo(elemento, endereco);
      const resultado = await processar(fonte, (pedido) => clienteMotor.infer(pedido), {
        sourceId: `video-${crypto.randomUUID()}`,
        sinal: meu.signal,
        aoAndar: (andamento) => {
          setEtapa({ fase: "processando", andamento });
        },
      });
      if (resultado.quadros.length === 0) {
        falhar(t("analise.fonte.sem-quadros"), null, null);
        return;
      }
      setComVideo(false);
      setDeclaracao(null);
      setEtapa({ fase: "processado", resultado });
    } catch (erro) {
      if (erro instanceof Cancelado) {
        setEtapa({ fase: "escolher" });
      } else if (erro instanceof ErroFonte) {
        falhar(t(`analise.fonte.${erro.motivo}`), null, null);
      } else {
        falhar(t("analise.falha_processamento"), detalheDe(erro), null);
      }
    } finally {
      URL.revokeObjectURL(endereco);
      controle.current = null;
    }
  };

  const enviar = async (resultado: Processado) => {
    if (arquivo === null) {
      return;
    }
    try {
      setEtapa({ fase: "enviando", passo: "sessao", resultado });
      const sessaoId = await criarSessao(cliente, dojo.id, tipo, lado);
      let videoId: string | null = null;
      if (comVideo && declaracao !== null && resultado.fps !== null && ehTipoDeVideo(arquivo.type)) {
        setEtapa({ fase: "enviando", passo: "video", resultado });
        videoId = await enviarVideo(cliente, dojo.id, sessaoId, {
          arquivo,
          tipo: arquivo.type,
          largura: resultado.largura,
          altura: resultado.altura,
          fps: resultado.fps,
          declaracao,
        });
      }
      setEtapa({ fase: "enviando", passo: "poses", resultado });
      const poseId = await enviarPoses(cliente, dojo.id, sessaoId, resultado.quadros, videoId);
      setEtapa({ fase: "enviando", passo: "analise", resultado });
      const tarefa = await pedirAnalise(cliente, dojo.id, sessaoId, poseId, crypto.randomUUID());
      setEtapa({ fase: "analisando", tarefa, resultado });
    } catch (erro) {
      falhar(mensagemErro(t, erro), null, resultado);
    }
  };

  const recomecar = () => {
    setArquivo(null);
    setLado(null);
    setEtapa({ fase: "escolher" });
  };

  const prontoParaProcessar = motor.estado.fase === "pronto" && arquivo !== null;
  const ocupadoMotor = motor.estado.fase === "baixando" || motor.estado.fase === "abrindo";
  const passoAtual =
    motor.estado.fase !== "pronto" ? 1 : etapa.fase === "escolher" || etapa.fase === "processando" ? 2 : 3;

  return (
    <div className="flex flex-col gap-6">
      <ol aria-label={t("analise.etapas_rotulo")} className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        {(
          [
            [1, "analise.passo_motor"],
            [2, "analise.passo_video"],
            [3, "analise.passo_envio"],
          ] as const
        ).map(([numero, chave]) => (
          <li
            key={numero}
            className={cn(
              "flex items-center gap-3 rounded-md border px-4 py-2.5 text-sm",
              passoAtual === numero
                ? "border-primaria bg-superficie font-semibold text-texto shadow-xs"
                : passoAtual > numero
                  ? "border-sucesso/50 bg-superficie/70 text-texto-suave"
                  : "border-borda bg-fundo/50 text-texto-suave",
            )}
          >
            <span
              aria-hidden="true"
              className={cn(
                "inline-flex size-6 shrink-0 items-center justify-center rounded-full font-titulo text-xs font-bold tabular-nums",
                passoAtual === numero
                  ? "bg-primaria text-primaria-texto"
                  : passoAtual > numero
                    ? "bg-sucesso text-secundaria-texto"
                    : "border border-borda bg-superficie text-texto-suave",
              )}
            >
              {String(numero)}
            </span>
            <span className="truncate">{t(chave)}</span>
          </li>
        ))}
      </ol>

      <section className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-5 shadow-xs">
        <h2 className="text-lg font-bold">{t("analise.passo_motor")}</h2>
        {motor.estado.fase !== "pronto" && (
          <div>
            <Botao type="button" disabled={ocupadoMotor} onClick={() => void motor.preparar()}>
              {motor.estado.fase === "falha" ? t("motor.tentar") : t("motor.preparar")}
            </Botao>
          </div>
        )}
        <SituacaoMotor estado={motor.estado} />
      </section>

      <section className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-5 shadow-xs">
        <h2 className="text-lg font-bold">{t("analise.passo_video")}</h2>
        {etapa.fase === "escolher" && (
          <>
            <div className="flex flex-col gap-1">
              <label htmlFor={idArquivo} className="text-sm font-medium">
                {t("analise.arquivo")}
              </label>
              <input
                id={idArquivo}
                type="file"
                accept="video/mp4,video/webm"
                onChange={(evento) => {
                  setArquivo(evento.target.files?.item(0) ?? null);
                }}
              />
              <p className="text-sm text-texto-suave">{t("analise.arquivo_ajuda")}</p>
            </div>
            <div>
              <Botao type="button" disabled={!prontoParaProcessar} onClick={() => void processarVideo()}>
                {t("analise.processar")}
              </Botao>
            </div>
          </>
        )}
        <video
          ref={video}
          muted
          playsInline
          aria-label={t("analise.previa")}
          className={etapa.fase === "processando" ? "max-h-64 w-fit rounded-md" : "hidden"}
        />
        {etapa.fase === "processando" && (
          <>
            <Andamento andamento={etapa.andamento} />
            <AvisoJanelaNoVideo />
            <div>
              <Botao
                type="button"
                variante="contorno"
                onClick={() => {
                  controle.current?.abort();
                }}
              >
                {t("analise.cancelar")}
              </Botao>
            </div>
          </>
        )}
      </section>

      {etapa.fase === "processado" && arquivo !== null && (
        <section className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-5 shadow-xs">
          <h2 className="text-lg font-bold">{t("analise.passo_envio")}</h2>
          <Processamento resultado={etapa.resultado} />
          <OpcaoDoVideo
            arquivo={arquivo}
            fps={etapa.resultado.fps}
            comVideo={comVideo}
            setComVideo={setComVideo}
            setDeclaracao={setDeclaracao}
          />
          {tipo === "luta" && <EscolherLado nome="lado-nova-luta" valor={lado} aoMudar={setLado} />}
          <div className="flex gap-2">
            <Botao
              type="button"
              disabled={comVideo && declaracao === null}
              onClick={() => void enviar(etapa.resultado)}
            >
              {t("analise.enviar")}
            </Botao>
            <Botao type="button" variante="contorno" onClick={recomecar}>
              {t("analise.descartar")}
            </Botao>
          </div>
        </section>
      )}

      {etapa.fase === "enviando" && <p role="status">{t(`analise.passos.${etapa.passo}`)}</p>}

      {etapa.fase === "analisando" && (
        <section className="flex flex-col gap-2">
          <p role="status">
            {t(`analise.tarefa.${etapa.tarefa.situacao}`)}
            {etapa.tarefa.total !== null &&
              ` ${t("analise.tarefa.progresso", { progresso: etapa.tarefa.progresso, total: etapa.tarefa.total })}`}
          </p>
          <div>
            <Botao
              type="button"
              variante="contorno"
              onClick={() => {
                const tarefa = etapa.tarefa;
                cancelarTarefa(cliente, dojo.id, tarefa.id).catch((erro: unknown) => {
                  falhar(mensagemErro(t, erro), null, null);
                });
              }}
            >
              {t("analise.cancelar_analise")}
            </Botao>
          </div>
        </section>
      )}

      {etapa.fase === "concluida" && (
        <section className="flex flex-col gap-3">
          <ResumoAnalise analise={etapa.analise} tipo={tipo} resultado={etapa.resultado} />
          <div className="flex flex-wrap gap-2">
            <VerResultado dojoId={dojo.id} analiseId={etapa.analise.id} />
            <Botao type="button" variante="contorno" onClick={recomecar}>
              {t("analise.outra")}
            </Botao>
          </div>
        </section>
      )}

      {etapa.fase === "falha" && (
        <section className="flex flex-col gap-2">
          <div role="alert" className="flex flex-col gap-1">
            <p className="font-medium">{etapa.mensagem}</p>
            {etapa.detalhe !== null && (
              <p className="text-sm text-texto-suave">{t("motor.detalhe", { detalhe: etapa.detalhe })}</p>
            )}
          </div>
          <div className="flex gap-2">
            {etapa.resultado !== null && (
              <Botao
                type="button"
                onClick={() => {
                  if (etapa.resultado !== null) {
                    setEtapa({ fase: "processado", resultado: etapa.resultado });
                  }
                }}
              >
                {t("analise.voltar_envio")}
              </Botao>
            )}
            <Botao type="button" variante="contorno" onClick={recomecar}>
              {t("analise.recomecar")}
            </Botao>
          </div>
        </section>
      )}
    </div>
  );
}

/**
 * Nova luta e novo treino (F07-05b, #147; decisões DD6 a DD11). Só o kendoca analisa os próprios vídeos; antes de
 * processar, a tela confere o consentimento de serviço vigente no dojo (DD7). A pose é calculada no navegador; só os
 * keypoints vão para a API, e o vídeo só com a escolha da pessoa.
 */
export function NovaAnalise({ tipo }: { tipo: Tipo }) {
  const { t } = useTranslation();
  const { cliente, config } = useSistema();
  const { dojo, papeis } = useDojo();
  const kendoca = papeis.includes("kendoca");
  const consentimentos = useQuery({
    queryKey: ["consentimentos", dojo.id],
    queryFn: ({ signal }) =>
      exigir(cliente.GET("/api/v1/dojos/{dojo_id}/consentimentos", { params: { path: { dojo_id: dojo.id } }, signal })),
    enabled: kendoca && config.modelo !== undefined,
  });

  const titulo = <h2 className="text-xl font-bold">{t(`analise.titulo_${tipo}`)}</h2>;
  if (!kendoca) {
    return (
      <div className="flex flex-col gap-2">
        {titulo}
        <p role="alert">{t("analise.so_kendoca")}</p>
      </div>
    );
  }
  if (config.modelo === undefined) {
    return (
      <div className="flex flex-col gap-2">
        {titulo}
        <div role="alert" className="flex flex-col gap-1">
          <p className="font-medium">{t("motor.indisponivel.titulo")}</p>
          <p className="text-sm text-texto-suave">{t("motor.indisponivel.texto")}</p>
        </div>
      </div>
    );
  }
  if (consentimentos.isPending) {
    return <Carregando />;
  }
  if (consentimentos.isError) {
    return <FalhaAoCarregar erro={consentimentos.error} tentar={() => void consentimentos.refetch()} />;
  }
  const servico = consentimentos.data.some((c) => c.finalidade === "servico" && c.revogado_em === null);
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {titulo}
        <Link
          to="/guia?secao=gravacao"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-secundaria underline underline-offset-4"
        >
          <BookOpen aria-hidden="true" className="size-4" />
          {t("guia.atalho_gravacao")}
        </Link>
      </div>
      <p className="text-texto-suave">{t("analise.texto")}</p>
      {servico ? (
        <Fluxo tipo={tipo} modelo={config.modelo} />
      ) : (
        <div role="alert" className="flex flex-col gap-1">
          <p className="font-medium">{t("analise.sem_consentimento")}</p>
          <Link to="/conta/consentimentos" className="text-sm underline">
            {t("analise.ir_consentimentos")}
          </Link>
        </div>
      )}
    </div>
  );
}

export const NovaLuta = () => <NovaAnalise tipo="luta" />;
export const NovoTreino = () => <NovaAnalise tipo="treino" />;
